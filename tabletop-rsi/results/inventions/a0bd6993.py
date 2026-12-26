D = 18
G = 0.15

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.0
    S[4] = 0.25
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
    damp = 1e-10 * mean_diag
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
    Z = np.zeros(half * n)
    for k in range(half):
        for j in range(n):
            Z[k * n + j] = np.random.normal()

    if n >= half:
        for k in range(half):
            for p in range(k):
                dot = 0.0
                for j in range(n):
                    dot += Z[k * n + j] * Z[p * n + j]
                dot = dot / n
                for j in range(n):
                    Z[k * n + j] -= dot * Z[p * n + j]
            nr = 0.0
            for j in range(n):
                nr += Z[k * n + j] * Z[k * n + j]
            nr = np.sqrt(nr)
            if nr < 1e-12:
                nr = 1e-12
            sc = np.sqrt(n) / nr
            for j in range(n):
                Z[k * n + j] *= sc

    y = np.zeros(n)
    for k in range(half):
        for j in range(n):
            v = 0.0
            for m2 in range(j + 1):
                v += Lmat[j * n + m2] * Z[k * n + m2]
            y[j] = v
        for j in range(n):
            X[k, j] = S[base_m + j] + sig * y[j]
            X[k + half, j] = S[base_m + j] - sig * y[j]

@njit
def tell(S, n, L, u, X, F, order):
    base_m = 5
    base_pc = 5 + n
    base_ps = 5 + 2 * n
    base_C = 5 + 3 * n
    base_best = base_C + n * n

    sig = S[0]
    sig_old = sig
    f_best = S[1]
    stuck = S[2]
    gen = S[3]
    succ_smooth = S[4]

    half = L // 2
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
    if retain < 0.1:
        scale = 0.9 / (ccov1 + ccovmu)
        ccov1 = ccov1 * scale
        ccovmu = ccovmu * scale
        retain = 0.1
    damps = damps_std * np.exp(G * u[5])
    if damps < 0.1: damps = 0.1

    stuck_thr = 6.0 + G * u[6]
    stuck_mul = 2.0 * np.exp(G * u[7])
    reset_frac = 0.15 + G * u[8]
    if reset_frac < 0.0: reset_frac = 0.0
    if reset_frac > 1.0: reset_frac = 1.0
    cb = 0.05 + G * u[9]
    if cb < 0.0: cb = 0.0
    if cb > 0.5: cb = 0.5
    succ_tgt = 0.25 + G * u[10]
    if succ_tgt < 0.05: succ_tgt = 0.05
    if succ_tgt > 0.5: succ_tgt = 0.5
    succ_str0 = 0.45 + G * u[11]
    if succ_str0 < 0.0: succ_str0 = 0.0
    hsig_thr = 1.4 + G * u[13]
    cov0_scale = 1.0 * np.exp(G * u[14])
    cneg = 0.4 + G * u[15]
    if cneg < 0.0: cneg = 0.0
    m0 = 1.0 + 0.3 * np.exp(G * u[16])
    succ_decay = 12.0 * np.exp(G * u[17])

    old_m = np.zeros(n)
    for j in range(n):
        old_m[j] = S[base_m + j]

    m_cma = np.zeros(n)
    for j in range(n):
        v = 0.0
        for k in range(mu):
            v += w[k] * X[order[k], j]
        m_cma[j] = v

    improved = 1.0 if F[order[0]] < f_best else 0.0

    alpha = 1.0 + (m0 - 1.0) * np.exp(-gen / 8.0)
    if improved < 0.5:
        alpha = 1.0
    m_new = np.zeros(n)
    for j in range(n):
        m_new[j] = old_m[j] + alpha * (m_cma[j] - old_m[j])

    y_mean = np.zeros(n)
    for j in range(n):
        y_mean[j] = (m_new[j] - old_m[j]) / sig_old

    cs2 = np.sqrt(cs * (2.0 - cs) * mueff)
    for j in range(n):
        S[base_ps + j] = (1.0 - cs) * S[base_ps + j] + cs2 * y_mean[j]

    nps = 0.0
    for j in range(n):
        nps += S[base_ps + j] * S[base_ps + j]
    nps = np.sqrt(nps)

    E_norm = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))

    sig = sig * np.exp((cs / damps) * (nps / E_norm - 1.0))

    succ_smooth = 0.7 * succ_smooth + 0.3 * improved
    succ_str = succ_str0 * np.exp(-gen / succ_decay)
    sig = sig * np.exp(succ_str * (succ_smooth - succ_tgt))

    gen1 = gen + 1.0
    horiz = np.sqrt(1.0 - np.power(1.0 - cc, 2.0 * gen1))
    hthr = hsig_thr * E_norm * horiz
    h = 1.0 if nps < hthr else 0.0
    cc2 = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        S[base_pc + j] = (1.0 - cc) * S[base_pc + j] + h * cc2 * y_mean[j]

    for j in range(n):
        S[base_m + j] = m_new[j]

    C_new = np.zeros(n * n)
    for i in range(n):
        for j in range(n):
            C_new[i * n + j] = retain * S[base_C + i * n + j]
    for i in range(n):
        pi = S[base_pc + i]
        for j in range(n):
            C_new[i * n + j] += ccov1 * pi * S[base_pc + j]
    for k in range(mu):
        wk = w[k]
        idx = order[k]
        for i in range(n):
            yi = (X[idx, i] - old_m[i]) / sig_old
            for j in range(n):
                yj = (X[idx, j] - old_m[j]) / sig_old
                C_new[i * n + j] += ccovmu * wk * yi * yj

    if cneg > 0.0:
        for k in range(mu):
            idx = order[k]
            if idx < half:
                pidx = idx + half
            else:
                pidx = idx - half
            isgood = 0
            for kk in range(mu):
                if order[kk] == pidx:
                    isgood = 1
                    break
            if isgood == 0:
                wk = w[k] * cneg
                for i in range(n):
                    yi = (X[pidx, i] - old_m[i]) / sig_old
                    for j in range(n):
                        yj = (X[pidx, j] - old_m[j]) / sig_old
                        C_new[i * n + j] -= ccovmu * wk * yi * yj

    trace = 0.0
    for i in range(n):
        trace += C_new[i * n + i]
    mean_diag = trace / n
    if mean_diag < 1e-30:
        mean_diag = 1e-30
    jitter = 1e-10 * mean_diag
    for i in range(n):
        C_new[i * n + i] += jitter
    for i in range(n):
        for j in range(n):
            S[base_C + i * n + j] = C_new[i * n + j]

    if F[order[0]] < f_best:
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
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j] + reset_frac * cov0_scale
                else:
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j]
        stuck = 0.0

    for j in range(n):
        S[base_m + j] = S[base_m + j] + cb * (S[base_best + j] - S[base_m + j])

    if sig < 1e-12:
        sig = 1e-12
    if sig > 1e3:
        sig = 1e3

    S[0] = sig
    S[1] = f_best
    S[2] = stuck
    S[3] = gen + 1.0
    S[4] = succ_smooth