D = 34
G = 0.15


@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.0
    S[4] = 0.2
    base_m = 5
    base_pc = 5 + n
    base_ps = 5 + 2 * n
    base_C = 5 + 3 * n
    base_best = base_C + n * n
    S[0] = 1.0 * np.exp(G * u[0])
    cov0 = 1.0 * np.exp(G * u[14])
    for j in range(n):
        S[base_m + j] = x0[j]
        S[base_best + j] = x0[j]
        for i in range(n):
            if i == j:
                S[base_C + i * n + j] = cov0
            else:
                S[base_C + i * n + j] = 0.0


@njit
def ask(S, n, L, u, X):
    base_m = 5
    base_C = 5 + 3 * n
    sig = S[0]
    trace = 0.0
    for i in range(n):
        trace += S[base_C + i * n + i]
    mean_diag = trace / n
    if mean_diag < 1e-30:
        mean_diag = 1e-30
    chol_damp_rel = 1e-10 * np.exp(G * u[12])
    damp = chol_damp_rel * mean_diag
    Lmat = np.zeros(n * n)
    for i in range(n):
        for j in range(i + 1):
            s = S[base_C + i * n + j]
            for k in range(j):
                s -= Lmat[i * n + k] * Lmat[j * n + k]
            if i == j:
                if s < damp:
                    s = damp
                Lmat[i * n + j] = np.sqrt(s)
            else:
                Lmat[i * n + j] = s / Lmat[j * n + j]
    half = L // 2
    z = np.zeros(n)
    y = np.zeros(n)
    for i in range(half):
        for j in range(n):
            z[j] = np.random.normal()
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += Lmat[j * n + k] * z[k]
            y[j] = v
        for j in range(n):
            X[i, j] = S[base_m + j] + sig * y[j]
            X[i + half, j] = S[base_m + j] - sig * y[j]


