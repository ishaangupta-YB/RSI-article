D = 10
G = 0.15
V = 16          # vectors start here: mean, ps, pc, best, elites, then C (n x n)
EL = 8          # elites stored = L

@njit
def cget(u, i, base, expo=True):
    if expo:
        return base * np.exp(G * u[i])
    return base + G * u[i]

@njit
def chol(S, n):
    # lower-triangular Cholesky of C starting at V + (4 + EL) * n ... handled by caller offset
    pass

@njit
def cholC(S, n, off):
    for j in range(n):
        s = S[off + j * n + j]
        for k in range(j):
            s -= S[off + j * n + k] ** 2
        if s <= 0.0:
            s = 1e-12
        S[off + j * n + j] = np.sqrt(s)
        inv = 1.0 / S[off + j * n + j]
        for i in range(j + 1, n):
            v = S[off + i * n + j]
            for k in range(j):
                v -= S[off + i * n + k] * S[off + j * n + k]
            S[off + i * n + j] = v * inv

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    s0 = cget(u, 0, 0.5)
    S[0] = s0
    S[1] = np.inf
    mean = V
    for j in range(n):
        S[mean + j] = x0[j]
        S[V + 2 * n + j] = x0[j]      # best point
    c1m = cget(u, 1, 2.0 / ((n + 1.3) ** 2))
    cmu = cget(u, 2, min(1.0 - c1m, 2.0 * (4.0 - 2.0 + 1.0 / n) / ((n + 2.0) ** 2)))
    off = V + (4 + EL) * n
    for j in range(n):
        S[off + j * n + j] = 1.0
    # store constants derived at init reused via S? recompute in ask/tell from u instead
    S[2] = c1m
    S[3] = cmu

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    mean = V
    off = V + (4 + EL) * n
    cholC(S, n, off)
    mix = cget(u, 8, 4.0)          # number of CMA candidates
    Fd = cget(u, 6, 0.8)
    jit = cget(u, 7, 0.25)
    tail = cget(u, 9, 0.0)
    bestx = V + 2 * n
    el = V + 3 * n
    for i in range(L):
        if i < mix:
            g = np.zeros(n)
            for j in range(n):
                g[j] = np.random.normal()
            t = 1.0
            if tail > 0.0:
                t = np.exp(tail * np.random.normal())
            for j in range(n):
                acc = 0.0
                for k in range(j + 1):
                    acc += S[off + j * n + k] * g[k]
                X[i, j] = mean[j] + sig * t * acc
        else:
            a = np.random.randint(0, EL)
            b = np.random.randint(0, EL)
            tries = 0
            while a == b and tries < 5:
                b = np.random.randint(0, EL)
                tries += 1
            base = bestx if np.random.rand() < 0.5 else mean
            sc = Fd
            if np.random.rand() < 0.3:
                sc = -Fd
            for j in range(n):
                d = sc * (S[el + a * n + j] - S[el + b * n + j])
                X[i, j] = base[j] + d + sig * jit * np.random.normal()
    # clip nothing

@njit
def tell(S, n, L, u, X, F, order):
    mean = V
    ps = V + n
    pc = V + 2 * n - n  # placeholder fix below
    pc = V + n * 2
    bestx = V + 2 * n
    el = V + 3 * n
    off = V + (4 + EL) * n
    sig = S[0]
    c1 = S[2]
    cmu = S[3]
    cc = cget(u, 3, 4.0 / (n + 4.0))
    cs = cget(u, 4, (4.0 + 1.0 / n) / (n + 4.0 + 2.0 * n / n))
    damps = cget(u, 5, 1.0 + 2.0 * max(0.0, np.sqrt((4.0 - 1.0) / (n + 1.0)) - 1.0) + cs)
    mu = L // 2
    w = np.zeros(L)
    for k in range(L):
        w[k] = np.log(L + 1.0) - np.log(k + 1.0)
    ssum = 0.0
    for k in range(mu):
        ssum += w[k]
    for k in range(mu):
        w[k] /= ssum
    wsum2 = 0.0
    for k in range(mu):
        wsum2 += w[k] * w[k]
    mueff = 1.0 / wsum2
    # weighted mean step z = sum w_k y_k
    z = np.zeros(n)
    for k in range(mu):
        for j in range(n):
            z[j] += w[k] * (X[order[k], j] - mean[j]) / sig
    # evolution paths
    csc = np.sqrt(cs * (2.0 - cs) * mueff)
    ccc = np.sqrt(cc * (2.0 - cc) * mueff)
    nrm = 0.0
    for j in range(n):
        ps[j] = (1.0 - cs) * ps[j] + csc * z[j]
        pc[j] = (1.0 - cc) * pc[j] + ccc * z[j]
        nrm += ps[j] * ps[j]
    nrm = np.sqrt(nrm)
    sig *= np.exp((cs / damps) * (nrm / np.sqrt(n) - 1.0))
    # mean update
    for j in range(n):
        mean[j] += sig * z[j] * 0.0  # z already divided; recompute directly
    for j in range(n):
        acc = 0.0
        for k in range(mu):
            acc += w[k] * X[order[k], j]
        mean[j] = acc
    # covariance update
    for j in range(n):
        for k in range(n):
            S[off + j * n + k] *= (1.0 - c1 - cmu)
    for j in range(n):
        for k in range(n):
            S[off + j * n + k] += c1 * pc[j] * pc[k]
    for k in range(mu):
        for j in range(n):
            yj = (X[order[k], j] - 0.0)
        # handled below
    for k in range(mu):
        y = np.zeros(n)
        for j in range(n):
            y[j] = (X[order[k], j] - mean_old(S, mean, j)) / sig
        for j in range(n):
            for k2 in range(n):
                S[off + j * n + k2] += cmu * w[k] * y[j] * y[k2]
    # best tracking
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        for j in range(n):
            bestx[j] = X[order[0], j]
    # store elites
    for k in range(L):
        for j in range(n):
            S[el + k * n + j] = X[order[k], j]
    S[0] = min(max(sig, 1e-12), 1e3)

@njit
def mean_old(S, mean, j):
    return mean[j]