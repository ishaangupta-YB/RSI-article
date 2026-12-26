D = 14
G = 0.15
A = 64
LAM = 8

@njit
def chol_of(S, n, C0, L):
    for i in range(n):
        for j in range(i + 1):
            s = 0.0
            for k in range(j):
                s += S[C0 + i * n + k] * S[C0 + j * n + k]
            if i == j:
                v = S[C0 + i * n + i] - s
                L[i * n + i] = np.sqrt(v) if v > 1e-14 else 1e-14
            else:
                den = L[j * n + j]
                L[i * n + j] = (S[C0 + i * n + j] - s) / den if den > 0 else 0.0

@njit
def matvec(L, n, v, out):
    for i in range(n):
        s = 0.0
        for k in range(i + 1):
            s += L[i * n + k] * v[k]
        out[i] = s

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[0] = 0.5 * np.exp(G * u[0])
    Z0 = A + 4 * n
    C0 = Z0 + LAM * n
    for j in range(n):
        S[A + j] = x0[j]
        S[A + n + j] = x0[j]
        S[A + 2 * n + j] = 0.0
        S[A + 3 * n + j] = 0.0
        S[C0 + j * n + j] = 1.0

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    Z0 = A + 4 * n
    C0 = Z0 + LAM * n
    Lc = np.zeros((n, n))
    chol_of(S, n, C0, Lc)
    tmp = np.zeros(n)
    for i in range(L):
        for j in range(n):
            z = np.random.normal()
            S[Z0 + i * n + j] = z
        matvec(Lc, n, S[Z0 + i * n: Z0 + i * n + n], tmp) if False else None
        # matvec with explicit loop (avoid slicing issues)
        for j in range(n):
            s = 0.0
            for k in range(j + 1):
                s += Lc[j * n + k] * S[Z0 + i * n + k]
            tmp[j] = s
        for j in range(n):
            X[i, j] = S[A + j] + sig * tmp[j]

@njit
def tell(S, n, L, u, X, F, order):
    sig = S[0]
    Z0 = A + 4 * n
    C0 = Z0 + LAM * n
    lam = L
    mu = lam // 2
    # weights
    wraw = np.zeros(lam)
    for i in range(lam):
        wraw[i] = np.log((lam + 0.5) / (i + 1))
    sp = 0.0
    for i in range(mu):
        sp += wraw[i]
    sn = 0.0
    for i in range(mu, lam):
        sn += wraw[i]
    wpos = np.zeros(lam)
    for i in range(mu):
        wpos[i] = wraw[i] / sp
    meff = 0.0
    for i in range(mu):
        meff += wpos[i] ** 2
    meff = 1.0 / meff
    act = 0.5 * np.exp(G * u[6])
    wneg = np.zeros(lam)
    for i in range(mu, lam):
        wneg[i] = -act * wraw[i] / sn
    # constants
    cc = (4.0 / (n + 4.0)) * np.exp(G * u[1])
    c1 = (2.0 / ((n + 1.3) ** 2 + meff)) * np.exp(G * u[2])
    cmu = min(1.0 - c1 - 1e-8, (meff - 2.0 + 1.0 / meff) / ((n + 2.0) ** 2 + meff)) * np.exp(G * u[3])
    cs = ((meff + 2.0) / (n + meff + 5.0)) * np.exp(G * u[4])
    damp = (1.0 + 2.0 * max(0.0, np.sqrt((meff - 1.0) / (n + 1.0)) - 1.0) + cs) * np.exp(G * u[5])
    cb = np.tanh(G * u[9]) * 0.3
    # recompute L
    Lc = np.zeros((n, n))
    chol_of(S, n, C0, Lc)
    y = np.zeros((lam, n))
    for r in range(lam):
        i = order[r]
        for j in range(n):
            s = 0.0
            for k in range(j + 1):
                s += Lc[j * n + k] * S[Z0 + i * n + k]
            y[r, j] = s
    # weighted z (for ps approximation) and y recombination
    zw = np.zeros(n)
    for r in range(mu):
        i = order[r]
        for j in range(n):
            zw[j] += wpos[r] * S[Z0 + i * n + j]
    yw = np.zeros(n)
    for j in range(n):
        s = 0.0
        for k in range(j + 1):
            s += Lc[j * n + k] * zw[k]
        yw[j] = s
    # best tracking
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        for j in range(n):
            S[A + n + j] = X[order[0], j]
    # paths
    ccsqrt = np.sqrt(cc * (2.0 - cc) * meff)
    cssqrt = np.sqrt(cs * (2.0 - cs) * meff)
    for j in range(n):
        S[A + 2 * n + j] = (1.0 - cc) * S[A + 2 * n + j] + ccsqrt * yw[j]
        S[A + 3 * n + j] = (1.0 - cs) * S[A + 3 * n + j] + cssqrt * zw[j]
    # mean update
    for j in range(n):
        S[A + j] += sig * yw[j] + cb * (S[A + n + j] - S[A + j])
    # covariance update
    for i in range(n):
        for j in range(n):
            S[C0 + i * n + j] *= (1.0 - c1 - cmu)
    pc = S[A + 2 * n: A + 3 * n] if False else None
    for i in range(n):
        for j in range(n):
            S[C0 + i * n + j] += c1 * S[A + 2 * n + i] * S[A + 2 * n + j]
    for r in range(lam):
        w = wpos[r] if r < mu else wneg[r]
        if w == 0.0:
            continue
        for i in range(n):
            for j in range(n):
                S[C0 + i * n + j] += cmu * w * y[r, i] * y[r, j]
    # keep diagonal positive
    for i in range(n):
        if S[C0 + i * n + i] < 1e-14:
            S[C0 + i * n + i] = 1e-14
    # sigma update via path
    psn = 0.0
    for j in range(n):
        psn += S[A + 3 * n + j] ** 2
    psn = np.sqrt(psn)
    chin = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    sig *= np.exp((cs / damp) * (psn / chin - 1.0))
    sig = min(max(sig, 1e-12), 1e3)
    S[0] = sig