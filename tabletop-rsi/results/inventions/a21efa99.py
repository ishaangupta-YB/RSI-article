# Hybrid CMA-ES / elite-difference optimizer.
# Layout of S:
#   S[0 .. n*n-1]     covariance C, row-major
#   VEC=3200: mean, best, 8 elites, p_sig, p_c  (VEC+10n .. VEC+12n ends <= 3872 for n<=56)
#   scalars near 4000

VEC = 3200

@njit
def chol(A, C, n):
    for i in range(n):
        for j in range(i + 1):
            s = C[i * n + j]
            for k in range(j):
                s -= A[i * n + k] * A[j * n + k]
            if i == j:
                A[i * n + j] = np.sqrt(max(s, 1e-14))
            else:
                A[i * n + j] = s / A[j * n + j]

@njit
def solveL(A, b, n):
    x = np.zeros(n)
    for i in range(n):
        s = b[i]
        for k in range(i):
            s -= A[i * n + k] * x[k]
        x[i] = s / A[i * n + i]
    return x

@njit
def solveCinv(A, v, n):
    w = solveL(A, v, n)          # A w = v
    x = np.zeros(n)
    for i in range(n - 1, -1, -1):
        s = w[i]
        for k in range(i + 1, n):
            s -= A[k * n + i] * x[k]
        x[i] = s / A[i * n + i]
    return x

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    for j in range(n):
        S[j * n + j] = 1.0
    for j in range(n):
        S[VEC + j] = x0[j]           # mean
        S[VEC + n + j] = x0[j]       # best point
        S[VEC + 10 * n + j] = 0.0    # p_sig
        S[VEC + 11 * n + j] = 0.0    # p_c
        for k in range(8):
            S[VEC + (2 + k) * n + j] = x0[j]
    S[4000] = 1.0                    # step size
    S[4001] = np.inf                 # best value
    S[4002] = 0.0                    # rounds since improvement
    S[4003] = 0.25                   # smoothed success

@njit
def ask(S, n, L, u, X):
    m = S[VEC:VEC + n]
    sig = S[4000]
    A = np.zeros(n * n)
    chol(A, S, n)
    Lh = L // 2
    for i in range(Lh):
        z = np.random.normal(0.0, 1.0, n)
        for j in range(n):
            s = m[j]
            for k in range(j + 1):
                s += sig * A[j * n + k] * z[k]
            X[i, j] = s
    # DE-style half: moves along differences of stored elites / best point
    for i in range(Lh, L):
        t = np.exp(0.4 * np.random.normal())
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        c = np.random.randint(0, L)
        base = S[VEC + n:VEC + 2 * n] if np.random.rand() < 0.5 else S[VEC + (2 + a) * n:VEC + (3 + a) * n]
        for j in range(n):
            d = 0.8 * (S[VEC + (2 + b) * n + j] - S[VEC + (2 + c) * n + j])
            X[i, j] = base[j] + t * (d + sig * 0.05 * np.random.normal())

@njit
def tell(S, n, L, u, X, F, order):
    m = S[VEC:VEC + n]
    best = S[VEC + n:VEC + 2 * n]
    ps = S[VEC + 10 * n:VEC + 11 * n]
    pc = S[VEC + 11 * n:VEC + 12 * n]
    sig = S[4000]

    mu = L // 2
    w = np.zeros(L)
    for k in range(mu):
        w[k] = np.log(mu + 0.5) - np.log(k + 1)
    ssum = 0.0
    for k in range(mu):
        ssum += w[k]
    for k in range(mu):
        w[k] /= ssum
    mu_eff = 0.0
    for k in range(mu):
        mu_eff += w[k] * w[k]
    mu_eff = 1.0 / mu_eff

    cc = 4.0 / (n + 4.0)
    c1 = 2.0 / ((n + 1.3) ** 2 + mu_eff)
    cmu = min(1.0 - c1 - 1e-8, 2.0 * (mu_eff - 2.0 + 1.0 / mu_eff) / ((n + 2.0) ** 2 + mu_eff))
    cs = (mu_eff + 2.0) / (n + mu_eff + 5.0)
    ds = 1.0 + cs + 2.0 * max(0.0, np.sqrt((mu_eff - 1.0) / (n + 1.0)) - 1.0)
    en = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))

    # success / improvement bookkeeping
    old = S[4001]
    succ = 0.0
    for i in range(L):
        if F[i] < old:
            succ += 1.0 / L
    if F[order[0]] < old:
        S[4001] = F[order[0]]
        S[4002] = 0.0
        for j in range(n):
            best[j] = X[order[0], j]
    else:
        S[4002] += 1.0
    S[4003] = 0.8 * S[4003] + 0.2 * succ

    # recombination: mean update
    dm = np.zeros(n)
    for k in range(mu):
        for j in range(n):
            dm[j] += w[k] * (X[order[k], j] - m[j])
    z = dm / sig
    for j in range(n):
        m[j] += dm[j]

    # step path
    A = np.zeros(n * n)
    chol(A, S, n)
    cinvz = solveCinv(A, z, n)
    fac = np.sqrt(cs * (2.0 - cs) * mu_eff)
    for j in range(n):
        ps[j] = (1.0 - cs) * ps[j] + fac * cinvz[j]
    pn = 0.0
    for j in range(n):
        pn += ps[j] * ps[j]
    pn = np.sqrt(pn)
    sig *= np.exp((cs / ds) * (pn / en - 1.0))

    # covariance updates
    facc = np.sqrt(cc * (2.0 - cc) * mu_eff)
    for j in range(n):
        pc[j] = (1.0 - cc) * pc[j] + facc * z[j]
    for i in range(n):
        for j in range(n):
            S[i * n + j] *= (1.0 - c1 - cmu)
            S[i * n + j] += c1 * pc[i] * pc[j]
    for k in range(mu):
        yk = np.zeros(n)
        for j in range(n):
            yk[j] = (X[order[k], j] - (m[j] - dm[j])) / sig
        for i in range(n):
            for j in range(n):
                S[i * n + j] += cmu * w[k] * yk[i] * yk[j]
    for j in range(n):
        S[j * n + j] = max(S[j * n + j], 1e-14)

    # store elites sorted
    for k in range(L):
        for j in range(n):
            S[VEC + (2 + k) * n + j] = X[order[k], j]

    # safety: no improvement for long -> push step size back up
    if S[4002] > 12.0:
        sig *= 1.5
        S[4002] = 6.0
    S[4000] = min(max(sig, 1e-12), 1e3)