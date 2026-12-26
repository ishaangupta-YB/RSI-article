D = 20
G = 0.15
B = 4000

@njit
def base_const(c):
    pass

@njit
def chol(M, n):
    for i in range(n):
        for j in range(i + 1):
            s = M[i * n + j]
            for k in range(j):
                s -= M[i * n + k] * M[j * n + k]
            if j == i:
                if s < 1e-14:
                    s = 1e-14
                M[i * n + i] = np.sqrt(s)
            else:
                M[i * n + j] = s / M[j * n + j]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    sig0 = 0.7 * np.exp(G * u[0])
    S[0] = sig0
    M0 = 4 * n + 40
    for i in range(n):
        for j in range(n):
            S[M0 + i * n + j] = 1.0 if i == j else 0.0
    for j in range(n):
        S[1 + j] = x0[j]
        S[1 + n + j] = 0.0      # pc
        S[1 + 2 * n + j] = 0.0  # ps
        S[1 + 3 * n + j] = x0[j]  # best point
    S[1 + 4 * n] = np.inf       # best value
    S[1 + 4 * n + 1] = 0.0     # stall counter

@njit
def ask(S, n, L, u, X):
    sig = S[0]
    M0 = 4 * n + 40
    Z0 = M0 + n * n
    chol(S[M0:M0 + n * n], n) if False else None
    # do cholesky in place on the matrix
    for i in range(n):
        for j in range(i + 1):
            s = S[M0 + i * n + j]
            for k in range(j):
                s -= S[M0 + i * n + k] * S[M0 + j * n + k]
            if j == i:
                if s < 1e-14:
                    s = 1e-14
                S[M0 + i * n + i] = np.sqrt(s)
            else:
                S[M0 + i * n + j] = s / S[M0 + j * n + j]
    for i in range(L):
        for j in range(n):
            z = np.random.normal()
            S[Z0 + i * n + j] = z
            acc = 0.0
            for k in range(j + 1):
                acc += S[M0 + j * n + k] * z if k <= j else 0.0
            # careful: L[j,k] nonzero only k<=j ; z vector reused per i
            X[i, j] = S[1 + j] + sig * acc

@njit
def tell(S, n, L, u, X, f):
    best = 0
    for i in range(1, L):
        if f[i] < f[best]:
            best = i
    if f[best] < S[1 + 4 * n]:
        S[1 + 4 * n] = f[best]
        for j in range(n):
            S[1 + 3 * n + j] = X[best, j]
        S[1 + 4 * n + 1] = 0.0
    else:
        S[1 + 4 * n + 1] += 1.0
    for j in range(n):
        S[1 + j] = X[best, j]
    if S[1 + 4 * n + 1] > 10:
        S[0] *= 0.5
        S[1 + 4 * n + 1] = 0.0
    else:
        S[0] *= 1.0 + G