NF = 8
NC = 7
D = 56
G = 0.15
A = 8
C = 4000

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
    S[0] = 0.4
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
    half = L // 2
    stuck = np.tanh(S[2] / 8.0)
    coord_step = sig * (1.0 + 0.5 * np.tanh(S[2] / 5.0))
    for i in range(half):
        if (i == 0 and S[2] > 1.0) or (i == 1 and S[2] > 4.0):
            jc = np.random.randint(0, n)
            sgn = -1.0
            if np.random.randint(0, 2) == 0:
                sgn = 1.0
            for j in range(n):
                base = S[A + j]
                if j == jc:
                    X[i, j] = base + sgn * coord_step
                    X[i + half, j] = base - sgn * coord_step
                else:
                    X[i, j] = base
                    X[i + half, j] = base
        else:
            t = np.exp(tail * np.random.normal() * (1.0 - 0.5 * stuck))
            a = np.random.randint(0, L)
            b = np.random.randint(0, L)
            d = mix * np.random.normal()
            for j in range(n):
                base = (S[A + j] + sig * t * np.random.normal()
                        + drift * sig * S[A + n + j]
                        + d * (S[A + (3 + a) * n + j] - S[A + (3 + b) * n + j]))
                X[i, j] = base
                X[i + half, j] = 2.0 * S[A + j] - base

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
    cb = 0.25 + 0.5 * np.tanh(S[C + 6])
    tot = 0.0
    for k in range(L):
        tot += np.exp(-sel * k)
    for j in range(n):
        dz = 0.0
        for k in range(L):
            dz += np.exp(-sel * k) / tot * (X[order[k], j] - S[A + j]) / sig
        S[A + n + j] = 0.7 * S[A + n + j] + 0.7 * dz
        S[A + j] += cm * sig * dz + cb * (S[A + 2 * n + j] - S[A + j])
        for k in range(L):
            S[A + (3 + k) * n + j] = X[order[k], j]
    S[C + 5] = min(max(S[C + 5], -1.5), 1.5)
    S[C + 4] = min(max(S[C + 4], -2.0), 2.0)
    S[C + 3] = min(max(S[C + 3], -2.0), 2.0)
    S[0] = min(max(sig * np.exp(min(max(S[C], -1.5), 1.5) + 0.2 * (succ - 0.25)), 1e-12), 1e3)