NF = 8          # tuners we read from u
G = 0.15
OFF_SIG = 0
OFF_PATHS = 16          # p_s (56), p_c (56) -> mean at 128
OFF_MEAN = 128
OFF_BEST = 184
OFF_C = 256             # n*n up to 3136 -> ends 3391
OFF_EL = 3400           # L*n elites, ends 3400+448=3848 < 4096

@njit
def tun(u, k, D):
    i = k if k < D else 0
    return np.exp(G * u[i])

@njit
def chol(C, n, L):
    for j in range(n):
        s = C[j * n + j]
        for k in range(j):
            s -= L[j * n + k] * L[j * n + k]
        if s <= 0.0:
            s = 1e-14
        L[j * n + j] = np.sqrt(s)
        for i in range(j + 1, n):
            s2 = C[i * n + j]
            for k in range(j):
                s2 -= L[i * n + k] * L[j * n + k]
            L[i * n + j] = s2 / L[j * n + j]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[OFF_SIG] = 0.6 * tun(u, 0, D)
    for j in range(n):
        S[OFF_MEAN + j] = x0[j]
        S[OFF_BEST + j] = x0[j]
        S[OFF_C + j * n + j] = 1.0
    for k in range(L):
        for j in range(n):
            S[OFF_EL + k * n + j] = x0[j]

@njit
def ask(S, n, L, u, X):
    sig = S[OFF_SIG]
    mix = 0.15 * tun(u, 7, D)
    Lc = np.zeros((n, n))
    chol_view = S[OFF_C]
    # build local lower-tri copy
    for i in range(n):
        for j in range(n):
            Lc[i, j] = S[OFF_C + i * n + j]
    for i in range(L):
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        for j in range(n):
            z = np.random.normal()
            y = 0.0
            for k in range(j + 1):
                y += Lc[j, k] * 0.0  # placeholder
            X[i, j] = 0.0
    # real sampling
    for i in range(L):
        z = np.zeros(n)
        for j in range(n):
            z[j] = np.random.normal()
        y = np.zeros(n)
        for j in range(n):
            s = 0.0
            for k in range(j + 1):
                s += Lc[j, k] * z[k]
            y[j] = s
        for j in range(n):
            X[i, j] = S[OFF_MEAN + j] + sig * y[j]
        if np.random.random() < 0.25:
            a = np.random.randint(0, L)
            b = np.random.randint(0, L)
            for j in range(n):
                X[i, j] += mix * (S[OFF_EL + a * n + j] - S[OFF_EL + b * n + j])

@njit
def tell(S, n, L, u, X, F, order):
    D_ = D
    t1 = tun(u, 1, D_)
    t2 = tun(u, 2, D_)
    t3 = tun(u, 3, D_)
    t4 = tun(u, 4, D_)
    t5 = tun(u, 5, D_)
    t6 = tun(u, 6, D_)
    mu = L // 2
    w = np.zeros(L)
    for i in range(mu):
        w[i] = np.log(mu + 1.0) - np.log(i + 1.0)
    sw = 0.0
    for i in range(mu):
        sw += w[i]
    for i in range(mu):
        w[i] /= sw
    mu_eff = 0.0
    for i in range(mu):
        mu_eff += w[i] * w[i]
    mu_eff = 1.0 / mu_eff
    cc = (4.0 + mu_eff / n) / (n + 4.0 + 2.0 * mu_eff / n) * t4
    cs = (mu_eff + 2.0) / (n + mu_eff + 5.0) * t3
    c1 = 2.0 / ((n + 1.3) ** 2 + mu_eff) * t1
    cmu = min(1.0 - c1, 2.0 * (mu_eff - 2.0 + 1.0 / mu_eff) / ((n + 2.0) ** 2 + mu_eff)) * t2
    chi = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    damps = 1.0 + 2.0 * max(0.0, np.sqrt((mu_eff - 1.0) / (n + 1.0)) - 1.0) + cs
    damps *= t5

    sig = S[OFF_SIG]
    y_w = np.zeros(n)
    for j in range(n):
        s = 0.0
        for k in range(mu):
            s += w[k] * (X[order[k], j] - S[OFF_MEAN + j]) / sig
        y_w[j] = s
    # whitened step for p_s
    Lc = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            Lc[i, j] = S[OFF_C + i * n + j]
    z_s = np.zeros(n)
    for j in range(n):
        s = y_w[j]
        for k in range(j):
            s -= Lc[j, k] * z_s[k]
        if Lc[j, j] > 1e-14:
            z_s[j] = s / Lc[j, j]
        else:
            z_s[j] = 0.0
    ps = np.zeros(n)
    for j in range(n):
        ps[j] = S[OFF_PATHS + j]
    cs_ = cs
    fac = np.sqrt(cs_ * (2.0 - cs_) * mu_eff)
    nps = 0.0
    for j in range(n):
        ps[j] = (1.0 - cs_) * ps[j] + fac * z_s[j]
        nps += ps[j] * ps[j]
    nps = np.sqrt(nps)
    for j in range(n):
        S[OFF_PATHS + j] = ps[j]
    sig *= np.exp((cs_ / damps) * (nps / chi - 1.0))
    S[OFF_SIG] = min(max(sig, 1e-12), 1e6)

    pc = np.zeros(n)
    for j in range(n):
        pc[j] = S[OFF_PATHS + n + j]
    facc = np.sqrt(cc * (2.0 - cc) * mu_eff)
    for j in range(n):
        pc[j] = (1.0 - cc) * pc[j] + facc * y_w[j]
        S[OFF_PATHS + n + j] = pc[j]
    # mean update
    cm = 1.0 * t6
    for j in range(n):
        S[OFF_MEAN + j] += cm * sig * y_w[j]
    # covariance update
    for i in range(n):
        for jj in range(n):
            v = (1.0 - c1 - cmu) * S[OFF_C + i * n + jj]
            v += c1 * pc[i] * pc[jj]
            s2 = 0.0
            for k in range(mu):
                yk_i = (X[order[k], i] - S[OFF_MEAN + j] * 0.0 - (S[OFF_MEAN + i] - cm * sig * y_w[i])) / sig
                yk_j = (X[order[k], jj] - (S[OFF_MEAN + jj] - cm * sig * y_w[jj])) / sig
                s2 += w[k] * yk_i * yk_j
            v += cmu * s2
            S[OFF_C + i * n + jj] = v
    # elites storage
    for k in range(L):
        for j in range(n):
            S[OFF_EL + k * n + j] = X[order[k], j]