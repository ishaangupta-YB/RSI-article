NF = 8
NC = 7
D = NF * NC
G = 0.15

VB = 64      # vector block: mean, path, best, elites
AB = 800     # archive of evaluated points
CAP = 32
FB = 2700    # archive values
WB = 2800    # model weights
C = 4000     # controls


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
    S[0] = 0.4
    f = np.zeros(NF)
    f[0] = 1.0
    f[5] = np.log(n / 5.0)
    controls(S, n, L, u, f)
    for j in range(n):
        S[VB + j] = x0[j]
        S[VB + 2 * n + j] = x0[j]
        S[VB + 3 * n + j] = x0[j]
        for e in range(L):
            S[VB + (4 + e) * n + j] = x0[j]


@njit
def archfit(S, n):
    cnt = int(S[4])
    if cnt < 4:
        return
    mx = 0.0
    my = 0.0
    for i in range(cnt):
        mx += S[FB + i]
    mx = mx / cnt
    sy = 0.0
    for j in range(n):
        s = 0.0
        for i in range(cnt):
            s += S[AB + i * n + j]
        S[WB + j] = s / cnt
    vy = 0.0
    for i in range(cnt):
        vy += (S[FB + i] - mx) ** 2
    vy = vy / cnt + 1e-12
    for j in range(n):
        cv = 0.0
        for i in range(cnt):
            cv += (S[FB + i] - mx) * (S[AB + i * n + j] - S[WB + j])
        S[WB + n + j] = cv / vy
    for j in range(n):
        S[WB + j] = S[WB + j] + 0.0


@njit
def ask(S, n, L, u, X):
    sig = S[0]
    ctl3 = S[C + 3]
    ctl4 = S[C + 4]
    ctl5 = S[C + 5]
    tail = 0.25 * np.exp(min(max(ctl5, -2.0), 2.0))
    mix = 0.5 * np.exp(min(max(ctl4, -2.0), 2.0))
    drift = 0.3 * np.exp(min(max(ctl3, -2.0), 2.0))
    wnorm = 0.0
    cnt = int(S[4])
    if cnt >= 4:
        for j in range(n):
            wnorm += S[WB + n + j] ** 2
        wnorm = np.sqrt(wnorm) + 1e-12
    for i in range(L):
        t = np.exp(tail * np.random.normal())
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        d = mix * np.random.normal()
        use = i % 4
        for j in range(n):
            base = S[VB + j] + sig * t * np.random.normal() + drift * sig * S[VB + n + j] \
                   + d * (S[VB + (4 + a) * n + j] - S[VB + (4 + b) * n + j])
            if use == 1 and cnt >= 4:
                base = base - sig * 0.6 * (S[WB + n + j] / wnorm) * np.random.normal()
            if use == 2 and cnt >= 4:
                base = S[VB + 2 * n + j] - sig * 0.4 * (S[WB + n + j] / wnorm) + sig * 0.2 * np.random.normal()
            if use == 3:
                base = base + sig * 0.3 * np.random.normal()
            X[i, j] = base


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
        for j in range(n):
            S[VB + 2 * n + j] = X[order[0], j]
    else:
        S[2] += 1.0
    S[3] = 0.8 * S[3] + 0.2 * succ
    plen = 0.0
    for j in range(n):
        plen += S[VB + n + j] ** 2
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
    sel = np.exp(min(max(S[C + 1], -2.0), 2.0))
    cm = 2.0 / (1.0 + np.exp(-np.exp(min(max(S[C + 2], -2.0), 2.0))))
    cb = np.tanh(np.exp(min(max(S[C + 6], -2.0), 2.0)))
    tot = 0.0
    for k in range(L):
        tot += np.exp(-sel * k)
    for j in range(n):
        dz = 0.0
        for k in range(L):
            dz += np.exp(-sel * k) / tot * (X[order[k], j] - S[VB + j]) / sig
        S[VB + n + j] = 0.7 * S[VB + n + j] + 0.7 * dz
        S[VB + j] += cm * sig * dz + cb * (S[VB + 2 * n + j] - S[VB + j])
        for k in range(L):
            S[VB + (4 + k) * n + j] = X[order[k], j]
    ptr = int(S[5])
    for i in range(L):
        k = order[i]
        p = (ptr + i) % CAP
        for j in range(n):
            S[AB + p * n + j] = X[k, j]
        S[FB + p] = F[k]
    S[5] = float((ptr + L) % CAP)
    S[4] = float(min(CAP, int(S[4]) + L))
    archfit(S, n)
    stepf = np.exp(min(max(S[C], -2.0), 2.0))
    S[0] = min(max(sig * np.exp((succ - 0.25) * 0.6 * stepf), 1e-8), 1e3)
    S[C + 5] = min(max(S[C + 5], -2.0), 2.0)
    S[C + 4] = min(max(S[C + 4], -2.0), 2.0)
    S[C + 3] = min(max(S[C + 3], -2.0), 2.0)