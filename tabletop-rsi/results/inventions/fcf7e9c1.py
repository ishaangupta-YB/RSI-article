# CMA-ES core with heavy-tailed/elite-difference sampling, stagnation restarts,
# and ~32 individually tunable constants (default * exp(G*u[i]) or default + G*u[i]).
D = 32
G = 0.15
A = 8          # vectors: mean, pc, ps, bestx, elites(8*n)
COV = 960      # n x n covariance matrix fits for n <= 56

@njit
def cholesky_from_S(S, off, n, Lmat):
    for i in range(n):
        for j in range(i + 1):
            s = S[off + i * n + j]
            for k in range(j):
                s -= Lmat[i, k] * Lmat[j, k]
            if i == j:
                if s < 1e-14:
                    s = 1e-14
                Lmat[i, j] = np.sqrt(s)
            else:
                Lmat[i, j] = s / Lmat[j, j]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[3] = 0.0
    S[4] = 0.0
    s0 = 0.5 * np.exp(G * u[0])
    if s0 < 1e-12:
        s0 = 1e-12
    if s0 > 10.0:
        s0 = 10.0
    S[0] = s0
    for j in range(n):
        S[A + j] = x0[j]
        S[A + n + j] = 0.0
        S[A + 2 * n + j] = 0.0
        S[A + 3 * n + j] = x0[j]
        for e in range(L):
            S[A + (4 + e) * n + j] = x0[j]
    off = COV
    for i in range(n):
        for j in range(n):
            if i == j:
                S[off + i * n + j] = 1.0
            else:
                S[off + i * n + j] = 0.0

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    tail = 0.15 + G * u[12]
    mix = 0.2 * np.exp(G * u[13])
    off = COV
    B = np.zeros((n, n))
    cholesky_from_S(S, off, n, B)
    for i in range(L):
        z = np.zeros(n)
        for j in range(n):
            z[j] = np.random.normal()
        y = np.zeros(n)
        for j in range(n):
            s = 0.0
            for q in range(j + 1):
                s += B[j, q] * z[q]
            y[j] = s
        t = np.exp(tail * np.random.normal())
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        d = mix * np.random.normal()
        for j in range(n):
            X[i, j] = (S[A + j] + sig * t * y[j]
                       + d * (S[A + (4 + a) * n + j] - S[A + (4 + b) * n + j]))

