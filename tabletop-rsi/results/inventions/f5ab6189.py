D = 14
G = 0.15

# S layout:
#  0 sigma, 1 bestF, 2 stagn rounds, 3 rexp cooldown, 4 restart count
#  8..   mean m (n), then p_c (n), p_s (n), best (n)  -> offsets 8, 8+n, 8+2n, 8+3n
#  C starts at 8+4*n (<= 8+224=232), n*n entries

@njit
def chol(C, n):
    L = np.zeros((n, n))
    for j in range(n):
        for k in range(j + 1):
            s = C[j, k]
            for r in range(k):
                s -= L[j, r] * L[k, r]
            if j == k:
                if s <= 0.0:
                    s = 1e-12
                L[j, k] = np.sqrt(s)
            else:
                L[j, k] = s / L[k, k]
    return L

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[0] = 1.2                      # sigma0 (genome-scaled below)
    S[0] = 1.2 * np.exp(G * u[0])
    S[1] = np.inf
    off = 8 + 4 * n
    for j in range(n):
        S[8 + j] = x0[j]
        S[8 + n + j] = 0.0
        S[8 + 2 * n + j] = 0.0
        S[8 + 3 * n + j] = x0[j]
        for k in range(n):
            S[off + j * n + k] = 1.0 if j == k else 0.0

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    off = 8 + 4 * n
    C = np.zeros((n, n))
    for j in range(n):
        for k in range(n):
            C[j, k] = S[off + j * n + k]
    Lc = chol(C, n)
    for i in range(L):
        for j in range(n):
            z = 0.0
            for k in range(n):
                z += Lc[j, k] * np.random.normal()
            X[i, j] = S[8 + j] + sig * z

@njit
def tell(S, n, L, u, X, F, order):
    mu = L // 2
    # weights
    w = np.zeros(L)
    for k in range(mu):
        w[k] = np.log((mu + 1.0) / (k + 1.0))
    sw = 0.0
    for k in range(L):
        sw += w[k]
    for k in range(L):
        w[k] /= sw
    mueff = 0.0
    for k in range(L):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    off = 8 + 4 * n
    sig = S[0]
    old = S[1]

    # improvement / stagnation bookkeeping
    succ = 0.0
    for i in range(L):
        if F[i] < S[1]:
            succ += 1.0 / L
    improved = F[order[0]] < S[1] - 1e-15 * max(1.0, abs(S[1]))
    if improved:
        S[1] = F[order[0]]
        for j in range(n):
            S[8 + 3 * n + j] = X[order[0], j]
        S[2] = 0.0
    else:
        S[2] += 1.0

    # genome constants
    km = np.exp(G * u[1])
    kcc = np.exp(G * u[2])
    kc1 = np.exp(G * u[3])
    kcmu = np.exp(G * u[4])
    kcs = np.exp(G * u[5])
    kds = np.exp(G * u[6])
    krexp = np.exp(G * u[7])
    krest = np.exp(G * u[8])
    rf = np.exp(G * u[9])
    tr = np.exp(G * u[10]) * (6.0 + 2.0 * np.log(n + 1.0))
    trest = np.exp(G * u[11]) * (20.0 + 3.0 * n)
    ccm = np.exp(G * u[12])
    kb = np.exp(G * u[13])

    cc = kcc * 4.0 / (n + 4.0)
    c1 = kc1 * 2.0 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1.0 - c1 - 1e-12, kcmu * (mueff - 1.0 + 1.0 / mueff) * 2.0 / ((n + 2.0) ** 2 + mueff))
    cs = kcs * (mueff + 2.0) / (n + mueff + 5.0)
    ds = kds * (1.0 + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0) + cs)

    # stagnation re-expansion
    if S[2] >= tr and S[3] <= 0:
        sig *= rf
        for j in range(n):
            S[8 + n + j] = 0.0
            S[8 + 2 * n + j] = 0.0
        S[3] = 4.0
        S[2] = 0
    if S[3] > 0:
        S[3] -= 1.0
    # restart
    if S[2] >= trest:
        for j in range(n):
            S[8 + j] = S[8 + 3 * n + j]
            S[8 + n + j] = 0.0
            S[8 + 2 * n + j] = 0.0
        for j in range(n):
            for k in range(n):
                S[off + j * n + k] = 1.0 if j == k else 0.0
        sig = max(sig * 0.5, 1e-3)
        S[2] = 0
        S[3] = 6.0
        S[4] += 1.0

    # y vectors
    y = np.zeros((L, n))
    for k in range(L):
        for j in range(n):
            y[k, j] = (X[order[k], j] - S[8 + j]) / sig
    dz = np.zeros(n)
    for k in range(L):
        for j in range(n):
            dz[j] += w[k] * y[k, j]

    # mean update
    for j in range(n):
        S[8 + j] += km * sig * dz[j] + kb * ccm * (S[8 + 3 * n + j] - S[8 + j])

    # p_c
    pc = np.zeros(n)
    for j in range(n):
        pc[j] = S[8 + n + j]
    ccs = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        pc[j] = (1.0 - cc) * pc[j] + ccs * dz[j]
        S[8 + n + j] = pc[j]

    # covariance update
    for j in range(n):
        for k in range(n):
            S[off + j * n + k] *= (1.0 - c1 - cmu)
    for j in range(n):
        for k in range(n):
            S[off + j * n + k] += c1 * pc[j] * pc[k]
    for a in range(L):
        wa = w[a]
        if wa <= 0.0:
            continue
        for j in range(n):
            for k in range(n):
                S[off + j * n + k] += cmu * wa * y[a, j] * y[a, k]

    # p_s (diagonal-approximate CSA)
    ps = np.zeros(n)
    for j in range(n):
        ps[j] = S[8 + 2 * n + j]
    css = np.sqrt(cs * (2.0 - cs) * mueff)
    dg = np.zeros(n)
    for j in range(n):
        dg[j] = S[off + j * n + j]
        if dg[j] <= 0.0:
            dg[j] = 1e-12
        dg[j] = np.sqrt(dg[j])
    psn = 0.0
    for j in range(n):
        ps[j] = (1.0 - cs) * ps[j] + css * dz[j] / dg[j]
        S[8 + 2 * n + j] = ps[j]
        psn += ps[j] * ps[j]
    fac = cs / ds * (psn / n - 1.0)
    fac = min(max(fac, -1.0), 1.0)
    sig = sig * np.exp(0.5 * fac)
    S[0] = min(max(sig, 1e-12), 1e6)