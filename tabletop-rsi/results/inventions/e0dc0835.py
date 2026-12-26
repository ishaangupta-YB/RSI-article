NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 8          # mean, path, best at A .. A+3n-1
CC = A + 3 * 56 + 8   # covariance C[n*n] starts here (room for n<=56)
C0 = 4000

@njit
def controls(S, n, L, u, f):
    for c in range(NC):
        v = 0.0
        for a in range(NF):
            v += G * u[c * NF + a] * f[a]
        S[C0 + c] = v

@njit
def chol(C, n):
    L = np.zeros((n, n))
    for j in range(n):
        for i in range(j + 1):
            s = 0.0
            for k in range(i):
                s += L[i, k] * L[j, k]
            if i == j:
                L[i, i] = np.sqrt(max(C[i * n + i] - s, 1e-14))
            else:
                L[j, i] = (C[j * n + i] - s) / L[i, i]
    return L

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[3] = 0.2
    f = np.zeros(NF)
    f[0] = 1.0
    f[5] = np.log(n / 5.0)
    controls(S, n, L, u, f)
    sig0 = 0.8 * np.exp(S[C0 + 0])
    S[0] = sig0
    for j in range(n):
        S[A + j] = x0[j]
        S[A + 2 * n + j] = x0[j]
        S[CC + j * n + j] = 1.0

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    tail = np.exp(S[C0 + 6])      # heavy-tail mixture strength
    mix = np.tanh(S[C0 + 5])      # difference-of-elites mixing
    # elite memory: last round's sorted points stored at A+3n .. (block reused)
    EB = A + 3 * n
    Lc = chol(np.zeros(1), n) if False else None
    C = np.zeros(n * n)
    for j in range(n):
        for k in range(n):
            C[j * n + k] = S[CC + j * n + k]
    Lm = chol(C, n)
    for i in range(L):
        z = np.zeros(n)
        for j in range(n):
            z[j] = np.random.normal()
        if i % 2 == 1:
            for j in range(n):
                z[j] = -z[j]      # antithetic pair
        t = np.exp(tail * np.random.normal())
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        for j in range(n):
            y = 0.0
            for k in range(n):
                y += Lm[j, k] * z[k]
            X[i, j] = S[A + j] + sig * t * y + mix * sig * (S[EB + a * n + j] - S[EB + b * n + j])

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

    sel = np.exp(min(S[C0 + 1], 3.0))
    cm = 2.0 / (1.0 + np.exp(-S[C0 + 2]))
    cs = 0.3 * np.exp(S[C0 + 3]) / (n + 1.0) * 2.0
    ds = 1.0 + 0.3 * np.exp(S[C0 + 4])
    cb = np.tanh(S[C0 + 5])
    c1 = 2.0 / ((n + 1.3) ** 2) * np.exp(S[C0 + 6])

    mu = L // 2
    w = np.zeros(L)
    tot = 0.0
    for k in range(mu):
        w[k] = np.log(mu + 0.5) - np.log(k + 1.0)
        tot += w[k]
    mueff = 0.0
    for k in range(mu):
        w[k] /= tot
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    plen = 0.0
    for j in range(n):
        plen += S[A + n + j] ** 2
    med = F[order[L // 2]]
    f = np.zeros(NF)
    f[0] = 1.0
    f[1] = 2 * (succ - 0.2)
    f[2] = 5 * (S[3] - 0.2)
    f[3] = np.tanh(S[2] / 5.0)
    f[4] = np.sqrt(plen / n) - 0.5
    f[5] = np.log(n / 5.0)
    f[6] = np.tanh((med - F[order[0]]) / (abs(F[order[0]]) + 1e-12))
    f[7] = 1.0 if F[order[0]] < old else -1.0
    controls(S, n, L, u, f)

    # weighted mean step (positive part) over top mu
    dz = np.zeros(n)
    for k in range(mu):
        for j in range(n):
            dz[j] += w[k] * (X[order[k], j] - S[A + j]) / sig
    # full-population difference vector for rank-mu negative part skip
    ymu = np.zeros(n)
    for k in range(mu):
        for j in range(n):
            ymu[j] += w[k] * (X[order[k], j] - S[A + j]) / sig

    chi = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
    for j in range(n):
        S[A + n + j] = (1.0 - cs) * S[A + n + j] + np.sqrt(cs * (2.0 - cs) * mueff) * ymu[j]
    pn = 0.0
    for j in range(n):
        pn += S[A + n + j] ** 2
    pn = np.sqrt(pn)
    sig = sig * np.exp((cs / ds) * (pn / chi - 1.0))
    # success-rate override
    sr = 0.5 * (succ - 0.25)
    sig = sig * np.exp(min(max(sr, -0.3), 0.3))

    # mean update
    for j in range(n):
        S[A + j] += cm * sig * dz[j] + cb * (S[A + 2 * n + j] - S[A + j])

    # covariance update: rank-one + rank-mu
    csum = c1 + 0.3
    for j in range(n):
        for k in range(n):
            S[CC + j * n + k] *= (1.0 - csum)
    for j in range(n):
        for k in range(n):
            S[CC + j * n + k] += c1 * S[A + n + j] * S[A + n + k]
    for a in range(mu):
        for j in range(n):
            yj = (X[order[a], j] - (S[A + j] - cm * sig * dz[j] - cb * (S[A + 2 * n + j] - S[A + j]))) / sig
            for k in range(n):
                yk = (X[order[a], k] - (S[A + k] - cm * sig * dz[k] - cb * (S[A + 2 * n + k] - S[A + k]))) / sig
                S[CC + j * n + k] += 0.3 * w[a] * yj * yk
    # keep diagonal positive
    for j in range(n):
        S[CC + j * n + j] = max(S[CC + j * n + j], 1e-14)
    # elite memory
    EB = A + 3 * n
    for k in range(L):
        for j in range(n):
            S[EB + k * n + j] = X[order[k], j]
    S[0] = min(max(sig, 1e-12), 1e3)