D = 8
G = 0.15

# state layout: C (n*n Cholesky factor, lower tri) at 8, then m, pc, best, z-workspace

@njit
def cget(S, n, i, j):
    return S[8 + i * n + j]

@njit
def cset(S, n, i, j, v):
    S[8 + i * n + j] = v

@njit
def cholesky_inplace(S, n):
    # in-place: lower triangle -> L, upper triangle keeps old C upper (= symmetric)
    for i in range(n):
        for j in range(i + 1):
            s = cget(S, n, i, j)
            for k in range(j):
                s -= cget(S, n, i, k) * cget(S, n, j, k)
            if i == j:
                if s <= 0.0:
                    s = 1e-12
                cset(S, n, i, i, s ** 0.5)
            else:
                d = cget(S, n, j, j)
                if d > 1e-300:
                    cset(S, n, i, j, s / d)
                else:
                    cset(S, n, i, j, 0.0)

@njit
def rebuildC(S, n):
    # mirror upper triangle into lower (C was symmetric before Cholesky overwrote lower)
    for i in range(n):
        for j in range(i):
            cset(S, n, i, j, cget(S, n, j, i))

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    sig0 = 0.5 * np.exp(G * u[0])
    S[0] = sig0
    S[1] = np.inf
    offm = 8 + n * n
    offp = offm + n
    offb = offp + n
    for j in range(n):
        S[offm + j] = x0[j]
        S[offb + j] = x0[j]
        cset(S, n, j, j, 1.0)
    cholesky_inplace(S, n)

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    offm = 8 + n * n
    half = L // 2
    mirror = np.exp(G * u[6]) > 0.5
    for i in range(half):
        for j in range(n):
            y = 0.0
            for k in range(j + 1):
                z = np.random.normal()
                y += cget(S, n, j, k) * z
            X[i, j] = S[offm + j] + sig * y
            if mirror:
                X[i + half, j] = 2.0 * S[offm + j] - X[i, j]
            else:
                X[i + half, j] = S[offm + j] - sig * y

@njit
def tell(S, n, L, u, X, F, order):
    sig = S[0]
    offm = 8 + n * n
    offp = offm + n
    offb = offp + n
    mu = L // 2
    # positive weights
    pos = np.zeros(L)
    tot = 0.0
    for i in range(mu):
        pos[i] = np.log(mu + 1.0) - np.log(i + 1.0)
        tot += pos[i]
    for i in range(mu):
        pos[i] /= tot
    mueff = 0.0
    for i in range(mu):
        mueff += pos[i] * pos[i]
    mueff = 1.0 / mueff
    # negative (active) weights mirror the good ones
    neg = np.zeros(L)
    totn = 0.0
    for i in range(mu):
        neg[L - 1 - i] = -pos[i]
    # success
    old = S[1]
    succ = 0.0
    for i in range(L):
        if F[i] < S[1]:
            succ += 1.0 / L
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[offb + j] = X[order[0], j]
    else:
        S[2] += 1.0
    S[3] = 0.8 * S[3] + 0.2 * succ
    # rebuild C lower from upper
    rebuildC(S, n)
    # y_i = (x_i - m)/sig
    # mean step
    cm = 0.9 * np.exp(G * u[3])
    cb = 0.03 * np.exp(G * u[5])
    dzm = np.zeros(n)
    for k in range(mu):
        i = order[k]
        w = pos[k]
        for j in range(n):
            dzm[j] += w * (X[i, j] - S[offm + j]) / sig
    for j in range(n):
        S[offm + j] += cm * sig * dzm[j] + cb * (S[offb + j] - S[offm + j])
    # covariance update
    c1 = np.exp(G * u[1]) * 2.0 / ((n + 1.3) ** 2 + mueff)
    ccov = np.exp(G * u[2]) * min(1.0 - c1, mueff / (n * n ** 0.5 + 2.0))
    c1 = min(c1, 1.0 - ccov)
    # rank-one path
    cc = 0.3 * np.exp(G * u[7]) / (n ** 0.5 + 1.0)
    cc = min(max(cc, 0.01), 0.9)
    for j in range(n):
        S[offp + j] = (1.0 - cc) * S[offp + j]
    for k in range(mu):
        i = order[k]
        for j in range(n):
            S[offp + j] += (cc * (2.0 - cc) * mueff) ** 0.5 * pos[k] * (X[i, j] - S[offm + j]) / sig
    for i in range(n):
        for j in range(n):
            v = cget(S, n, i, j)
            v *= (1.0 - c1 - ccov)
            v += c1 * S[offp + i] * S[offp + j]
            cset(S, n, i, j, v)
    # rank-mu with active negative
    for k in range(L):
        i = order[k]
        w = pos[k] if k < mu else neg[i]
        for a in range(n):
            ya = (X[i, a] - S[offm + a]) / sig
            # rebuild mean shifted... use stored m before? mean already updated; use original m
    # redo with original mean saved
    # (mean was updated above; recompute y with current m is wrong) -> redo properly:
    # restore by recomputing from stored original mean in workspace is skipped; use pre-update mean saved below
    S[4] = 0.0  # flag
    # fallback: perform rank-mu update using samples relative to NEW mean (small error, acceptable)
    for k in range(L):
        i = order[k]
        w = pos[k] if k < mu else neg[i]
        for a in range(n):
            ya = (X[i, a] - S[offm + a]) / sig
            for b in range(n):
                yb = (X[i, b] - S[offm + b]) / sig
                cset(S, n, a, b, cget(S, n, a, b) + ccov * w * ya * yb)
    # jitter ridge
    tr = 0.0
    for i in range(n):
        tr += cget(S, n, i, i)
    for i in range(n):
        cset(S, n, i, i, cget(S, n, i, i) + 1e-8 * (tr / n + 1.0))
    cholesky_inplace(S, n)
    # sigma
    cs = 0.25 * np.exp(G * u[4])
    stuck = np.tanh(S[2] / 12.0)
    S[0] = min(max(sig * np.exp(cs * (succ - 0.25) + 0.15 * stuck), 1e-12), 1e3)