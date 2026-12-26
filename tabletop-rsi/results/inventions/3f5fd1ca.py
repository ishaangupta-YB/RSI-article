D = 17
G = 0.15
KARCH = 8

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    base_m = 6
    base_pc = 6 + n
    base_ps = 6 + 2 * n
    base_C = 6 + 3 * n
    base_best = 6 + 4 * n
    base_arch = 6 + 5 * n
    base_archf = base_arch + KARCH * n
    sigma0 = 1.0 * np.exp(G * u[0])
    cov0 = 1.0 * np.exp(G * u[14])
    S[0] = sigma0
    for j in range(n):
        S[base_m + j] = x0[j]
        S[base_best + j] = x0[j]
        for a in range(KARCH):
            S[base_arch + a * n + j] = x0[j]
        for i in range(n):
            if i == j:
                S[base_C + i * n + j] = cov0
            else:
                S[base_C + i * n + j] = 0.0
    for a in range(KARCH):
        S[base_archf + a] = np.inf

@njit
def ask(S, n, L, u, X):
    base_m = 6
    base_C = 6 + 3 * n
    base_best = 6 + 4 * n
    base_arch = 6 + 5 * n
    narch = int(S[5])
    if narch > KARCH:
        narch = KARCH

    sig = S[0]
    trace = 0.0
    for i in range(n):
        trace += S[base_C + i * n + i]
    mean_diag = trace / n
    if mean_diag < 1e-30:
        mean_diag = 1e-30
    damp = 1e-10 * np.exp(G * u[12]) * mean_diag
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
    # half: covariance-adapted Gaussian (antithetic pairs)
    for i in range(half // 2):
        for j in range(n):
            z[j] = np.random.normal()
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += Lmat[j * n + k] * z[k]
            y[j] = v
        for j in range(n):
            X[2 * i, j] = S[base_m + j] + sig * y[j]
            X[2 * i + 1, j] = S[base_m + j] - sig * y[j]

    # half: DE/best/1 steps from the stored elites plus local noise
    Fw = 0.5 * np.exp(G * u[15])
    ns = 0.3 * np.exp(G * u[16])
    for k in range(half, L):
        for j in range(n):
            z[j] = np.random.normal()
        if narch < 2:
            for j in range(n):
                X[k, j] = S[base_best + j] + sig * ns * z[j]
        else:
            a = int(np.random.randint(0, narch))
            b = int(np.random.randint(0, narch))
            while b == a:
                b = int(np.random.randint(0, narch))
            for j in range(n):
                X[k, j] = (S[base_best + j]
                           + Fw * (S[base_arch + a * n + j] - S[base_arch + b * n + j])
                           + sig * ns * z[j])

@njit
def tell(S, n, L, u, X, F, order):
    base_m = 6
    base_pc = 6 + n
    base_ps = 6 + 2 * n
    base_C = 6 + 3 * n
    base_best = 6 + 4 * n
    base_arch = 6 + 5 * n
    base_archf = base_arch + KARCH * n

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
    if damps < 0.1:
        damps = 0.1

    stuck_thr = 6.0 + G * u[6]
    if stuck_thr < 0.5: stuck_thr = 0.5
    if stuck_thr > 50.0: stuck_thr = 50.0
    stuck_mul = 2.0 * np.exp(G * u[7])
    if stuck_mul > 20.0: stuck_mul = 20.0
    if stuck_mul < 1.0: stuck_mul = 1.0
    reset_frac = 0.15 + G * u[8]
    if reset_frac < 0.0: reset_frac = 0.0
    if reset_frac > 1.0: reset_frac = 1.0
    cb = 0.05 + G * u[9]
    if cb < 0.0: cb = 0.0
    if cb > 0.5: cb = 0.5
    succ_tgt = 0.22 + G * u[10]
    if succ_tgt < 0.05: succ_tgt = 0.05
    if succ_tgt > 0.5: succ_tgt = 0.5
    succ_str = 0.30 * np.exp(G * u[11])
    if succ_str > 2.0: succ_str = 2.0
    hsig_thr = 1.4 + G * u[13]
    cov0_scale = 1.0 * np.exp(G * u[14])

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

    cs2 = np.sqrt(cs * (2.0 - cs) * mueff)
    for j in range(n):
        S[base_ps + j] = (1.0 - cs) * S[base_ps + j] + cs2 * y_mean[j]

    nps = 0.0
    for j in range(n):
        nps += S[base_ps + j] * S[base_ps + j]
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

    # keep an elite archive; difference vectors are drawn from it
    fa = F[order[0]]
    narch = int(S[5])
    if narch > KARCH:
        narch = KARCH
    if narch > 0:
        worst = 0
        wf = S[base_archf + 0]
        for a in range(1, narch):
            vf = S[base_archf + a]
            if vf > wf:
                wf = vf
                worst = a
        if narch < KARCH:
            if fa < wf:
                for j in range(n):
                    S[base_arch + narch * n + j] = X[order[0], j]
                S[base_archf + narch] = fa
                S[5] = narch + 1.0
        else:
            if fa < wf:
                for j in range(n):
                    S[base_arch + worst * n + j] = X[order[0], j]
                S[base_archf + worst] = fa

    # gentle pull of the mean toward the best point ever seen
    for j in range(n):
        S[base_m + j] = S[base_m + j] + cb * (S[base_best + j] - S[base_m + j])

    if stuck > stuck_thr:
        sig = sig * stuck_mul
        for i in range(n):
            for j in range(n):
                if i == j:
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j] + reset_frac * cov0_scale
                else:
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j]
        # re-seed the archive around the current mean to restore difference diversity
        z = np.zeros(n)
        narch = int(S[5])
        if narch > KARCH:
            narch = KARCH
        for a in range(narch):
            for j in range(n):
                z[j] = np.random.normal()
            for j in range(n):
                S[base_arch + a * n + j] = S[base_m + j] + sig * 0.5 * z[j]
            S[base_archf + a] = np.inf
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