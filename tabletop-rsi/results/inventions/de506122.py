NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 8
C = 4000
BASE = 3900.0


@njit
def offs(n, K):
    me = A
    be = A + n
    ps = A + 2 * n
    pc = A + 3 * n
    el = A + 4 * n          # 8 elite slots: el + e*n
    ar = A + 12 * n         # archive points
    cov = ar + K * n
    return me, be, ps, pc, el, ar, cov


@njit
def controls(S, n, L, u, f):
    for c in range(NC):
        v = 0.0
        for a in range(NF):
            v += G * u[c * NF + a] * f[a]
        S[C + c] = v


@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[3] = 0.2
    f = np.zeros(NF)
    f[0] = 1.0
    f[5] = np.log(n / 5.0)
    controls(S, n, L, u, f)
    S[0] = 0.5
    K = int((3800 - A - 12 * n - n * n) / n)
    if K < 2:
        K = 2
    if K > 24:
        K = 24
    S[7] = K
    me, be, ps, pc, el, ar, cov = offs(n, K)
    for j in range(n):
        S[me + j] = x0[j]
        S[be + j] = x0[j]
        S[ps + j] = 0.0
        S[pc + j] = 0.0
        for e in range(L):
            S[el + e * n + j] = x0[j]
    for i in range(n * n):
        S[cov + i] = 0.0
    for j in range(n):
        S[cov + j * n + j] = 1.0
    S[BASE_AV] = 0.0


BASE_AV = 3950


@njit
def chol(S, n, cov):
    for i in range(n):
        for j in range(i + 1):
            s = S[cov + i * n + j]
            for k in range(j):
                s -= S[cov + i * n + k] * S[cov + j * n + k]
            if i == j:
                if s <= 1e-14:
                    s = 1e-14
                S[cov + i * n + j] = np.sqrt(s)
            else:
                S[cov + j * n + i] = s / S[cov + j * n + j]
                S[cov + i * n + j] = 0.0
    # copy lower back (chol wrote into lower triangle)
    for i in range(n):
        for j in range(i):
            S[cov + i * n + j] = S[cov + j * n + i]
            S[cov + j * n + i] = 0.0
    for i in range(n):
        S[cov + i * n + i] = S[cov + i * n + i]


@njit
def linsolve(S, n, cov, rhs, out):
    # forward substitution L z = rhs with L lower in cov
    for i in range(n):
        s = rhs[i]
        for k in range(i):
            s -= S[cov + i * n + k] * out[k]
        out[i] = s / S[cov + i * n + i]


@njit
def ask(S, n, L, u, X):
    sig = S[0]
    drift = np.exp(S[C + 3]) - 1.0
    mix = np.tanh(S[C + 4])
    tail = np.tanh(S[C + 5])
    K = int(S[7])
    me, be, ps, pc, el, ar, cov = offs(n, K)
    chol(S, n, cov)
    # model direction from archive (computed in tell, stored in pc region? use ps temp)
    md = 0.0
    mdx = S[C + 6]
    for i in range(L):
        t = np.exp(tail * np.random.normal())
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        d = mix * np.random.normal()
        # sample z
        z = np.zeros(n)
        for j in range(n):
            z[j] = np.random.normal()
        use_model = 0
        if i >= L // 2 and mdx > 0.5:
            use_model = 1
        for j in range(n):
            s = 0.0
            for k in range(j + 1):
                s += S[cov + j * n + k] * z[k]
            X[i, j] = (S[me + j] + sig * t * s
                       + drift * sig * S[ps + j]
                       + d * (S[el + a * n + j] - S[el + b * n + j]))
            if use_model == 1:
                X[i, j] += sig * t * mdx * np.random.normal() * S[pc + j]


@njit
def fitmodel(S, n, K, ar, me, pc):
    # least squares gradient on archive
    cnt = int(S[BASE_AV])
    if cnt < n + 2:
        for j in range(n):
            S[pc + j] = 0.0
        S[C + 6] = 0.0
        return
    xb = np.zeros(n)
    vb = 0.0
    m = min(cnt, K)
    for k in range(m):
        for j in range(n):
            xb[j] += S[ar + k * n + j]
        vb += S[BASE_V + k]
    for j in range(n):
        xb[j] /= m
    vb /= m
    Gm = np.zeros(n * n)
    rh = np.zeros(n)
    for k in range(m):
        dv = S[BASE_V + k] - vb
        for j in range(n):
            dxj = S[ar + k * n + j] - xb[j]
            rh[j] += dxj * dv
            for l in range(n):
                Gm[j * n + l] += dxj * (S[ar + k * n + l] - xb[l])
    # ridge solve
    for j in range(n):
        Gm[j * n + j] += 1e-9 * (1.0 + Gm[j * n + j])
    g = np.zeros(n)
    for i in range(n):
        piv = Gm[i * n + i]
        if abs(piv) < 1e-12:
            piv = 1e-12
        for j in range(i + 1, n):
            f2 = Gm[j * n + i] / piv
            rh[j] -= f2 * rh[i]
            for l in range(i, n):
                Gm[j * n + l] -= f2 * Gm[i * n + l]
    for i in range(n - 1, -1, -1):
        s = rh[i]
        for l in range(i + 1, n):
            s -= Gm[i * n + l] * g[l]
        g[i] = s / Gm[i * n + i]
    nrm = 0.0
    for j in range(n):
        nrm += g[j] * g[j]
    nrm = np.sqrt(nrm) + 1e-12
    for j in range(n):
        S[pc + j] = -g[j] / nrm
    S[C + 6] = np.tanh(nrm)


