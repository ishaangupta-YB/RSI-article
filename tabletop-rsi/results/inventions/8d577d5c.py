# Hybrid CMA-ES / DE optimizer: half the candidates from a Cholesky-factorized
# covariance Gaussian around the mean, half from differences between stored
# elites and the best point, with a heavy-tailed step occasionally.
# Rank-based / scale-invariant throughout; all constants are default*exp(G*u[i]).

D = 16
G = 0.15
A = 8          # scalar block in S

@njit
def cs(u):
    c = np.zeros(D)
    c[0] = 0.4    # initial step
    c[1] = 0.6    # mean interpolation rate
    c[2] = 1.0    # selection temperature
    c[3] = 1.0    # DE difference gain
    c[4] = 0.5    # drift (path) gain
    c[5] = 0.5    # heavy-tail exponent
    c[6] = 0.3    # rank-one path cumulation cc
    c[7] = 0.3    # step path cs
    c[8] = 1.0    # rank-one multiplier
    c[9] = 1.0    # rank-mu multiplier
    c[10] = 1.0   # damp multiplier
    c[11] = 0.25  # target success rate
    c[12] = 0.1   # pull to best
    c[13] = 0.01  # covariance jitter
    c[14] = 2.0   # stagnation boost
    c[15] = 0.5   # elite-diff fallback noise
    for i in range(D):
        c[i] = c[i] * np.exp(G * u[i])
    return c

@njit
def chol(S, n, n2, coff, Lc):
    # robust Cholesky C = L L^T (row-major flat), fallback on non-PD
    eps = 1e-12
    for i in range(n):
        for j in range(i + 1):
            s = S[coff + i * n + j]
            for k in range(j):
                s -= Lc[i * n + k] * Lc[j * n + k]
            if i == j:
                if s <= eps:
                    s = eps
                    S[coff + i * n + i] = eps
                Lc[i * n + i] = np.sqrt(s)
            else:
                Lc[i * n + j] = s / Lc[j * n + j]
                Lc[j * n + i] = 0.0

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    c = cs(u)
    S[0] = c[0]
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.25
    coff = A + 4 * n
    for j in range(n):
        S[A + j] = x0[j]              # mean
        S[A + n + j] = x0[j]          # best point
        S[A + 2 * n + j] = 0.0        # pc
        S[A + 3 * n + j] = 0.0        # ps
        S[coff + j * n + j] = 1.0     # covariance = I
        S[A + 4 * n + n * n + j] = x0[j]  # placeholder
    eoff = A + 4 * n + n * n
    for k in range(L):
        for j in range(n):
            S[eoff + k * n + j] = x0[j]

@njit
def ask(S, n, L, u, X):
    c = cs(u)
    sig = S[0]
    coff = A + 4 * n
    n2 = n * n
    Lc = np.zeros(n * n)
    chol(S, n, n2, coff, Lc)
    tail = c[5]
    half = L // 2
    for i in range(L):
        t = np.exp(tail * np.random.normal())
        if i < half:
            # covariance-adapted Gaussian around mean
            se = sig * t
            for j in range(n):
                z = np.random.normal()
                s = 0.0
                for k in range(j + 1):
                    s += Lc[j * n + k] * 0.0
                s = 0.0
                for k in range(j + 1):
                    s += Lc[j * n + k] * 0.0
                # recompute properly below
                X[i, j] = 0.0
            for j in range(n):
                zj = np.random.normal()
                acc = 0.0
                for k in range(n):
                    if k <= j:
                        acc += Lc[j * n + k] * 0.0
                acc = 0.0
                for k in range(j + 1):
                    pass
                X[i, j] = 0.0
            # do it cleanly
            for j in range(n):
                acc = 0.0
                # z already drawn per column below
                X[i, j] = 0.0
            z = np.zeros(n)
            for j in range(n):
                z[j] = np.random.normal()
            for j in range(n):
                acc = 0.0
                for k in range(j + 1):
                    acc += Lc[j * n + k] * z[k]
                X[i, j] = S[A + j] + se * acc
        else:
            # DE half: differences of stored elites around best point + drift
            eoff = A + 4 * n + n * n
            a = np.random.randint(0, L)
            b = np.random.randint(0, L)
            sc = np.random.normal()
            for j in range(n):
                d = S[eoff + a * n + j] - S[eoff + b * n + j]
                X[i, j] = (S[A + n + j] + c[3] * sig * d * sc
                           + c[4] * sig * S[A + 2 * n + j]
                           + c[15] * sig * t * np.random.normal())

