NF = 8
NC = 7
D = NF * NC
G = 0.15

B_C = 800
B_L = 2400
B_S = 3996

@njit
def getC(S, n, i, j):
    if i > j:
        t = i
        i = j
        j = t
    return S[B_C + i * n - i * (i + 1) // 2 + j]

@njit
def setC(S, n, i, j, v):
    if i > j:
        t = i
        i = j
        j = t
    S[B_C + i * n - i * (i + 1) // 2 + j] = v

@njit
def getL(S, n, i, j):
    return S[B_L + i * (i + 1) // 2 + j]

@njit
def setL(S, n, i, j, v):
    S[B_L + i * (i + 1) // 2 + j] = v

@njit
def cholesky(S, n):
    for i in range(n):
        for j in range(i + 1):
            s = getC(S, n, i, j)
            for k in range(j):
                s -= getL(S, n, i, k) * getL(S, n, j, k)
            if i == j:
                if s < 1e-30:
                    s = 1e-30
                setL(S, n, i, j, np.sqrt(s))
            else:
                setL(S, n, i, j, s / getL(S, n, j, j))

@njit
def controls(S, n, L, u, f):
    for c in range(NC):
        v = 0.0
        for a in range(NF):
            v += G * u[c * NF + a] * f[a]
        S[B_S + 10 + c] = v

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[B_S] = 1.0
    S[B_S + 1] = np.inf
    S[B_S + 2] = 0.2
    S[B_S + 3] = 0.0
    S[B_S + 4] = 0.0
    S[B_S + 5] = np.inf
    for j in range(n):
        S[j] = x0[j]
        S[2 * n + j] = x0[j]
        S[n + j] = 0.0
    for k in range(L):
        for j in range(n):
            S[3 * n + k * n + j] = x0[j]
    for i in range(n):
        setC(S, n, i, i, 1.0)
    f = np.zeros(NF)
    f[0] = 1.0
    f[4] = np.log(n / 5.0)
    controls(S, n, L, u, f)

@njit
def ask(S, n, L, u, X):
    sigma = S[B_S]
    mix = 0.5 * np.exp(S[B_S + 10 + 3])
    eps = 0.3 * np.exp(S[B_S + 10 + 4])
    cholesky(S, n)
    half = L // 2
    for i in range(half):
        for j in range(n):
            S[11 * n + j] = np.random.normal()
        for j in range(n):
            yv = 0.0
            for k in range(j + 1):
                yv += getL(S, n, j, k) * S[11 * n + k]
            S[11 * n + n + j] = yv
        for j in range(n):
            X[i, j] = S[j] + sigma * S[11 * n + n + j]
    for i in range(half, L):
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        if i % 2 == 0:
            for j in range(n):
                S[11 * n + j] = S[j]
        else:
            for j in range(n):
                S[11 * n + j] = S[2 * n + j]
        for j in range(n):
            d = (S[3 * n + a * n + j] - S[3 * n + b * n + j]) / (sigma + 1e-12)
            X[i, j] = S[11 * n + j] + sigma * (mix * d + eps * np.random.normal())

@njit
def tell(S, n, L, u, X, F, order):
    sigma = S[B_S]
    succ = 0.0
    for i in range(L):
        if F[i] < S[B_S + 1]:
            succ += 1.0 / L
    old_best = S[B_S + 1]
    if F[order[0]] < S[B_S + 1]:
        S[B_S + 1] = F[order[0]]
        for j in range(n):
            S[2 * n + j] = X[order[0], j]
        S[B_S + 3] = 0.0
    else:
        S[B_S + 3] += 1.0
    S[B_S + 2] = 0.8 * S[B_S + 2] + 0.2 * succ
    f = np.zeros(NF)
    f[0] = 1.0
    f[1] = 2.0 * (succ - 0.2)
    f[2] = 5.0 * (S[B_S + 2] - 0.2)
    f[3] = np.tanh(S[B_S + 3] / 5.0)
    f[4] = np.log(n / 5.0)
    f[5] = np.tanh((old_best - F[order[0]]) / (abs(F[order[0]]) + 1e-12))
    f[6] = np.tanh((F[order[L // 2]] - F[order[0]]) / (abs(F[order[0]]) + 1e-12))
    f[7] = 1.0 if F[order[0]] < old_best else -1.0
    controls(S, n, L, u, f)
    sel = 0.5 * np.exp(min(S[B_S + 10 + 5], 3.0))
    tot = 0.0
    for k in range(L):
        tot += np.exp(-sel * k)
    for j in range(n):
        S[11 * n + j] = S[j]
    for j in range(n):
        newm = 0.0
        for k in range(L):
            newm += np.exp(-sel * k) / tot * X[order[k], j]
        S[j] = newm
    cc = 0.4 * np.exp(S[B_S + 10 + 6])
    if cc < 0.001:
        cc = 0.001
    if cc > 1.9:
        cc = 1.9
    for j in range(n):
        delta = (S[j] - S[11 * n + j]) / sigma
        S[n + j] = (1.0 - cc) * S[n + j] + np.sqrt(cc * (2.0 - cc)) * delta
    c1 = 0.01 * np.exp(S[B_S + 10 + 1])
    cmu = 0.1 * np.exp(S[B_S + 10 + 2])
    if c1 > 0.5:
        c1 = 0.5
    if cmu > 0.9:
        cmu = 0.9
    ssum = c1 + cmu
    if ssum > 0.9:
        c1 = 0.9 * c1 / ssum
        cmu = 0.9 * cmu / ssum
    scale = 1.0 - c1 - cmu
    for i in range(n):
        for j in range(i, n):
            setC(S, n, i, j, scale * getC(S, n, i, j))
    for i in range(n):
        for j in range(i, n):
            setC(S, n, i, j, getC(S, n, i, j) + c1 * S[n + i] * S[n + j])
    for k in range(L):
        wk = np.exp(-sel * k) / tot
        for i in range(n):
            di = (X[order[k], i] - S[11 * n + i]) / sigma
            for j in range(i, n):
                dj = (X[order[k], j] - S[11 * n + j]) / sigma
                setC(S, n, i, j, getC(S, n, i, j) + cmu * wk * di * dj)
    for k in range(L):
        for j in range(n):
            S[3 * n + k * n + j] = X[order[k], j]
    eta = 0.3 * np.exp(S[B_S + 10 + 0])
    S[B_S] = sigma * np.exp(eta * (S[B_S + 2] - 0.2))
    if S[B_S] < 1e-12:
        S[B_S] = 1e-12
    if S[B_S] > 1e3:
        S[B_S] = 1e3