D = 17
G = 0.15


@njit
def capK(n):
    K = 600 // n
    if K > 30:
        K = 30
    if K < 6:
        K = 6
    return K


@njit
def gelim(A, b, n):
    # solve A x = b in place, A flat n*n, b flat n ; partial pivoting
    for col in range(n):
        piv = col
        best = abs(A[col * n + col])
        for r in range(col + 1, n):
            v = abs(A[r * n + col])
            if v > best:
                best = v
                piv = r
        if piv != col:
            for c in range(n):
                tmp = A[col * n + c]
                A[col * n + c] = A[piv * n + c]
                A[piv * n + c] = tmp
            tmp = b[col]
            b[col] = b[piv]
            b[piv] = tmp
        d = A[col * n + col]
        if abs(d) < 1e-300:
            d = 1e-300
        for r in range(col + 1, n):
            f = A[r * n + col] / d
            if f == 0.0:
                continue
            for c in range(col, n):
                A[r * n + c] -= f * A[col * n + c]
            b[r] -= f * b[col]
    x = b
    for i in range(n - 1, -1, -1):
        s = b[i]
        for c in range(i + 1, n):
            s -= A[i * n + c] * x[c]
        d = A[i * n + i]
        if abs(d) < 1e-300:
            d = 1e-300
        x[i] = s / d
    return


@njit
def fit_model(S, n, base_arc, K, cnt, xb, g):
    # linear least squares gradient around best-ever point, archive rows
    for j in range(n):
        g[j] = 0.0
    if cnt < 2:
        return 0
    Fb = S[1]
    sF = 0.0
    for k in range(cnt):
        t = S[base_arc + K * n + k] - Fb
        if t < 0.0:
            t = -t
        if t > sF:
            sF = t
    if sF < 1e-30:
        sF = 1.0
    A = np.zeros(n * n)
    b = np.zeros(n)
    for k in range(cnt):
        for i in range(n):
            di = S[base_arc + k * n + i] - xb[i]
            for jj in range(n):
                dj = S[base_arc + k * n + jj] - xb[jj]
                A[i * n + jj] += di * dj
        t = (S[base_arc + K * n + k] - Fb) / sF
        for i in range(n):
            di = S[base_arc + k * n + i] - xb[i]
            b[i] += di * t
    tr = 0.0
    for i in range(n):
        tr += A[i * n + i]
    md = tr / n
    if md < 1e-30:
        md = 1e-30
    lam = 1e-3 * np.exp(G * 0.0) * md
    for i in range(n):
        A[i * n + i] += lam
    gelim(A, b, n)
    for j in range(n):
        g[j] = b[j]
    return 1


@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.0
    S[4] = 0.2
    S[5] = 0.0
    S[6] = 0.0
    base_m = 8
    base_pc = 8 + n
    base_ps = 8 + 2 * n
    base_C = 8 + 3 * n
    base_best = base_C + n * n
    base_arc = base_best + n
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
    base_m = 8
    base_C = 8 + 3 * n
    base_best = base_C + n * n
    base_arc = base_best + n
    K = capK(n)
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
    half = 3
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
    # model slots 6 and 7
    cnt = int(S[5])
    gen = int(S[3])
    xb = np.zeros(n)
    for j in range(n):
        xb[j] = S[base_best + j]
    g = np.zeros(n)
    ok = 0
    if cnt >= 2 * n + 1 and gen >= 3:
        ok = fit_model(S, n, base_arc, K, cnt, xb, g)
    if ok == 0:
        for j in range(n):
            z[j] = np.random.normal()
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += Lmat[j * n + k] * z[k]
            y[j] = v
        for j in range(n):
            X[6, j] = S[base_m + j] + sig * y[j]
            X[7, j] = S[base_m + j] - sig * y[j]
    else:
        gn = 0.0
        for j in range(n):
            gn += g[j] * g[j]
        gn = np.sqrt(gn)
        if gn < 1e-30:
            gn = 1e-30
        stepA = sig * np.exp(G * u[15])
        for j in range(n):
            X[6, j] = xb[j] - (g[j] / gn) * stepA
        # diagonal quadratic Newton candidate
        for j in range(n):
            S2 = 0.0
            S3 = 0.0
            S4 = 0.0
            bt = 0.0
            bt2 = 0.0
            dmax = 0.0
            Fb = S[1]
            sF = 0.0
            for k in range(cnt):
                d = S[base_arc + k * n + j] - xb[j]
                if d < 0.0:
                    dd = -d
                else:
                    dd = d
                if dd > dmax:
                    dmax = dd
                t = S[base_arc + K * n + k] - Fb
                if t < 0.0:
                    tt = -t
                else:
                    tt = t
                if tt > sF:
                    sF = tt
            if sF < 1e-30:
                sF = 1.0
            for k in range(cnt):
                d = S[base_arc + k * n + j] - xb[j]
                t = (S[base_arc + K * n + k] - Fb) / sF
                S2 += d * d
                S3 += d * d * d
                S4 += d * d * d * d
                bt += d * t
                bt2 += d * d * t
            det = S2 * S4 - S3 * S3
            delta = -g[j] * stepA / gn
            if det > 1e-30 and S2 > 1e-30:
                gj = (bt * S4 - bt2 * S3) / det
                hj = (S2 * bt2 - S3 * bt) / det
                if hj > 1e-12:
                    dd = -gj / (2.0 * hj)
                    if dd < 0.0:
                        ddd = -dd
                    else:
                        ddd = dd
                    if ddd < 1e30:
                        delta = dd
            if dmax > 0.0:
                if delta < 0.0:
                    ddd = -delta
                else:
                    ddd = delta
                if ddd > 0.8 * dmax:
                    if delta > 0.0:
                        delta = 0.8 * dmax
                    else:
                        delta = -0.8 * dmax
            X[7, j] = xb[j] + delta


@njit
def tell(S, n, L, u, X, F, order):
    base_m = 8
    base_pc = 8 + n
    base_ps = 8 + 2 * n
    base_C = 8 + 3 * n
    base_best = base_C + n * n
    base_arc = base_best + n
    K = capK(n)

    sig = S[0]
    f_best = S[1]
    stuck = S[2]
    gen = S[3]
    succ_smooth = S[4]
    cnt = int(S[5])
    ptr = int(S[6])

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
    succ_tgt = 0.22 + G * u[10]
    if succ_tgt < 0.05: succ_tgt = 0.05
    if succ_tgt > 0.5: succ_tgt = 0.5
    succ_str = 0.30 + G * u[11]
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

    if stuck > stuck_thr:
        sig = sig * stuck_mul
        for i in range(n):
            for j in range(n):
                if i == j:
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j] + reset_frac * cov0_scale
                else:
                    S[base_C + i * n + j] = (1.0 - reset_frac) * S[base_C + i * n + j]
        for j in range(n):
            S[base_pc + j] = 0.0
            S[base_ps + j] = 0.0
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

    # archive push all L points
    for k in range(L):
        slot = ptr % K
        for j in range(n):
            S[base_arc + slot * n + j] = X[k, j]
        S[base_arc + K * n + slot] = F[k]
        ptr = ptr + 1
    if cnt < K:
        cnt = cnt + 1
    S[5] = cnt
    S[6] = ptr