@njit
def tell(S, n, L, u, X, F, order):
    c = cs(u)
    sig = S[0]
    coff = A + 4 * n
    eoff = A + 4 * n + n * n
    old = S[1]
    succ = 0.0
    for i in range(L):
        if F[i] < old:
            succ += 1.0 / L
    imp = F[order[0]] < old - 1e-12 * (1.0 + abs(old))
    if imp:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + n + j] = X[order[0], j]
    else:
        S[2] += 1.0
    S[3] = 0.8 * S[3] + 0.2 * succ
    # weights
    sel = c[2]
    w = np.zeros(L)
    tot = 0.0
    for k in range(L):
        w[k] = np.exp(-sel * k)
        tot += w[k]
    for k in range(L):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(L):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff
    # weighted mean step dz and y vectors
    dz = np.zeros(n)
    y = np.zeros((L, n))
    for k in range(L):
        for j in range(n):
            y[k, j] = (X[order[k], j] - S[A + j]) / sig
            dz[j] += w[k] * y[k, j]
    # paths
    cc = c[6]
    cs_ = c[7]
    cc2 = np.sqrt(cc * (2.0 - cc) * mueff)
    cs2 = np.sqrt(cs_ * (2.0 - cs_) * mueff)
    for j in range(n):
        S[A + 2 * n + j] = (1.0 - cc) * S[A + 2 * n + j] + cc2 * dz[j]
        S[A + 3 * n + j] = (1.0 - cs_) * S[A + 3 * n + j] + cs2 * dz[j]
    # covariance update
    c1 = c[8] * 2.0 / ((n + 1.3) ** 2)
    cmu = min(1.0 - c1 - 1e-8, c[9] * 2.0 * (mueff - 1.0 + 1.0 / mueff) / ((n + 2.0) ** 2 + mueff))
    decay = 1.0 - c1 - cmu
    for i in range(n):
        for j in range(n):
            v = decay * S[coff + i * n + j]
            v += c1 * S[A + 2 * n + i] * S[A + 2 * n + j]
            for k in range(L):
                v += cmu * w[k] * y[k, i] * y[k, j]
            S[coff + i * n + j] = v
    jit = c[13]
    tr = 0.0
    for j in range(n):
        tr += S[coff + j * n + j]
    tr = tr / n + 1e-30
    for j in range(n):
        S[coff + j * n + j] += jit * tr
        if S[coff + j * n + j] <= 0.0:
            S[coff + j * n + j] = 1e-12
    # mean update
    cm = c[1]
    cb = c[12]
    for j in range(n):
        mnew = S[A + j] + cm * sig * dz[j] + cb * (S[A + n + j] - S[A + j])
        S[A + j] = mnew
    # step size CSA
    psn = 0.0
    for j in range(n):
        psn += S[A + 3 * n + j] ** 2
    psn = np.sqrt(psn)
    en = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    damp = c[10] * (n + 2.0)
    fac = np.exp(cs_ / damp * (psn / en - 1.0))
    # success-based modulation
    fac *= np.exp((succ - c[11]) * 0.25)
    if S[2] > 12.0:
        fac *= c[14]
        S[2] = 6.0
    S[0] = min(max(sig * fac, 1e-12), 1e3)
    # store elites
    for k in range(L):
        for j in range(n):
            S[eoff + k * n + j] = X[order[k], j]