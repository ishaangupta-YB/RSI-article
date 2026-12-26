"""Version 0 of the improver. This file is DATA as well as code: LLM agents may rewrite it.

An improver is three numba functions over a flat state vector S.
    init(S, n, L, x0, u)            set up state for an n-dimensional problem starting at x0
    ask(S, n, L, u, X)              fill X[L, n] with candidate points
    tell(S, n, L, u, X, F, order)   learn from values F (lower is better); order = argsort(F)
u is the genome: D real numbers. u = 0 is a deliberately naive fixed-step sampler.
Seven controls (step size, learning rate, ...) are each a linear read-out of eight
features of the search so far. At u = 0 every read-out is a constant.
The improver never sees the budget, the task identity or the objective's source.
"""
SOURCE = '''
NF = 8          # features of the search state
NC = 7          # controls the genome decides
D = NF * NC
G = 0.15        # one genome unit is a small change, so progress has to be sustained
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
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[1] = np.inf                      # best value seen
    S[3] = 0.2                         # smoothed success rate
    f = np.zeros(NF)
    f[0] = 1.0
    f[5] = np.log(n / 5.0)
    controls(S, n, L, u, f)
    S[0] = 0.3                         # step size
    for j in range(n):
        S[A + j] = x0[j]               # mean
        S[A + 2 * n + j] = x0[j]       # best point seen
        for e in range(L):
            S[A + (3 + e) * n + j] = x0[j]   # elites from the last round

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    drift = S[C + 3]
    mix = S[C + 4]
    tail = S[C + 5]
    for i in range(L):
        t = np.exp(tail * np.random.normal())             # heavy-tailed step lengths
        a = np.random.randint(0, L)
        b = np.random.randint(0, L)
        d = mix * np.random.normal()                      # move along a difference of elites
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
        S[2] += 1.0                    # rounds since last improvement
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
    S[0] = min(max(sig * np.exp(min(max(S[C], -1.5), 1.5)), 1e-12), 1e3)
'''
