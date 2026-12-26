D = 16
G = 0.15

@njit
def coff(n):
    return 4096 - n * n

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    c = coff(n)
    for i in range(n):
        S[c + i * n + i] = 1.0
    S[0] = 1.0 * np.exp(G * u[0])
    S[1] = np.inf
    base = 64
    cap = int((4096 - n * n - base - 4 * n) // (n + 1))
    if cap > 30:
        cap = 30
    S[7] = float(cap)
    for j in range(n):
        S[base + j] = x0[j]
        S[base + 2 * n + j] = x0[j]
        S[base + n + j] = 0.0
        S[base + 3 * n + j] = 0.0
    S[9] = 0.0
    S[8] = 0.0

@njit
def chol(S, n, T):
    c = coff(n)
    for i in range(n):
        for j in range(i + 1):
            T[i, j] = S[c + i * n + j]
    for k in range(n):
        for r in range(k):
            T[k, k] -= T[k, r] * T[k, r]
        if T[k, k] <= 1e-14:
            T[k, k] = 1e-14
        T[k, k] = np.sqrt(T[k, k])
        for i in range(k + 1, n):
            for r in range(k):
                T[i, k] -= T[i, r] * T[k, r]
            T[i, k] = T[i, k] / T[k, k]

@njit
def ask(S, n, L, u, X):
    base = 64
    sig = S[0]
    c = coff(n)
    T = np.zeros((n, n))
    chol(S, n, T)
    tail = 0.3 * np.exp(G * u[1])
    drift = 0.3 * np.exp(G * u[2])
    cb = 0.1 * np.exp(G * u[3])
    for i in range(L):
        t = np.exp(tail * np.random.normal())
        for j in range(n):
            z = np.random.normal()
            v = 0.0
            for k in range(j + 1):
                v += T[j, k] * 0.0
            # L z
            s = 0.0
            for k in range(j + 1):
                pass
            X[i, j] = 0.0
        # fill properly below
    # redo cleanly
    for i in range(L):
        zz = np.zeros(n)
        for j in range(n):
            zz[j] = np.random.normal()
        t = np.exp(tail * np.random.normal())
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += T[j, k] * zz[k]
            X[i, j] = (S[base + j] + sig * t * v
                       + drift * sig * S[base + n + j]
                       + cb * t * (S[base + 2 * n + j] - S[base + j]))
    # archive-difference proposals for half the candidates
    cap = int(S[7])
    cnt = int(S[9])
    if cnt >= 2:
        for i in range(L // 2):
            a = int(np.random.randint(0, cnt))
            b = int(np.random.randint(0, cnt))
            mix = 0.5 * np.exp(G * u[4]) * np.random.normal()
            ao = 64 + 4 * n + a * n
            bo = 64 + 4 * n + b * n
            for j in range(n):
                X[L - 1 - i, j] = X[L - 1 - i, j] + mix * (S[ao + j] - S[bo + j])

@njit
def push_arch(S, n, x, f):
    cap = int(S[7])
    cnt = int(S[9])
    if cap <= 0:
        return
    p = int(S[8])
    ao = 64 + 4 * n
    for j in range(n):
        S[ao + p * n + j] = x[j]
    S[ao + cap * n + p] = f
    p += 1
    if p >= cap:
        p = 0
    S[8] = float(p)
    if cnt < cap:
        cnt += 1
    S[9] = float(cnt)

@njit
def tell(S, n, L, u, X, F, order):
    base = 64
    sig = S[0]
    c = coff(n)
    sel = 1.0 * np.exp(G * u[5])
    w = np.zeros(L)
    tot = 0.0
    for k in range(L):
        w[k] = np.exp(-sel * k)
        tot += w[k]
    for k in range(L):
        w[k] = w[k] / tot
    mueff = 0.0
    for k in range(L):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff
    # weighted mean movement
    yw = np.zeros(n)
    for k in range(L):
        o = order[k]
        for j in range(n):
            yw[j] += w[k] * (X[o, j] - S[base + j]) / sig
    cm = 1.0 * np.exp(G * u[6])
    for j in range(n):
        S[base + j] += cm * sig * yw[j]
    # paths
    cc = 0.4 * np.exp(G * u[7])
    cs = 0.3 * np.exp(G * u[8])
    c1 = 0.1 * np.exp(G * u[9])
    cmu = 0.2 * np.exp(G * u[10])
    for j in range(n):
        pcv = (1.0 - cc) * S[base + n + j] + np.sqrt(cc * (2.0 - cc) * mueff) * yw[j]
        S[base + n + j] = pcv
    # rank-mu outer products
    for a in range(n):
        for b in range(n):
            v = (1.0 - c1 - cmu) * S[c + a * n + b]
            v += c1 * S[base + n + a] * S[base + n + b]
            for k in range(L):
                o = order[k]
                ya = (X[o, a] - (S[base + a] - cm * sig * yw[a])) / sig
                yb = (X[o, b] - (S[base + b] - cm * sig * yw[b])) / sig
                v += cmu * w[k] * ya * yb
            S[c + a * n + b] = v
    # CSA step size via Cholesky solve of C^{1/2} z = yw  -> forward substitution on L
    T = np.zeros((n, n))
    chol(S, n, T)
    zz = np.zeros(n)
    for i in range(n):
        s = yw[i]
        for k in range(i):
            s -= T[i, k] * zz[k]
        zz[i] = s / T[i, i]
    psn = 0.0
    for j in range(n):
        psn += zz[j] * zz[j]
    psn = np.sqrt(psn)
    expn = np.sqrt(n) * (1.0 - 1.0 / (4.0 * n + 1.0))
    csig = 0.2 * np.exp(G * u[11])
    damp = 1.0 + n / 2.0
    sig = sig * np.exp(csig * (psn / expn - 1.0) / damp)
    S[0] = min(max(sig, 1e-12), 1e3)
    # best tracking
    old = S[1]
    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        for j in range(n):
            S[base + 2 * n + j] = X[order[0], j]
    # archive push all
    for k in range(L):
        push_arch(S, n, X[order[k]], F[order[k]])