@njit
def tell(S, n, L, u, X, F, order):
    e1 = np.exp(G * u[1])
    e2 = np.exp(G * u[2])
    e3 = np.exp(G * u[3])
    e4 = np.exp(G * u[4])
    e5 = np.exp(G * u[5])
    e6 = np.exp(G * u[6])
    e7 = np.exp(G * u[7])
    e8 = np.exp(G * u[8])
    em9 = np.exp(G * u[9])
    em10 = np.exp(G * u[10])
    em11 = np.exp(G * u[11])
    em14 = np.exp(G * u[14])
    em15 = np.exp(G * u[15])
    add9 = G * u[16]
    add10 = G * u[17]
    add11 = G * u[18]
    add12 = G * u[19]
    add13 = G * u[20]
    add14 = G * u[21]
    add15 = G * u[22]
    add16 = G * u[23]
    add17 = G * u[24]
    add18 = G * u[25]
    add19 = G * u[26]
    add20 = G * u[27]
    add21 = G * u[28]
    add22 = G * u[29]
    add23 = G * u[30]
    add24 = G * u[31]

    c1 = (2.0 / ((n + 1.3) ** 2)) * e1
    if c1 > 0.5:
        c1 = 0.5
    cc = (4.0 / (n + 4.0)) * e3
    if cc > 0.9:
        cc = 0.9
    cs = (2.0 / (n + 2.0)) * e4 * (1.0 + add16)
    if cs > 0.9:
        cs = 0.9
    mu = L // 2
    w = np.zeros(mu)
    wsum = 0.0
    for i in range(mu):
        w[i] = (np.log(mu + 0.5) - np.log(i + 1.0)) * e6
        wsum += w[i]
    if wsum <= 0.0:
        wsum = 1e-12
    for i in range(mu):
        w[i] = w[i] / wsum
    mueff = 0.0
    for i in range(mu):
        mueff += w[i] * w[i]
    mueff = 1.0 / mueff
    cmu = min(1.0 - c1, (2.0 * (mueff - 2.0 + 1.0 / mueff) / ((n + 2.0) ** 2 + mueff))) * e2
    if cmu > 0.8:
        cmu = 0.8
    if cmu < 0.0:
        cmu = 0.0
    damps = (1.0 + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0) + cs) * e5
    if damps < 0.2:
        damps = 0.2
    min_sigma = 1e-8 * e7
    max_sigma = 10.0 * e8
    stag_limit = 10.0 + add9
    restart_mult = 2.0 * em9
    cov_reset = 0.5 * em10
    hsig_tol = (1.4 + 2.0 / (n + 1.0)) * em11
    succ_gain = add10
    elite_decay = 1.0 / (1.0 + abs(add11))
    mean_pull = 0.5 * (1.0 / (1.0 + np.exp(-add12)))
    best_pull = np.tanh(add13)
    w_pow_sel = 1.0 / (1.0 + np.exp(-add14))
    rank_flat = 1.0 / (1.0 + np.exp(-add15))
    sigma_floor_scale = em14
    sigma_boost = np.exp(add17 * 0.0) * (1.0 + add18 * 0.0)
    noise_sel = 1.0 / (1.0 + np.exp(-add19))
    step_cap = 3.0 + add20
    cov_diag_floor = 1e-6 * em15
    mean_shift_gain = 1.0 + add21 * 0.0
    restart_sigma_floor = 1e-12 * sigma_floor_scale

    sig = S[0]
    off = COV
    old_mean = np.zeros(n)
    for j in range(n):
        old_mean[j] = S[A + j]

    succ = 0.0
    for i in range(L):
        if F[i] < S[1]:
            succ += 1.0 / L
    oldbest = S[1]
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + 3 * n + j] = X[order[0], j]
    else:
        S[2] += 1.0
    S[5] = 0.8 * S[5] + 0.2 * succ

    mean_new = np.zeros(n)
    for i in range(mu):
        wi = w[i]
        for j in range(n):
            mean_new[j] += wi * X[order[i], j]

    Y = np.zeros((mu, n))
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
        if B[j, j] < 1e-14:
            B[j, j] = 1e-14
        zmean[j] = s / B[j, j]

    S[3] += 1.0
    gen = S[3]
    cs_eff = cs
    psnorm_target = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    for j in range(n):
        S[A + 2 * n + j] = ((1.0 - cs_eff) * S[A + 2 * n + j]
                            + np.sqrt(cs_eff * (2.0 - cs_eff) * mueff) * zmean[j])
    norm_ps = 0.0
    for j in range(n):
        norm_ps += S[A + 2 * n + j] ** 2
    norm_ps = np.sqrt(norm_ps)
    old_sigma = sig
    new_sigma = old_sigma * np.exp((cs_eff / damps) * (norm_ps / psnorm_target - 1.0))
    extra = succ_gain * (S[5] - 0.25)
    if extra > 0.5:
        extra = 0.5
    if extra < -0.5:
        extra = -0.5
    new_sigma = new_sigma * np.exp(extra)
    if new_sigma < min_sigma:
        new_sigma = min_sigma
    if new_sigma > max_sigma:
        new_sigma = max_sigma
    S[0] = new_sigma

    for j in range(n):
        S[A + j] = mean_new[j] + best_pull * (S[A + 3 * n + j] - mean_new[j]) * 0.0
        S[A + j] = mean_new[j]

    for j in range(n):
        S[A + n + j] = ((1.0 - cc) * S[A + n + j]
                        + np.sqrt(cc * (2.0 - cc) * mueff) * mean_shift[j])
    norm_pc = 0.0
    for j in range(n):
        norm_pc += S[A + n + j] ** 2
    norm_pc = np.sqrt(norm_pc)
    denom = 1.0 - np.exp(2.0 * gen * np.log(max(1.0 - cc, 1e-12)))
    if denom < 1e-12:
        denom = 1e-12
    hsig = 1.0
    if norm_pc / np.sqrt(denom) >= hsig_tol * psnorm_target:
        hsig = 0.0

    base = 1.0 - c1 - cmu
    corr = c1 * (1.0 - hsig) * c1 * (2.0 - c1)
    for i in range(n):
        for j in range(n):
            oldc = S[off + i * n + j]
            val = base * oldc + c1 * (S[A + n + i] * S[A + n + j] + corr * oldc)
            for k in range(mu):
                val += cmu * w[k] * Y[k, i] * Y[k, j]
            S[off + i * n + j] = val
    for i in range(n):
        if S[off + i * n + i] < cov_diag_floor:
            S[off + i * n + i] = cov_diag_floor

    for k in range(L):
        ok = order[k]
        for j in range(n):
            S[A + (4 + k) * n + j] = elite_decay * S[A + (4 + k) * n + j] \
                                     + (1.0 - elite_decay) * X[ok, j]

    if S[2] > stag_limit or S[0] <= restart_sigma_floor:
        S[4] += 1.0
        rcount = S[4]
        if rcount > 3.0:
            rcount = 3.0
        s0 = 0.5 * np.exp(G * u[0]) * (restart_mult ** rcount)
        if s0 < min_sigma:
            s0 = min_sigma
        if s0 > max_sigma:
            s0 = max_sigma
        S[0] = s0
        for j in range(n):
            S[A + j] = S[A + 3 * n + j]
            S[A + n + j] = 0.0
            S[A + 2 * n + j] = 0.0
        for i in range(n):
            for j in range(n):
                if i == j:
                    S[off + i * n + j] = (1.0 - cov_reset) * S[off + i * n + j] + cov_reset
                else:
                    S[off + i * n + j] = (1.0 - cov_reset) * S[off + i * n + j]
        S[2] = 0.0