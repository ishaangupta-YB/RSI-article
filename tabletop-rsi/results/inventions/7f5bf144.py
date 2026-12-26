D = 24
G = 0.15
OFFC = 16

@njit
def cget(S, n, i, j):
    return S[OFFC + i * n + j]

@njit
def cset(S, n, i, j, v):
    S[OFFC + i * n + j] = v

@njit
def cholesky_inplace(S, n):
    # lower triangle -> L, upper triangle keeps symmetric C
    for i in range(n):
        for j in range(i + 1):
            s = cget(S, n, i, j)
            for k in range(j):
                s -= cget(S, n, i, k) * cget(S, n, j, k)
            if i == j:
                if s <= 0.0:
                    s = 1e-14
                cset(S, n, i, i, s ** 0.5)
            else:
                d = cget(S, n, j, j)
                if d > 1e-300:
                    cset(S, n, i, j, s / d)
                else:
                    cset(S, n, i, j, 0.0)

@njit
def rebuildC(S, n):
    for i in range(n):
        for j in range(i):
            cset(S, n, i, j, cget(S, n, j, i))

@njit
def whiten(Lflat, n, y, z):
    for i in range(n):
        s = y[i]
        for k in range(i):
            s -= Lflat[i * n + k] * z[k]
        z[i] = s / Lflat[i * n + i]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    sig0 = 1.0 * np.exp(G * u[0])
    cov0 = 1.0 * np.exp(G * u[14])
    S[0] = sig0
    S[1] = np.inf
    offm = OFFC + n * n
    offb = offm + 4 * n
    for j in range(n):
        S[offm + j] = x0[j]
        S[offb + j] = x0[j]
        cset(S, n, j, j, cov0)

@njit
def ask(S, n, L, u, X):
    offm = OFFC + n * n
    sig = S[0]
    cholesky_inplace(S, n)
    for i in range(L):
        for j in range(n):
            y = 0.0
            for k in range(j + 1):
                z = np.random.normal()
                y += cget(S, n, j, k) * z
            X[i, j] = S[offm + j] + sig * y

