NF = 8
NC = 7
D = NF * NC
G = 0.15
A = 8
C = 4000
M = 24          # archive slots
P = 700         # archive points start in S
TA = 4          # elites archived per round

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
    S[4] = 0.0                       # archive count
    for j in range(n):
        S[A + j] = x0[j]
        S[A + 2 * n + j] = x0[j]
        for e in range(L):
            S[A + (3 + e) * n + j] = x0[j]

@njit
def solve(n, ata, rhs):
    m = n + 1
    for k in range(m):
        p = k
        for r in range(k + 1, m):
            if abs(ata[r, k]) > abs(ata[p, k]):
                p = r
        if p != k:
            for c in range(m):
                tmp = ata[k, c]; ata[k, c] = ata[p, c]; ata[p, c] = tmp
            tmp = rhs[k]; rhs[k] = rhs[p]; rhs[p] = tmp
        for r in range(k + 1, m):
            q = ata[r, k] / (ata[k, k] + 1e-300)
            for c in range(k, m):
                ata[r, c] -= q * ata[k, c]
            rhs[r] -= q * rhs[k]
    v = np.zeros(m)
    for k in range(m - 1, -1, -1):
        s = rhs[k]
        for c in range(k + 1, m):
            s -= ata[k, c] * v[c]
        v[k] = s / (ata[k, k] + 1e-300)
    return v

@njit
def model_dir(S, n, L):
    V = int(S[4])
    if V < n + 3:
        return None
    Vc = min(V, M)
    # means / stds per coordinate over archive
    mu = np.zeros(n)
    for j in range(n):
        s = 0.0
        for k in range(Vc):
            s += S[P + k * n + j]
        mu[j] = s / Vc
    sd = np.zeros(n)
    for j in range(n):
        s = 0.0
        for k in range(Vc):
            d = S[P + k * n + j] - mu[j]
            s += d * d
        sd[j] = np.sqrt(s / Vc) + 1e-12
    # ranks of archived values (0 best)
    rk = np.zeros(Vc)
    for k in range(Vc):
        c = 0
        for q in range(Vc):
            if S[P + M * n + k] > S[P + M * n + q]:
                c += 1
        rk[k] = c
    m = n + 1
    ata = np.zeros((m, m))
    rhs = np.zeros(m)
    lam = 1e-3 * Vc
    tot = 0.0
    for k in range(Vc):
        w = np.exp(-2.0 * rk[k] / max(Vc - 1, 1))
        y = 1.0 - 2.0 * rk[k] / max(Vc - 1, 1)
        tot += w
        z = np.zeros(m)
        for j in range(n):
            z[j] = (S[P + k * n + j] - mu[j]) / sd[j]
        z[n] = 1.0
        for a in range(m):
            for b in range(m):
                ata[a, b] += w * z[a] * z[b]
            rhs[a] += w * z[a] * y
    for a in range(n):
        ata[a, a] += lam * tot / Vc
    v = solve(n, ata, rhs)
    d = np.zeros(n)
    for j in range(n):
        d[j] = v[j] / sd[j]
    nn = 0.0
    for j in range(n):
        nn += d[j] * d[j]
    if nn < 1e-18:
        return None
    nn = np.sqrt(nn)
    for j in range(n):
        d[j] = d[j] / nn
    return d, mu, sd

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    drift = S[C + 3]
    mix = S[C + 4]
    tail = S[C + 5]
    half = L // 2
    stuck = np.tanh(S[2] / 8.0)
    for i in range(3):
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
    md = model_dir(S, n, L)
    mstep = 0.5 * np.exp(G * u[0])
    if md is None:
        for i in range(6, L):
            t = np.exp(tail * np.random.normal() * (1.0 - 0.5 * stuck))
            a = np.random.randint(0, L)
            b = np.random.randint(0, L)
            d = mix * np.random.normal()
            for j in range(n):
                base = (S[A + j] + sig * t * np.random.normal()
                        + drift * sig * S[A + n + j]
                        + d * (S[A + (3 + a) * n + j] - S[A + (3 + b) * n + j]))
                X[i, j] = base
    else:
        d, mu, sd = md
        # best archived point
        Vc = min(int(S[4]), M)
        bk = 0
        for k in range(Vc):
            if S[P + M * n + k] < S[P + M * n + bk]:
                bk = k
        ref = np.zeros(n)
        for j in range(n):
            ref[j] = S[P + bk * n + j]
        t1 = mstep * sig * 3.0
        t2 = mstep * sig
        for j in range(n):
            X[6, j] = ref[j] + t1 * d[j]
            X[7, j] = S[A + j] + t2 * d[j]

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
    # archive: shift out oldest, append top-4 elites
    V = int(S[4])
    keep = min(TA, L)
    for k in range(keep):
        V += 1
    drop = V - M
    if drop > 0:
        sh = drop
        Vc = min(V, M)
        for k in range(sh, Vc):
            for j in range(n):
                S[P + (k - sh) * n + j] = S[P + k * n + j]
            S[P + M * n + (k - sh)] = S[P + M * n + k]
        V = Vc - sh
    base = V - keep
    for k in range(keep):
        ok = order[k]
        for j in range(n):
            S[P + (base + k) * n + j] = X[ok, j]
        S[P + M * n + base + k] = F[ok]
    S[4] = float(V)