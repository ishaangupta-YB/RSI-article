D = 16
G = 0.15
A = 8
P = 800
M = 960

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.2

    S[P + 0] = 0.75 * np.exp(G * u[0])
    S[P + 1] = 0.20 * np.exp(G * u[1])
    S[P + 2] = 0.25 * np.exp(G * u[2])
    S[P + 3] = 1.00 * np.exp(G * u[3])
    S[P + 4] = 0.20 * np.exp(G * u[4])
    S[P + 5] = 0.30 * np.exp(G * u[5])
    S[P + 6] = 1.00 * np.exp(G * u[6])
    S[P + 7] = 0.30 * np.exp(G * u[7])
    S[P + 8] = 0.10 * np.exp(G * u[8])
    S[P + 9] = 1000.0 * np.exp(G * u[9])
    S[P + 10] = 1e-12 * np.exp(G * u[10])
    S[P + 11] = 0.03 * np.exp(G * u[11])
    S[P + 12] = 1.0 * np.exp(G * u[12])
    S[P + 13] = 1e-10 * np.exp(G * u[13])
    S[P + 14] = 0.50 * np.exp(G * u[14])
    S[P + 15] = 0.50 * np.exp(G * u[15])

    S[0] = S[P + 0]

    for j in range(n):
        S[A + j] = x0[j]
        S[A + n + j] = 0.0
        S[A + 2 * n + j] = x0[j]

    for i in range(n):
        for j in range(n):
            S[M + i * n + j] = 0.0
        S[M + i * n + i] = 1.0

@njit
def ask(S, n, L, u, X):
    sigma = S[0]
    half = L // 2

    B = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1):
            s = S[M + i * n + j]
            for k in range(j):
                s -= B[i, k] * B[j, k]
            if i == j:
                if s < 1e-12:
                    s = 1e-12
                B[i, j] = np.sqrt(s)
            else:
                B[i, j] = s / B[j, j]

    z = np.zeros(n)
    y = np.zeros(n)

    for i in range(half):
        for j in range(n):
            z[j] = np.random.normal()
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += B[j, k] * z[k]
            y[j] = v
        for j in range(n):
            xp = S[A + j] + sigma * y[j]
            X[i, j] = xp
            X[i + half, j] = 2.0 * S[A + j] - xp

@njit
def tell(S, n, L, u, X, F, order):
    sig = S[0]
    if sig < 1e-12:
        sig = 1e-12

    old = S[1]
    succ = 0.0
    for i in range(L):
        if F[i] < old:
            succ += 1.0 / L

    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
        for j in range(n):
            S[A + 2 * n + j] = X[order[0], j]
    else:
        S[2] += 1.0

    S[3] = 0.8 * S[3] + 0.2 * succ

    decay = S[P + 6]
    if decay < 0.05:
        decay = 0.05
    if decay > 5.0:
        decay = 5.0

    w = np.zeros(L)
    tot = 0.0
    for k in range(L):
        w[k] = np.exp(-decay * k)
        tot += w[k]
    for k in range(L):
        w[k] /= tot

    Y = np.zeros((L, n))
    for k in range(L):
        idx = order[k]
        for j in range(n):
            Y[k, j] = (X[idx, j] - S[A + j]) / sig

    dz = np.zeros(n)
    for j in range(n):
        v = 0.0
        for k in range(L):
            v += w[k] * Y[k, j]
        dz[j] = v

    cm = S[P + 3]
    if cm < 0.0:
        cm = 0.0
    if cm > 3.0:
        cm = 3.0
    bp = S[P + 4]
    if bp < 0.0:
        bp = 0.0
    if bp > 1.0:
        bp = 1.0

    mean_new = np.zeros(n)
    for j in range(n):
        v = S[A + j] + cm * sig * dz[j]
        v += bp * (S[A + 2 * n + j] - v)
        mean_new[j] = v

    cp = S[P + 7]
    if cp < 0.0:
        cp = 0.0
    if cp > 1.0:
        cp = 1.0

    pc = np.zeros(n)
    for j in range(n):
        pc[j] = (1.0 - cp) * S[A + n + j] + cp * dz[j]
        S[A + n + j] = pc[j]

    cov = S[P + 5]
    if cov < 0.01:
        cov = 0.01
    if cov > 0.80:
        cov = 0.80

    ro = S[P + 8]
    if ro < 0.0:
        ro = 0.0
    if ro > 0.50:
        ro = 0.50

    for a in range(n):
        for b in range(n):
            v = (1.0 - cov) * S[M + a * n + b]
            for k in range(L):
                v += cov * w[k] * Y[k, a] * Y[k, b]
            v += cov * ro * pc[a] * pc[b]
            S[M + a * n + b] = v

    jitter = S[P + 13]
    if jitter < 0.0:
        jitter = 0.0
    for j in range(n):
        S[M + j * n + j] += jitter

    for j in range(n):
        S[A + j] = mean_new[j]

    target = S[P + 2]
    if target < 0.01:
        target = 0.01
    if target > 0.80:
        target = 0.80
    cs = S[P + 1]
    if cs < 0.0:
        cs = 0.0
    if cs > 1.0:
        cs = 1.0
    shrink = S[P + 11]
    if shrink < 0.0:
        shrink = 0.0
    if shrink > 0.50:
        shrink = 0.50

    exponent = cs * (succ - target) - shrink * np.tanh(S[2] / 5.0)
    new_sig = sig * np.exp(exponent)
    smin = S[P + 10]
    smax = S[P + 9]
    if new_sig < smin:
        new_sig = smin
    if new_sig > smax:
        new_sig = smax
    S[0] = new_sig