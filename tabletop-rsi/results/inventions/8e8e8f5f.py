D = 11
G = 0.15
A = 8

@njit
def cholesky_from_S(S, off, n, Lmat):
    for i in range(n):
        for j in range(i + 1):
            s = S[off + i * n + j]
            for k in range(j):
                s -= Lmat[i, k] * Lmat[j, k]
            if i == j:
                if s < 1e-12:
                    s = 1e-12
                Lmat[i, j] = np.sqrt(s)
            else:
                Lmat[i, j] = s / Lmat[j, j]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.0
    S[4] = 0.0

    s0 = 0.5 * np.exp(G * u[0])
    S[0] = s0

    for j in range(n):
        S[A + j] = x0[j]
        S[A + n + j] = x0[j]
        S[A + 2 * n + j] = 0.0
        S[A + 3 * n + j] = 0.0

    off = A + 4 * n
    for i in range(n):
        for j in range(n):
            if i == j:
                S[off + i * n + j] = 1.0
            else:
                S[off + i * n + j] = 0.0

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    off = A + 4 * n
    B = np.zeros((n, n))
    cholesky_from_S(S, off, n, B)

    half = L // 2
    for k in range(half):
        z = np.zeros(n)
        for j in range(n):
            z[j] = np.random.normal()
        y = np.zeros(n)
        for j in range(n):
            s = 0.0
            for q in range(j + 1):
                s += B[j, q] * z[q]
            y[j] = s

        i1 = 2 * k
        i2 = 2 * k + 1
        for j in range(n):
            X[i1, j] = S[A + j] + sig * y[j]
            X[i2, j] = S[A + j] - sig * y[j]

@njit
def tell(S, n, L, u, X, F, order):
    c1 = 0.1 * np.exp(G * u[1])
    cmu = 0.25 * np.exp(G * u[2])
    cc = 0.3 * np.exp(G * u[3])
    cs = 0.3 * np.exp(G * u[4])
    damps = 1.0 * np.exp(G * u[5])
    stag_limit = 8.0 * np.exp(G * u[6])
    restart_mult = 2.0 * np.exp(G * u[7])
    cov_reset = 0.5 * np.exp(G * u[8])
    min_sigma = 1e-8 * np.exp(G * u[9])
    max_sigma = 10.0 * np.exp(G * u[10])

    if c1 > 0.5:
        c1 = 0.5
    if cmu > 0.8:
        cmu = 0.8
    if cc > 0.9:
        cc = 0.9
    if cs > 0.9:
        cs = 0.9
    if damps < 0.2:
        damps = 0.2
    if cov_reset > 1.0:
        cov_reset = 1.0
    if cov_reset < 0.0:
        cov_reset = 0.0
    if min_sigma < 1e-12:
        min_sigma = 1e-12
    if max_sigma < 1.0:
        max_sigma = 1.0

    sig = S[0]
    off = A + 4 * n
    old_mean = np.zeros(n)
    for j in range(n):
        old_mean[j] = S[A + j]

    mu = L // 2
    w = np.zeros(mu)
    wsum = 0.0
    for i in range(mu):
        w[i] = np.log(mu + 0.5) - np.log(i + 1.0)
        wsum += w[i]
    for i in range(mu):
        w[i] = w[i] / wsum

    mueff = 0.0
    for i in range(mu):
        mueff += w[i] * w[i]
    mueff = 1.0 / mueff

    mean_new = np.zeros(n)
    for j in range(n):
        s = 0.0
        for i in range(mu):
            s += w[i] * X[order[i], j]
        mean_new[j] = s

    Y = np.zeros((L, n))
    for i in range(mu):
        for j in range(n):
            Y[i, j] = (X[order[i], j] - old_mean[j]) / sig

    mean_shift = np.zeros(n)
    for j in range(n):
        mean_shift[j] = (mean_new[j] - old_mean[j]) / sig

    B = np.zeros((n, n))
    cholesky_from_S(S, off, n, B)

    zmean = np.zeros(n)
    for j in range(n):
        s = mean_shift[j]
        for k in range(j):
            s -= B[j, k] * zmean[k]
        zmean[j] = s / B[j, j]

    S[3] += 1.0
    gen = S[3]

    ps = np.zeros(n)
    for j in range(n):
        S[A + 3 * n + j] = (1.0 - cs) * S[A + 3 * n + j] + np.sqrt(cs * (2.0 - cs) * mueff) * zmean[j]
        ps[j] = S[A + 3 * n + j]

    norm_ps = 0.0
    for j in range(n):
        norm_ps += ps[j] * ps[j]
    norm_ps = np.sqrt(norm_ps)

    E = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    old_sigma = sig
    S[0] = old_sigma * np.exp((cs / damps) * (norm_ps / E - 1.0))
    if S[0] < min_sigma:
        S[0] = min_sigma
    if S[0] > max_sigma:
        S[0] = max_sigma

    for j in range(n):
        S[A + j] = mean_new[j]

    pc = np.zeros(n)
    for j in range(n):
        S[A + 2 * n + j] = (1.0 - cc) * S[A + 2 * n + j] + np.sqrt(cc * (2.0 - cc) * mueff) * mean_shift[j]
        pc[j] = S[A + 2 * n + j]

    norm_pc = 0.0
    for j in range(n):
        norm_pc += pc[j] * pc[j]
    norm_pc = np.sqrt(norm_pc)

    denom = 1.0 - np.exp(2.0 * gen * np.log(max(1.0 - cc, 1e-12)))
    if denom < 1e-12:
        denom = 1e-12
    hsig = 1.0
    if norm_pc / np.sqrt(denom) >= (1.4 + 2.0 / (n + 1.0)) * E:
        hsig = 0.0

    newC = np.zeros((n, n))
    base = 1.0 - c1 - cmu
    corr = c1 * (1.0 - hsig) * c1 * (2.0 - c1)
    for i in range(n):
        for j in range(n):
            oldc = S[off + i * n + j]
            val = base * oldc + c1 * (pc[i] * pc[j] + corr * oldc)
            for k in range(mu):
                val += cmu * w[k] * Y[k, i] * Y[k, j]
            newC[i, j] = val

    for i in range(n):
        for j in range(n):
            S[off + i * n + j] = newC[i, j]

    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + n + j] = X[order[0], j]
    else:
        S[2] += 1.0

    if S[2] > stag_limit or S[0] <= min_sigma:
        S[4] += 1.0
        s0 = 0.5 * np.exp(G * u[0])
        rcount = S[4]
        if rcount > 3.0:
            rcount = 3.0
        new_sigma = s0 * np.exp(rcount * np.log(max(restart_mult, 1.01)))
        if new_sigma < s0:
            new_sigma = s0
        S[0] = new_sigma
        if S[0] < min_sigma:
            S[0] = min_sigma
        if S[0] > max_sigma:
            S[0] = max_sigma

        for j in range(n):
            S[A + j] = S[A + n + j]
            S[A + 2 * n + j] = 0.0
            S[A + 3 * n + j] = 0.0

        for i in range(n):
            for j in range(n):
                if i == j:
                    S[off + i * n + j] = (1.0 - cov_reset) * S[off + i * n + j] + cov_reset
                else:
                    S[off + i * n + j] = (1.0 - cov_reset) * S[off + i * n + j]
        S[2] = 0.0