NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 1          # state starts at S[1]
O_PS = 1
O_PC = 2
O_C = 3       # offsets are in units of n, see init

@njit
def offs(n):
    return 1 + 3 * n          # covariance starts here


@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    s0 = 1.0 * np.exp(G * u[0])
    S[0] = s0
    base = offs(n)
    for j in range(n):
        S[1 + j] = x0[j]                 # mean
        S[1 + n + j] = 0.0               # ps
        S[1 + 2 * n + j] = 0.0           # pc
        for i in range(n):
            S[base + i * n + j] = 1.0 if i == j else 0.0
    S[base + n * n] = np.inf            # best value seen (scratch slot after C)


@njit
def cholesky(S, n, L):
    base = offs(n)
    for j in range(n):
        for i in range(j + 1):
            s = S[base + i * n + j]
            for k in range(i):
                s -= S[base + i * n + k] * S[base + j * n + k]
            if i == j:
                d = s
                if d < 1e-14:
                    d = 1e-14
                S[base + j * n + j] = np.sqrt(d)
            else:
                S[base + i * n + j] = s / S[base + j * n + j]
                S[base + j * n + i] = 0.0


@njit
def ask(S, n, L, u, X):
    sig = S[0]
    base = offs(n)
    cholesky(S, n, L)
    for i in range(L):
        for j in range(n):
            z = np.random.normal()
            v = 0.0
            for k in range(j + 1):
                v += S[base + j * n + k] * z if False else 0.0
            X[i, j] = 0.0
    # fill properly: y = L z (L stored lower-triangular in C slots)
    for i in range(L):
        z = np.zeros(n)
        for j in range(n):
            z[j] = np.random.normal()
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += S[base + j * n + k] * z[k]
            X[i, j] = S[1 + j] + sig * v


@njit
def tell(S, n, L, u, X, F, order):
    sig = S[0]
    base = offs(n)
    best = S[base + n * n]
    for i in range(L):
        if F[i] < best:
            best = F[i]
    S[base + n * n] = best
    mu = L // 2
    w = np.zeros(L)
    tot = 0.0
    for k in range(mu):
        w[k] = np.log(mu + 0.5) - np.log(k + 1)
        tot += w[k]
    for k in range(L):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(L):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff
    # weighted mean of elites
    for j in range(n):
        dz = 0.0
        for k in range(L):
            dz += w[k] * (X[order[k], j] - S[1 + j])
        S[1 + j] += dz
    # z vectors (standardized) recomputed from old mean: use stored old mean
    # recompute using X relative to new mean is wrong; store old mean first
    # (we overwrote it, so recompute dz before: done above with old mean in-place? keep old copy)
    return