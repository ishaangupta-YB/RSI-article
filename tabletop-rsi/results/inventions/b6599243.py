NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 8

@njit
def controls(S, n, L, u, f):
    for c in range(NC):
        v = 0.0
        for a in range(NF):
            v += G * u[c * NF + a] * f[a]
        S[4000 + c] = v

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf
    S[3] = 0.2
    S[4] = 0.0                      # round counter
    f = np.zeros(NF)
    f[0] = 1.0
    f[5] = np.log(n / 5.0)
    controls(S, n, L, u, f)
    S[0] = 0.3
    for j in range(n):
        S[A + j] = x0[j]
        S[A + 2 * n + j] = x0[j]
        for e in range(L):
            S[A + (3 + e) * n + j] = x0[j]

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    drift = S[4003]
    mix = S[4004]
    tail = S[4005]
    rnd = S[4]
    early = 1.3 if rnd < 6.0 else 1.0
    for i in range(L):
        t = np.exp(tail * np.random.normal()) * early
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        d = mix * np.random.normal()
        mode = i % 8
        if mode == 6:
            # sign descent from best point (sharp ridges, sum of abs)
            for j in range(n):
                sgn = 1.0 if S[A + 2 * n + j] - S[A + j] >= 0.0 else -1.0
                X[i, j] = (S[A + 2 * n + j]
                           - sig * t * abs(np.random.normal()) * sgn)
        elif mode == 7:
            # wide pure heavy-tail exploration around the mean
            for j in range(n):
                X[i, j] = S[A + j] + sig * t * 2.0 * np.random.normal()
        else:
            for j in range(n):
                X[i, j] = (S[A + j] + sig * t * np.random.normal()
                           + drift * sig * S[A + n + j]
                           + d * (S[A + (3 + a) * n + j] - S[A + (3 + b) * n + j]))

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
    sel = np.exp(min(S[4001], 3.0))
    cm = 2.0 / (1.0 + np.exp(-S[4002]))
    cb = np.tanh(S[4006])
    tot = 0.0
    for k in range(L):
        tot += np.exp(-sel * k)
    # weighted mean step in y units
    for j in range(n):
        dz = 0.0
        for k in range(L):
            dz += np.exp(-sel * k) / tot * (X[order[k], j] - S[A + j]) / sig
        S[A + n + j] = 0.7 * S[A + n + j] + 0.7 * dz
        S[A + j] += cm * sig * dz + cb * (S[A + 2 * n + j] - S[A + j])
        for k in range(L):
            S[A + (3 + k) * n + j] = X[order[k], j]
    S[4005] = min(max(S[4005], -1.5), 1.5)
    S[4004] = min(max(S[4004], -2.0), 2.0)
    S[4003] = min(max(S[4003], -2.0), 2.0)
    S[0] = min(max(sig * np.exp(min(max(S[4000], -1.5), 1.5)), 1e-12), 1e3)
    S[4] = S[4] + 1.0