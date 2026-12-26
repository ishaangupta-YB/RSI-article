D = 10
G = 0.15

# S layout: S[0]=sigma, S[1..n]=mean, S[1+n..1+2n]=p_s, S[1+2n..1+3n]=p_c,
# C at 1+3n (n*n), best point at 1+3n+n*n, best value after it, counters at S[2],S[4].

@njit
def chol(S, n, off, A):
    for j in range(n):
        s = 0.0
        for k in range(j):
            s += A[j, k] * A[j, k]
        d = S[off + j * n + j] - s
        if d < 1e-14:
            d = 1e-14
        A[j, j] = np.sqrt(d)
        for i in range(j + 1, n):
            s2 = 0.0
            for k in range(j):
                s2 += A[i, k] * A[j, k]
            A[i, j] = (S[off + i * n + j] - s2) / A[j, j]

@njit
def fwd(A, n, y, z):
    for i in range(n):
        s = 0.0
        for k in range(i):
            s += A[i, k] * z[k]
        z[i] = (y[i] - s) / A[i, i]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    c = np.zeros(D)
    for i in range(D):
        c[i] = np.exp(G * u[i])
    sig0 = 0.6 * c[0]
    S[0] = sig0
    S[4] = sig0
    off_c = 1 + 3 * n
    for j in range(n):
        S[1 + j] = x0[j]
        S[off_c + j * n + j] = 1.0
        S[1 + 3 * n + n * n + j] = x0[j]
    S[1 + 3 * n + n * n + n] = np.inf

@njit
def ask(S, n, L, u, X):
    c = np.zeros(D)
    for i in range(D):
        c[i] = np.exp(G * u[i])
    off_c = 1 + 3 * n
    off_b = off_c + n * n
    sigma = S[0]
    A = np.zeros((n, n))
    chol(S, n, off_c, A)
    p_big = 0.05 * c[6]
    big = 3.0 * c[7]
    for i in range(L):
        if np.random.rand() < p_big:
            for j in range(n):
                n1 = np.random.normal()
                n2 = abs(np.random.normal()) + 1e-9
                X[i, j] = S[off_b + j] + sigma * big * (n1 / n2)
        else:
            for j in range(n):
                z = np.random.normal()
                s = 0.0
                for k in range(j + 1):
                    pass
                # x = m + sigma * A z
                X[i, j] = S[1 + j]
            for j in range(n):
                zj = np.random.normal()
                for r in range(n):
                    X[i, r] += sigma * A[r, j] * zj

@njit
def tell(S, n, L, u, X, F, order):
    c = np.zeros(D)
    for i in range(D):
        c[i] = np.exp(G * u[i])
    off_c = 1 + 3 * n
    off_b = off_c + n * n
    sigma = S[0]
    mu = L // 2
    # weights
    w = np.zeros(L)
    tot = 0.0
    for k in range(mu):
        w[k] = np.log(mu + 1.0) - np.log(k + 1.0)
        tot += w[k]
    for k in range(mu):
        w[k] /= tot
    mueff = 0.0
    for k in range(mu):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff
    cs = ((mueff + 2.0) / (n + mueff + 3.0)) * c[1]
    cc = ((4.0 + mueff / n) / (n + 4.0 + 2.0 * mueff / n)) * c[2]
    c1 = (2.0 / ((n + 1.3) ** 2 + mueff)) * c[3]
    cmu = min(1.0 - c1, 2.0 * (mueff - 2.0 + 1.0 / mueff) / ((n + 2.0) ** 2 + mueff)) * c[4]
    ds = (1.0 + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0) + cs) * c[5]

    # best tracking
    if F[order[0]] < S[off_b + n]:
        S[off_b + n] = F[order[0]]
        for j in range(n):
            S[off_b + j] = X[order[0], j]
        S[2] = 0
    else:
        S[2] += 1

    m_old = np.zeros(n)
    for j in range(n):
        m_old[j] = S[1 + j]
    m_new = np.zeros(n)
    for k in range(mu):
        r = order[k]
        for j in range(n):
            m_new[j] += w[k] * X[r, j]
    y_w = np.zeros(n)
    for j in range(n):
        y_w[j] = (m_new[j] - m_old[j]) / sigma
    A = np.zeros((n, n))
    chol(S, n, off_c, A)
    z_w = np.zeros(n)
    fwd(A, n, y_w, z_w)
    ps = np.zeros(n)
    for j in range(n):
        ps[j] = S[1 + n + j]
    f = np.sqrt(cs * (2.0 - cs) * mueff)
    nps = 0.0
    for j in range(n):
        ps[j] = (1.0 - cs) * ps[j] + f * z_w[j]
        S[1 + n + j] = ps[j]
        nps += ps[j] * ps[j]
    nps = np.sqrt(nps)
    chi = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    sigma *= np.exp((cs / ds) * (nps / chi - 1.0))
    if sigma < 1e-12:
        sigma = 1e-12
    if sigma > 1e3:
        sigma = 1e3
    S[0] = sigma

    pc = np.zeros(n)
    for j in range(n):
        pc[j] = S[1 + 2 * n + j]
    g = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        pc[j] = (1.0 - cc) * pc[j] + g * y_w[j]
        S[1 + 2 * n + j] = pc[j]

    # covariance update
    for j in range(n):
        for k2 in range(n):
            v = S[off_c + j * n + k2]
            S[off_c + j * n + k2] = (1.0 - c1 - cmu) * v
    for j in range(n):
        for k2 in range(n):
            S[off_c + j * n + k2] += c1 * pc[j] * pc[k2]
    for k in range(mu):
        r = order[k]
        for j in range(n):
            y_i = (X[r, j] - m_old[j]) / sigma
            # accumulate per-coordinate pair needs storage; do double loop
        # rank-mu done below with temp
    tmp = np.zeros((n, n))
    for k in range(mu):
        r = order[k]
        for j in range(n):
            tmp[j][0] = 0.0
    for k in range(mu):
        r = order[k]
        for j in range(n):
            yj = (X[r, j] - m_old[j]) / sigma
            for k2 in range(n):
                yk2 = (X[r, k2] - m_old[j] * 0.0)  # placeholder replaced below
    # simpler explicit rank-mu
    for j in range(n):
        for k2 in range(n):
            acc = 0.0
            for k in range(mu):
                r = order[k]
                acc += w[k] * ((X[r, j] - m_old[j]) / sigma) * ((X[r, k2] - m_old[k2]) / sigma)
            S[off_c + j * n + k2] += cmu * acc
    # mean move
    for j in range(n):
        S[1 + j] = m_new[j]
    # stagnation reset
    if S[2] > 30.0 * (n + 2) and sigma < 1e-3 * S[4]:
        S[0] = 0.5 * S[4]
        for j in range(n):
            S[1 + n + j] = 0.0
            S[1 + 2 * n + j] = 0.0
        for j in range(n):
            for k2 in range(n):
                S[off_c + j * n + k2] = 1.0 if j == k2 else 0.0
        S[2] = 0