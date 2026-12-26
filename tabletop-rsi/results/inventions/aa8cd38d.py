NF = 8          # features of the search state
NC = 7          # controls the genome decides
D = NF * NC
G = 0.15
A = 8           # start of vectors in S
C = 4000        # start of controls in S

@njit
def controls(S, n, L, u, f):
    for c in range(NC):
        v = 0.0
        for a in range(NF):
            v += G * u[c * NF + a] * f[a]
        S[C + c] = v

@njit
def cholesky(Cm, Lm, n):
    # Cm: n x n flattened PSD, Lm output lower triangular (with jitter fallback)
    for i in range(n):
        for j in range(i + 1):
            s = Cm[i * n + j]
            for k in range(j):
                s -= Lm[i * n + k] * Lm[j * n + k]
            if i == j:
                if s <= 1e-14:
                    s = 1e-14
                Lm[i * n + j] = np.sqrt(s)
            else:
                Lm[i * n + j] = s / Lm[j * n + j]
        for j in range(i + 1, n):
            Lm[i * n + j] = 0.0

@njit
def solve_tril(Lm, b, n):
    x = np.zeros(n)
    for i in range(n):
        s = b[i]
        for k in range(i):
            s -= Lm[i * n + k] * x[k]
        x[i] = s / Lm[i * n + i]
    return x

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
    cov = A + 13 * n
    for i in range(n):
        for j in range(n):
            S[cov + i * n + j] = 1.0 if i == j else 0.0
    for j in range(n):
        S[A + j] = x0[j]
        S[A + 2 * n + j] = x0[j]
        for e in range(L):
            S[A + (3 + e) * n + j] = x0[j]

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    drift = S[C + 3]
    mix = S[C + 4]
    tail = S[C + 5]
    cov = A + 13 * n
    Lm = np.zeros((n, n))
    # copy cov into flat temp and cholesky
    Cm = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            Cm[i, j] = S[cov + i * n + j]
    cholesky(Cm, Lm, n)
    mean = np.zeros(n)
    best = np.zeros(n)
    for j in range(n):
        mean[j] = S[A + j]
        best[j] = S[A + 2 * n + j]
    for i in range(L):
        t = np.exp(tail * np.random.normal())
        z = np.random.normal(0.0, 1.0, n)
        if i < L // 2:
            # covariance-adapted gaussian around the mean
            for j in range(n):
                v = mean[j]
                for k in range(j + 1):
                    v += sig * t * Lm[j, k] * z[k]
                X[i, j] = v + drift * sig * S[A + n + j]
        else:
            # hybrid: best point + elite difference recombination
            a = np.random.randint(0, L)
            b = np.random.randint(0, L)
            d = mix * np.random.normal()
            for j in range(n):
                X[i, j] = (best[j] + sig * t * z[j]
                           + drift * sig * S[A + n + j]
                           + d * sig * (S[A + (3 + a) * n + j] - S[A + (3 + b) * n + j]))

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
    cb = np.tanh(S[C + 6])
    tot = 0.0
    for k in range(L):
        tot += np.exp(-sel * k)
    w = np.zeros(L)
    for k in range(L):
        w[k] = np.exp(-sel * k) / tot
    mu_eff = 0.0
    for k in range(L):
        mu_eff += w[k] * w[k]
    mu_eff = 1.0 / mu_eff
    # elite deviations from the old mean, in sigma units
    y = np.zeros((L, n))
    for k in range(L):
        for j in range(n):
            y[k, j] = (X[order[k], j] - S[A + j]) / sig
    yw = np.zeros(n)
    for j in range(n):
        s = 0.0
        for k in range(L):
            s += w[k] * y[k, j]
        yw[j] = s
    cov = A + 13 * n
    # evolution path p at A+11n, sigma path ps at A+12n
    p = np.zeros(n)
    ps = np.zeros(n)
    for j in range(n):
        p[j] = S[A + 11 * n + j]
        ps[j] = S[A + 12 * n + j]
    cc = 0.4
    cs = 0.3
    c1 = 0.15
    cmu = 0.25
    for j in range(n):
        p[j] = (1.0 - cc) * p[j] + np.sqrt(cc * (2.0 - cc) * mu_eff) * yw[j]
        ps[j] = (1.0 - cs) * ps[j] + np.sqrt(cs * (2.0 - cs) * mu_eff) * yw[j]
    Cm = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            Cm[i, j] = S[cov + i * n + j]
    for i in range(n):
        for j in range(n):
            Cm[i, j] *= (1.0 - c1 - cmu)
            Cm[i, j] += c1 * p[i] * p[j]
            for k in range(L):
                Cm[i, j] += cmu * w[k] * y[k, i] * y[k, j]
    tr = 0.0
    for i in range(n):
        tr += Cm[i, i]
    tr = tr / n
    if tr <= 0.0:
        tr = 1.0
    for i in range(n):
        for j in range(n):
            S[cov + i * n + j] = Cm[i, j] / tr
    for j in range(n):
        S[A + 11 * n + j] = p[j]
        S[A + 12 * n + j] = ps[j]
    # mean update
    Lm = np.zeros((n, n))
    cholesky(Cm, Lm, n)
    zw = solve_tril(Lm, yw, n)
    normps = 0.0
    for j in range(n):
        normps += ps[j] * ps[j]
    # sigma adaptation: CSA plus success-rate control folded in via S[C]
    sigfac = np.exp(min(max(S[C], -1.5), 1.5))
    csaf = np.exp(min(max(0.25 * (normps / n - 1.0), -0.5), 0.5))
    for j in range(n):
        dz = 0.0
        for k in range(L):
            dz += w[k] * y[k, j]
        S[A + n + j] = 0.7 * S[A + n + j] + 0.7 * dz
        S[A + j] += cm * sig * dz + cb * (S[A + 2 * n + j] - S[A + j])
        for k in range(L):
            S[A + (3 + k) * n + j] = X[order[k], j]
    S[C + 5] = min(max(S[C + 5], -1.5), 1.5)
    S[C + 4] = min(max(S[C + 4], -2.0), 2.0)
    S[C + 3] = min(max(S[C + 3], -2.0), 2.0)
    S[0] = min(max(sig * sigfac * csaf, 1e-12), 1e3)