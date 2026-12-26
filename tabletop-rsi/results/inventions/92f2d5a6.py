NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 8
C = 4000

# base values of the tunable constants (u = 0 -> these defaults)
NB = 12

@njit
def base(i):
    if i == 0:   return 0.6     # initial step sigma
    if i == 1:   return 1.0     # sigma CSA multiplier
    if i == 2:   return 1.0     # c1 rank-one rate multiplier
    if i == 3:   return 1.0     # cmu rank-mu rate multiplier
    if i == 4:   return 1.0     # cc path cumulation
    if i == 5:   return 1.0     # cs sigma cumulation
    if i == 6:   return 1.0     # damps multiplier
    if i == 7:   return 0.5     # elite-diff scale
    if i == 8:   return 0.3     # elite-diff noise
    if i == 9:   return 1.0     # stall boost
    if i == 10:  return 1.0     # weight sharpness
    return 1.0

@njit
def consts(u, k):
    return base(k) * np.exp(G * u[k]) if k < NB else base(k)

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[0] = consts(u, 0)
    for j in range(n):
        S[A + j] = x0[j]              # mean
        S[A + n + j] = x0[j]          # best point
        S[A + 2 * n + j] = 0.0       # pc
        S[A + 3 * n + j] = 0.0       # ps
        for e in range(L):
            S[A + (4 + e) * n + j] = x0[j]
    cv = A + 12 * n
    for i in range(n):
        for j in range(n):
            S[cv + i * n + j] = 1.0 if i == j else 0.0

@njit
def chol(S, n, cv, B):
    eps = 1e-12
    for i in range(n):
        for j in range(i + 1):
            s = S[cv + i * n + j]
            for k in range(j):
                s -= B[i * n + k] * B[j * n + k]
            if i == j:
                B[i * n + i] = np.sqrt(s) if s > eps else np.sqrt(eps)
            else:
                B[i * n + j] = s / B[j * n + j]
                B[j * n + i] = 0.0

@njit
def solveL(B, n, y):
    z = np.zeros(n)
    for i in range(n):
        s = y[i]
        for j in range(i):
            s -= B[i * n + j] * z[j]
        z[i] = s / B[i * n + i]
    return z

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    cv = A + 12 * n
    B = np.zeros((n * n))
    chol(S, n, cv, B)
    m = np.zeros(n)
    for j in range(n):
        m[j] = S[A + j]
    ed = consts(u, 7)
    en = consts(u, 8)
    for i in range(L):
        t = np.exp(0.25 * np.random.normal())
        if i < L // 2:
            z = np.random.normal(0.0, 1.0, n)
            for j in range(n):
                v = 0.0
                for k in range(j + 1):
                    v += B[j * n + k] * z[k]
                X[i, j] = m[j] + sig * t * v
        else:
            a = np.random.randint(0, L)
            b = np.random.randint(0, L)
            d = ed * np.random.normal()
            for j in range(n):
                ea = S[A + (4 + a) * n + j]
                eb = S[A + (4 + b) * n + j]
                bb = S[A + n + j]
                X[i, j] = bb + d * (ea - eb) + sig * en * t * np.random.normal()

@njit
def tell(S, n, L, u, X, F, order):
    sig = S[0]
    cv = A + 12 * n
    m = np.zeros(n)
    for j in range(n):
        m[j] = S[A + j]
    old = S[1]
    succ = 0.0
    for i in range(L):
        if F[i] < S[1]:
            succ += 1.0 / L
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + n + j] = X[order[0], j]
    else:
        S[2] += 1.0
    S[3] = 0.8 * S[3] + 0.2 * succ

    mu = L // 2
    w = np.zeros(L)
    sharp = consts(u, 10)
    for k in range(mu):
        w[k] = np.log(L / 2 + 0.5) - sharp * np.log(k + 1.0)
        if w[k] < 0.0:
            w[k] = 0.0
    tot = 0.0
    for k in range(L):
        tot += w[k]
    for k in range(L):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(L):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    cm1 = consts(u, 2) * 2.0 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1.0 - cm1, consts(u, 3) * 2.0 * (mueff - 2.0 + 1.0 / mueff) / ((n + 2.0) ** 2 + mueff))
    cc = consts(u, 4) * (4.0 + mueff / n) / (n + 4.0 + 2.0 * mueff / n)
    cs = consts(u, 5) * (mueff + 2.0) / (n + mueff + 5.0)
    damps = consts(u, 6) * (1.0 + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0) + cs)
    c1 = min(1.0 - cmu, cm1)

    # weighted mean in standardized space and in x space
    zmean = np.zeros(n)
    B = np.zeros((n * n))
    chol(S, n, cv, B)
    ymean = np.zeros(n)
    for k in range(mu):
        jj = order[k]
        for j in range(n):
            ymean[j] += w[k] * (X[jj, j] - m[j]) / sig
    for j in range(n):
        z = solveL(B, n, ymean)
    for j in range(n):
        zmean[j] = z[j]

    # pc
    pc = np.zeros(n)
    for j in range(n):
        pc[j] = S[A + 2 * n + j]
    sq = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        pc[j] = (1.0 - cc) * pc[j] + sq * ymean[j]
        S[A + 2 * n + j] = pc[j]
    # ps
    ps = np.zeros(n)
    for j in range(n):
        ps[j] = S[A + 3 * n + j]
    sqs = np.sqrt(cs * (2.0 - cs) * mueff)
    for j in range(n):
        ps[j] = (1.0 - cs) * ps[j] + sqs * zmean[j]
        S[A + 3 * n + j] = ps[j]
    pnorm = 0.0
    for j in range(n):
        pnorm += ps[j] * ps[j]
    pnorm = np.sqrt(pnorm)
    enrm = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    sigmul = np.exp(consts(u, 1) * (cs / damps) * (pnorm / enrm - 1.0))

    # C update
    c1pc = c1
    for i in range(n):
        for j in range(n):
            v = (1.0 - c1pc - cmu) * S[cv + i * n + j]
            v += c1pc * pc[i] * pc[j]
            S[cv + i * n + j] = v
    for k in range(mu):
        jj = order[k]
        y = np.zeros(n)
        for j in range(n):
            y[j] = (X[jj, j] - m[j]) / sig
        for i in range(n):
            for jj2 in range(n):
                S[cv + i * n + jj2] += cmu * w[k] * y[i] * y[jj2]
    tr = 0.0
    for i in range(n):
        tr += S[cv + i * n + i]
    trn = tr / n
    for i in range(n):
        S[cv + i * n + i] *= n / max(tr, 1e-12)
        if S[cv + i * n + i] < 1e-12:
            S[cv + i * n + i] = 1e-12

    # mean move
    for j in range(n):
        S[A + j] = m[j] + sig * ymean[j] * consts(u, 1)
        S[A + j] += 0.3 * (S[A + n + j] - S[A + j])

    for k in range(L):
        jj = order[k]
        for j in range(n):
            S[A + (4 + k) * n + j] = X[jj, j]

    boost = 1.0
    if S[2] > 15:
        boost = np.exp(0.3 * consts(u, 9))
        S[2] = 0
    S[0] = min(max(sig * sigmul * boost, 1e-12), 1e3)
    # keep covariance bounded
    for i in range(n):
        S[cv + i * n + i] = min(S[cv + i * n + i], 1e6)