@njit
def tell(S, n, L, u, X, F, order):
    base_m = 5
    base_pc = 5 + n
    base_ps = 5 + 2 * n
    base_C = 5 + 3 * n
    base_best = base_C + n * n

    sig = S[0]
    f_best = S[1]
    stuck = S[2]
    gen = S[3]
    succ_smooth = S[4]

    mu = L // 2
    w = np.zeros(L)
    tot = 0.0
    for k in range(mu):
        w[k] = (np.log(mu + 0.5) - np.log(k + 1.0)) * np.exp(G * u[15 + k])
        tot += w[k]
    for k in range(mu):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(mu):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    cc_std = (4.0 + mueff / n) / (n + 4.0 + 2.0 * mueff / n)
    cs_std = (mueff + 2.0) / (n + mueff + 5.0)
    ccov1_std = 2.0 / ((n + 1.3) * (n + 1.3) + mueff)
    ccovmu_std = 2.0 * (mueff - 2.0 + 1.0 / mueff) / ((n + 2.0) * (n + 2.0) + mueff)
    damps_std = 1.0 + cs_std + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0)

    cc = cc_std * np.exp(G * u[1])
    if cc > 1.0: cc = 1.0
    if cc < 0.0: cc = 0.0
    cs = cs_std * np.exp(G * u[2])
    if cs > 1.0: cs = 1.0
    if cs < 0.0: cs = 0.0
    ccov1 = ccov1_std * np.exp(G * u[3])
    if ccov1 > 0.5: ccov1 = 0.5
    if ccov1 < 0.0: ccov1 = 0.0
    ccovmu = ccovmu_std * np.exp(G * u[4])
    if ccovmu > 0.5: ccovmu = 0.5
    if ccovmu < 0.0: ccovmu = 0.0
    retain = 1.0 - ccov1 - ccovmu
    retain_min = 0.1 + G * u[31]
    if retain_min < 0.0: retain_min = 0.0
    if retain_min > 0.5: retain_min = 0.5
    if retain < retain_min:
        scale = (1.0 - retain_min) / (ccov1 + ccovmu)
        ccov1 = ccov1 * scale
        ccovmu = ccovmu * scale
        retain = retain_min
    damps = damps_std * np.exp(G * u[5])
    if damps < 0.1: damps = 0.1

    stuck_thr = 6.0 + G * u[6]
    if stuck_thr < 0.5: stuck_thr = 0.5
    stuck_mul = 2.0 * np.exp(G * u[7])
    if stuck_mul < 0.1: stuck_mul = 0.1
    reset_frac = 0.15 + G * u[8]
    if reset_frac < 0.0: reset_frac = 0.0
    if reset_frac > 1.0: reset_frac = 1.0
    off_reset_mult = np.exp(G * u[26])
    if off_reset_mult < 0.0: off_reset_mult = 0.0
    if off_reset_mult > 3.0: off_reset_mult = 3.0
    off_reset = reset_frac * off_reset_mult
    if off_reset > 1.0: off_reset = 1.0
    cb = 0.05 + G * u[9]
    if cb < 0.0: cb = 0.0
    if cb > 0.5: cb = 0.5
    cb = cb * np.exp(G * u[33])
    succ_tgt = 0.22 + G * u[10]
    if succ_tgt < 0.05: succ_tgt = 0.05
    if succ_tgt > 0.5: succ_tgt = 0.5
    succ_str = 0.30 + G * u[11]
    hsig_thr = 1.4 + G * u[13]
    cov0_init = 1.0 * np.exp(G * u[14])
    cov0_reset = 1.0 * np.exp(G * u[29])

    alpha = 0.8 + G * u[19]
    if alpha < 0.05: alpha = 0.05
    if alpha > 0.99: alpha = 0.99
    beta = 1.0 - alpha

    E_norm = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    E_norm = E_norm * np.exp(G * u[20])

    old_m = np.zeros(n)
    for j in range(n):
        old_m[j] = S[base_m + j]

    m_new = np.zeros(n)
    for j in range(n):
        v = 0.0
        for k in range(mu):
            v += w[k] * X[order[k], j]
        m_new[j] = v

    y_mean = np.zeros(n)
    for j in range(n):
        y_mean[j] = (m_new[j] - old_m[j]) / sig

    cs2 = np.sqrt(cs * (2.0 - cs) * mueff) * np.exp(G * u[27])
    for j in range(n):
        S[base_ps + j] = (1.0 - cs) * S[base_ps + j] + cs2 * y_mean[j]

    nps = 0.0
    for j in range(n):
        nps += S[base_ps + j] * S[base_ps + j]
    nps = np.sqrt(nps)

    sig = sig * np.exp((cs / damps) * (nps / E_norm - 1.0))

    tol = G * u[32]
    if tol < 0.0: tol = 0.0
    improved = 1.0 if F[order[0]] < f_best + tol * abs(f_best) else 0.0
    succ_smooth = alpha * succ_smooth + beta * improved
    sig = sig * np.exp(succ_str * (succ_smooth - succ_tgt))

    gen1 = gen + 1.0
    horiz = np.sqrt(1.0 - np.power(1.0 - cc, 2.0 * gen1))
    horiz = horiz * np.exp(G * u[21])
    hthr = hsig_thr * E_norm * horiz
    h = 1.0 if nps < hthr else 0.0
    cc2 = np.sqrt(cc * (2.0 - cc) * mueff) * np.exp(G * u[28])
    for j in range(n):
        S[base_pc + j] = (1.0 - cc) * S[base_pc + j] + h * cc2 * y_mean[j]

    for j in range(n):
        S[base_m + j] = m_new[j]

    off_retain_mult = np.exp(G * u[22])
    if off_retain_mult < 0.0: off_retain_mult = 0.0
    if off_retain_mult > 3.0: off_retain_mult = 3.0
    C_new = np.zeros(n * n)
    for i in range(n):
        for j in range(n):
            r = retain
            if i != j:
                r = retain * off_retain_mult
            C_new[i * n + j] = r * S[base_C + i * n + j]
    for i in range(n):
        pi = S[base_pc + i]
        for j in range(n):
            C_new[i * n + j] += ccov1 * pi * S[base_pc + j]
    for k in range(mu):
        wk = w[k]
        if wk == 0.0:
            continue
        idx = order[k]
        for i in range(n):
            yi = (X[idx, i] - old_m[i]) / sig
            for j in range(n):
                yj = (X[idx, j] - old_m[j]) / sig
                C_new[i * n + j] += ccovmu * wk * yi * yj
    trace = 0.0
    for i in range(n):
        trace += C_new[i * n + i]
    mean_diag = trace / n
    if mean_diag < 1e-30:
        mean_diag = 1e-30
    jitter = 1e-10 * np.exp(G * u[25]) * mean_diag
    for i in range(n):
        C_new[i * n + i] += jitter
    for i in range(n):
        for j in range(n):
            S[base_C + i * n + j] = C_new[i * n + j]

    if F[order[0]] < f_best + tol * abs(f_best):
        f_best = F[order[0]]
        stuck = 0.0
        for j in range(n):
            S[base_best + j] = X[order[0], j]
    else:
        stuck = stuck + 1.0

    if stuck > stuck_thr:
        sig = sig * stuck_mul
        for i in range(n):
            for j in range(n):
                if i == j:
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j] + reset_frac * cov0_reset
                else:
                    S[base_C + i * n + j] = (1.0 - off_reset) * S[base_C + i * n + j]
        stuck = 0.0

    for j in range(n):
        S[base_m + j] = S[base_m + j] + cb * (S[base_best + j] - S[base_m + j])

    sig_min = 1e-12 * np.exp(G * u[23])
    sig_max = 1e3 * np.exp(G * u[24])
    if sig < sig_min:
        sig = sig_min
    if sig > sig_max:
        sig = sig_max

    S[0] = sig
    S[1] = f_best
    S[2] = stuck
    S[3] = gen + 1.0
    S[4] = succ_smooth