NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 8
C = 4000

@njit
def controls(S, n, L, u, f):
    for c in range(NC):
        v = 0.0
        for a in range(NF):
            v += G * u[c * NF + a] * f[a]
        S[C + c] = v

@njit
def cholesky(Cf, Lf, n):
    # Cf flattened n x n (row major), returns lower-triangular Lf with C = L L^T
    eps = 1e-14
    for attempt in range(6):
        ok = 1
        for i in range(n):
            s = Cf[i * n + i]
            for k in range(i):
                s -= Lf[i * n + k] ** 2
            if s <= eps:
                s = eps
                ok = 0
            Lf[i * n + i] = np.sqrt(s)
            for j in range(i + 1, n):
                v = Cf[j * n + i]
                for k in range(i):
                    v -= Lf[i * n + k] * Lf[j * n + k]
                Lf[j * n + i] = v / Lf[i * n + i]
        if ok:
            return
        eps *= 100.0
    # last resort: diagonal fallback
    for i in range(n):
        for j in range(n):
            Lf[i * n + j] = 0.0
        Lf[i * n + i] = np.sqrt(max(Cf[i * n + i], eps))

@njit
def matvec(Lf, v, out, n):
    for i in range(n):
        s = 0.0
        for k in range(i + 1):
            s += Lf[i * n + k] * v[k]
        out[i] = s

@njit
def forwardsub(Lf, v, out, n):
    for i in range(n):
        s = v[i]
        for k in range(i):
            s -= Lf[i * n + k] * out[k]
        out[i] = s / Lf[i * n + i]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    f = np.zeros(NF)
    f[0] = 1.0
    f[1] = np.log(n / 5.0)
    controls(S, n, L, u, f)
    S[0] = 0.7 * np.exp(S[C + 0])       # sigma0
    B = A + 4 * n
    for j in range(n):
        S[A + j] = x0[j]                # mean
        S[A + 2 * n + j] = x0[j]        # best point
        S[B + j * n + j] = 1.0          # C = I
    S[2] = 0.0                          # stagnation rounds

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    B = A + 4 * n
    Lf = np.zeros(n * n)
    cholesky(S[B:B + n * n], Lf, n)
    tmp = np.zeros(n)
    for i in range(L):
        t = 1.0 + 0.0
        for j in range(n):
            tmp[j] = np.random.normal()
        matvec(Lf, tmp, tmp, n)
        for j in range(n):
            X[i, j] = S[A + j] + sig * tmp[j]

@njit
def tell(S, n, L, u, X, F, order):
    B = A + 4 * n
    sig = S[0]
    mu = L // 2
    # weights
    w = np.zeros(L)
    for i in range(mu):
        w[i] = np.log(mu + 0.5) - np.log(i + 1)
    s = 0.0
    for i in range(L):
        s += w[i]
    for i in range(L):
        w[i] = w[i] / s
    mueff = 0.0
    for i in range(L):
        mueff += w[i] * w[i]
    mueff = 1.0 / mueff
    n_ = float(n)
    cc = (4.0 / (n_ + 4.0)) * np.exp(S[C + 1])
    cs = ((mueff + 2.0) / (n_ + mueff + 3.0)) * np.exp(S[C + 2])
    ds = 1.0 + cs + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n_ + 1.0)) - 1.0) * np.exp(S[C + 3])
    c1 = (2.0 / ((n_ + 1.3) ** 2 + mueff)) * np.exp(S[C + 4])
    cmu = min(1.0 - c1, (2.0 * (mueff - 1.0 + 1.0 / mueff) / ((n_ + 2.0) ** 2 + mueff))) * np.exp(S[C + 5])
    ridge = np.exp(S[C + 6]) * 1e-8
    ccov = c1 + cmu

    # weighted mean step y_w over top mu
    yw = np.zeros(n)
    for k in range(mu):
        r = order[k]
        for j in range(n):
            yw[j] += w[k] * (X[r, j] - S[A + j]) / sig
    # p_c
    ccs = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        S[A + n + j] = (1.0 - cc) * S[A + n + j] + ccs * yw[j]
    # p_s via C^{-1/2} y_w  (forward substitution with lower L)
    Lf = np.zeros(n * n)
    cholesky(S[B:B + n * n], Lf, n)
    v = np.zeros(n)
    forwardsub(Lf, yw, v, n)
    css = np.sqrt(cs * (2.0 - cs) * mueff)
    for j in range(n):
        S[A + 2 * n + j] = (1.0 - cs) * S[A + 2 * n + j] + css * v[j]
    pn = 0.0
    for j in range(n):
        pn += S[A + 2 * n + j] ** 2
    pn = np.sqrt(pn)
    chin = np.sqrt(n_) * (1.0 - 1.0 / (4.0 * n_) + 1.0 / (21.0 * n_ * n_))
    sig *= np.exp((cs / ds) * (pn / chin - 1.0))
    sig = min(max(sig, 1e-12), 1e3)
    S[0] = sig

    # mean update
    for j in range(n):
        S[A + j] += sig * yw[j]

    # covariance update
    for i in range(n):
        for jj in range(n):
            S[B + i * n + jj] *= (1.0 - ccov)
    for i in range(n):
        for jj in range(n):
            S[B + i * n + jj] += c1 * S[A + n + i] * S[A + n + jj]
    for k in range(mu):
        r = order[k]
        for i in range(n):
            yi = (X[r, i] - S[A + i]) / sig
            # careful: mean already updated; recompute y from old mean is fine approx
        # do it properly below
    # redo rank-mu with old mean stored implicitly: recompute using pre-update mean
    # (mean was updated; store old mean first)
    # simplest: recompute y relative to updated mean is wrong; redo:
    for k in range(mu):
        r = order[k]
        for i in range(n):
            yi = (X[r, i] - (S[A + i] - sig * yw[i])) / sig
            for jj in range(n):
                yj = (X[r, jj] - (S[A + jj] - sig * yw[jj])) / sig
                S[B + i * n + jj] += cmu * w[k] * yi * yj
    for i in range(n):
        S[B + i * n + i] += ridge * (1.0 + abs(S[B + i * n + i]))

    # best tracking
    old = S[1]
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + 3 * n + j] = X[order[0], j]
    else:
        S[2] += 1.0

    # features for control tuning
    succ = 0.0
    for i in range(L):
        if F[i] < old:
            succ += 1.0 / L
    f = np.zeros(NF)
    f[0] = 1.0
    f[1] = np.log(n / 5.0)
    f[2] = np.tanh(S[2] / 5.0)
    f[3] = 2.0 * (succ - 0.2)
    f[4] = np.tanh((F[order[L // 2]] - F[order[0]]) / (abs(F[order[0]]) + 1e-12))
    f[5] = pn / chin - 1.0
    f[6] = np.log(max(sig, 1e-9)) * 0.1
    f[7] = 1.0 if F[order[0]] < old else -1.0
    controls(S, n, L, u, f)