@njit
def tell(S, n, L, u, X, F, order):
    offm = OFFC + n * n
    offpc = offm + n
    offps = offpc + n
    offb = offps + n

    sig = S[0]
    f_best = S[1]
    stuck = S[2]
    gen = S[3]
    succ_smooth = S[4]

    mu = L // 2
    w = np.zeros(L)
    tot = 0.0
    for k in range(mu):
        w[k] = np.log(mu + 0.5) - np.log(k + 1.0)
        tot += w[k]
    for k in range(mu):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(mu):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    cc_std = (4.0 + mueff / n) / (n + 4.0 + 2.0 * mueff / n)
    cs_std = (mueff + 2.0) / (n + mueff + 5.0)
    c1_std = 2.0 / ((n + 1.3) * (n + 1.3) + mueff)
    cmu_std = 2.0 * (mueff - 2.0 + 1.0 / mueff) / ((n + 2.0) * (n + 2.0) + mueff)
    damps_std = 1.0 + cs_std + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0)

    cc = cc_std * np.exp(G * u[1])
    if cc > 1.0: cc = 1.0
    if cc < 0.0: cc = 0.0
    cs = cs_std * np.exp(G * u[2])
    if cs > 1.0: cs = 1.0
    if cs < 0.0: cs = 0.0
    c1 = c1_std * np.exp(G * u[3])
    if c1 > 0.5: c1 = 0.5
    if c1 < 0.0: c1 = 0.0
    cmu = cmu_std * np.exp(G * u[4])
    if cmu > 0.5: cmu = 0.5
    if cmu < 0.0: cmu = 0.0
    retain = 1.0 - c1 - cmu
    if retain < 0.05:
        scale = 0.95 / (c1 + cmu)
        c1 = c1 * scale
        cmu = cmu * scale
        retain = 0.05
    damps = damps_std * np.exp(G * u[5])
    if damps < 0.1: damps = 0.1
    cneg = 0.5 + G * u[6]
    if cneg < 0.0: cneg = 0.0
    if cneg > 2.0: cneg = 2.0
    hsig_thr = 1.4 * np.exp(G * u[7])
    stuck_thr = 6.0 + G * u[8]
    if stuck_thr < 1.0: stuck_thr = 1.0
    stuck_mul = 2.0 * np.exp(G * u[9])
    reset_frac = 0.15 + G * u[10]
    if reset_frac < 0.0: reset_frac = 0.0
    if reset_frac > 0.9: reset_frac = 0.9
    cb = 0.05 + G * u[11]
    if cb < 0.0: cb = 0.0
    if cb > 0.5: cb = 0.5
    succ_tgt = 0.22 + G * u[12]
    if succ_tgt < 0.05: succ_tgt = 0.05
    if succ_tgt > 0.5: succ_tgt = 0.5
    succ_str = 0.30 + G * u[13]
    if succ_str < 0.0: succ_str = 0.0
    if succ_str > 1.0: succ_str = 1.0
    cov0_scale = 1.0 * np.exp(G * u[14])
    jitter_rel = np.exp(G * u[15])
    wpow = 1.0 + G * u[16]
    if wpow < 0.1: wpow = 0.1
    if wpow > 3.0: wpow = 3.0

    # re-weighted weights with exponent
    tot = 0.0
    for k in range(mu):
        w[k] = (np.log(mu + 0.5) - np.log(k + 1.0)) ** wpow
        tot += w[k]
    for k in range(mu):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(mu):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    old_m = np.zeros(n)
    for j in range(n):
        old_m[j] = S[offm + j]

    m_new = np.zeros(n)
    for k in range(mu):
        idx = order[k]
        wk = w[k]
        for j in range(n):
            m_new[j] += wk * X[idx, j]

    y_mean = np.zeros(n)
    for j in range(n):
        y_mean[j] = (m_new[j] - old_m[j]) / sig

    # rebuild C, cholesky, save L
    rebuildC(S, n)
    cholesky_inplace(S, n)
    Lmat = np.zeros(n * n)
    for i in range(n):
        for j in range(i + 1):
            Lmat[i * n + j] = cget(S, n, i, j)
    # restore C (upper intact)
    rebuildC(S, n)

    zmean = np.zeros(n)
    whiten(Lmat, n, y_mean, zmean)

    cs2 = np.sqrt(cs * (2.0 - cs) * mueff)
    for j in range(n):
        S[offps + j] = (1.0 - cs) * S[offps + j] + cs2 * zmean[j]

    nps = 0.0
    for j in range(n):
        nps += S[offps + j] * S[offps + j]
    nps = np.sqrt(nps)
    E_norm = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))

    sig = sig * np.exp((cs / damps) * (nps / E_norm - 1.0))

    improved = 1.0 if F[order[0]] < f_best else 0.0
    succ_smooth = 0.8 * succ_smooth + 0.2 * improved
    sig = sig * np.exp(succ_str * (succ_smooth - succ_tgt))

    gen1 = gen + 1.0
    horiz = np.sqrt(1.0 - np.power(1.0 - cc, 2.0 * gen1))
    hthr = hsig_thr * E_norm * horiz
    h = 1.0 if nps < hthr else 0.0
    cc2 = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        S[offpc + j] = (1.0 - cc) * S[offpc + j] + h * cc2 * y_mean[j]

    for j in range(n):
        S[offm + j] = m_new[j] + cb * (S[offb + j] - m_new[j])

    Cnew = np.zeros(n * n)
    for i in range(n):
        for j in range(n):
            Cnew[i * n + j] = retain * cget(S, n, i, j)
    for i in range(n):
        pi = S[offpc + i]
        for j in range(n):
            Cnew[i * n + j] += c1 * pi * S[offpc + j]
    for k in range(mu):
        wk = w[k]
        idx = order[k]
        for i in range(n):
            yi = (X[idx, i] - old_m[i]) / sig
            for j in range(n):
                yj = (X[idx, j] - old_m[j]) / sig
                Cnew[i * n + j] += cmu * wk * yi * yj
    # active negative weights on worst mu
    negw = np.zeros(L)
    totn = 0.0
    for k in range(mu):
        negw[L - 1 - k] = -(np.log(mu + 0.5) - np.log(k + 1.0)) ** wpow
        totn += negw[L - 1 - k]
    for k in range(L):
        if negw[k] != 0.0:
            negw[k] = negw[k] / abs(totn) * mu
    for k in range(L):
        wn = negw[k]
        if wn == 0.0:
            continue
        idx = k
        for i in range(n):
            yi = (X[idx, i] - old_m[i]) / sig
            for j in range(n):
                yj = (X[idx, j] - old_m[j]) / sig
                Cnew[i * n + j] += cneg * cmu * wn * yi * yj

    trace = 0.0
    for i in range(n):
        trace += Cnew[i * n + i]
    mean_diag = trace / n
    if mean_diag < 1e-30:
        mean_diag = 1e-30
    jitter = jitter_rel * 1e-10 * mean_diag
    for i in range(n):
        Cnew[i * n + i] += jitter
    for i in range(n):
        for j in range(n):
            cset(S, n, i, j, Cnew[i * n + j])

    if F[order[0]] < f_best:
        f_best = F[order[0]]
        stuck = 0.0
        for j in range(n):
            S[offb + j] = X[order[0], j]
    else:
        stuck = stuck + 1.0

    if stuck > stuck_thr:
        sig = sig * stuck_mul
        for i in range(n):
            for j in range(n):
                if i == j:
                    cset(S, n, i, j, (1.0 - reset_frac) * cget(S, n, i, j) + reset_frac * cov0_scale)
                else:
                    cset(S, n, i, j, (1.0 - reset_frac) * cget(S, n, i, j))
        stuck = 0.0

    if sig < 1e-12:
        sig = 1e-12
    if sig > 1e3:
        sig = 1e3

    S[0] = sig
    S[1] = f_best
    S[2] = stuck
    S[3] = gen + 1.0
    S[4] = succ_smooth