BASE_V = 3960


@njit
def tell(S, n, L, u, X, F, order):
    sig = S[0]
    succ = 0.0
    for i in range(L):
        if F[i] < S[1]:
            succ += 1.0 / L
    old = S[1]
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + 2 * n + j] = X[order[0], j]
    else:
        S[2] += 1.0
    S[3] = 0.8 * S[3] + 0.2 * succ
    plen = 0.0
    for j in range(n):
        plen += S[A + n + j] ** 2
    K = int(S[7])
    me, be, ps, pc, el, ar, cov = offs(n, K)
    f = np.zeros(NF)
    f[0] = 1.0
    f[1] = 2 * (succ - 0.2)
    f[2] = 5 * (S[3] - 0.2)
    f[3] = np.tanh(S[2] / 5.0)
    f[4] = np.sqrt(plen / n) - 0.5
    f[5] = np.log(n / 5.0)
    f[6] = np.tanh((F[order[L // 2]] - F[order[0]]) / (abs(F[order[0]]) + 1e-12))
    f[7] = 1.0 if F[order[0]] < old else -1.0
    controls(S, n, L, u, f)
    sel = np.exp(min(S[C + 1], 3.0))
    cm = 2.0 / (1.0 + np.exp(-S[C + 2]))
    cb = np.tanh(S[C + 6] * 0.0 + np.tanh(S[C + 6]))
    # archive update
    cnt = int(S[BASE_AV])
    for k in range(L):
        slot = (cnt + k) % K
        for j in range(n):
            S[ar + slot * n + j] = X[k, j]
        S[BASE_V + slot] = F[k]
    S[BASE_AV] = float(cnt + L)
    fitmodel(S, n, K, ar, me, pc)
    # weighted mean and paths
    tot = 0.0
    for k in range(L):
        tot += np.exp(-sel * k)
    zbar = np.zeros(n)
    for j in range(n):
        dz = 0.0
        for k in range(L):
            dz += np.exp(-sel * k) / tot * (X[order[k], j] - S[me + j]) / sig
        S[ps + j] = 0.7 * S[ps + j] + 0.7 * dz
        zbar[j] = dz
        S[me + j] += cm * sig * dz + cb * (S[A + 2 * n + j] - S[me + j])
        for k in range(L):
            S[el + k * n + j] = X[order[k], j]
    # pc path
    cc = 0.4
    mueff = 0.0
    wsum = 0.0
    for k in range(L):
        wsum += np.exp(-sel * k)
    for k in range(L):
        w = np.exp(-sel * k) / wsum
        mueff += w * w
    mueff = 1.0 / mueff
    cs = 0.3
    linsolve(S, n, cov, zbar, S[A + 5 * n: A + 5 * n + n] if False else np.zeros(0)) if False else None
    # simpler: update covariance rank-mu directly
    c1 = 2.0 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1 - c1, 2.0 * (mueff - 2 + 1.0 / mueff) / ((n + 2) ** 2 + mueff))
    for i in range(n * n):
        S[cov + i] *= (1 - c1 - cmu)
    for k in range(L):
        w = np.exp(-sel * k) / wsum
        for j in range(n):
            yj = (X[order[k], j] - S[me + j]) / sig
            for l in range(n):
                yl = (X[order[k], l] - S[me + l]) / sig
                S[cov + j * n + l] += cmu * w * yj * yl
    for j in range(n):
        S[cov + j * n + j] += c1
    # sigma adapt via path length of zbar
    zn = 0.0
    for j in range(n):
        zn += zbar[j] ** 2
    zn = np.sqrt(zn)
    ds = np.tanh(zn / np.sqrt(n) - 1.0) * cs
    S[0] = min(max(sig * np.exp(min(max(S[C], -1.5), 1.5) + ds), 1e-12), 1e3)
    S[C + 5] = min(max(S[C + 5], -1.5), 1.5)
    S[C + 4] = min(max(S[C + 4], -2.0), 2.0)
    S[C + 3] = min(max(S[C + 3], -2.0), 2.0)