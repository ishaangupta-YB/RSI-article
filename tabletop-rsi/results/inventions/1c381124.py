D = 16
G = 0.15
LAM = 8

# S layout (offsets depend on n):
#   S[0]          sigma
#   MEAN   = 1
#   PC     = 1+n        evolution path (covariance)
#   PS     = 1+2n       evolution path (step size)
#   C      = 1+3n       covariance, n x n column-major flat
#   Z      = C+n*n      sampled normals, L x n
#   BESTX  = Z+8*n      best point seen
#   scalars at 3900+: fbest, stall, rounds

@njit
def cholesky(C, n, A):
    for j in range(n):
        for i in range(j, n):
            s = C[i * n + j]
            for k in range(j):
                s -= A[i * n + k] * A[j * n + k]
            if i == j:
                A[j * n + j] = np.sqrt(max(s, 1e-14))
            else:
                A[j * n + j] = A[j * n + j]  # placeholder no-op
                A[i * n + j] = s / A[j * n + j]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    MEAN = 1
    PC = 1 + n
    PS = 1 + 2 * n
    C = 1 + 3 * n
    BESTX = C + n * n + 8 * n
    sig0 = 1.0 * np.exp(G * u[0])
    S[0] = sig0
    for j in range(n):
        S[MEAN + j] = x0[j]
        S[BESTX + j] = x0[j]
        S[C + j * n + j] = 1.0
    S[3901] = np.inf   # fbest
    S[3902] = 0.0      # stall
    S[3903] = 0.0      # rounds

@njit
def ask(S, n, L, u, X):
    MEAN = 1
    PC = 1 + n
    PS = 1 + 2 * n
    C = 1 + 3 * n
    Z = C + n * n
    sig = S[0]
    A = np.zeros((n, n))
    cholesky(S, n, A)
    for i in range(L):
        for j in range(n):
            z = np.random.normal()
            S[Z + i * n + j] = z
            y = 0.0
            for k in range(n):
                y += A[j * n + k] * z  # A lower, row j
            X[i, j] = S[MEAN + j] + sig * y

@njit
def tell(S, n, L, u, X, F, order):
    MEAN = 1
    PC = 1 + n
    PS = 1 + 2 * n
    C = 1 + 3 * n
    Z = C + n * n
    BESTX = Z + L * n
    sig = S[0]
    mu = L // 2
    # weights
    wr = np.zeros(L)
    for i in range(L):
        wr[i] = np.log((L + 1) / 2.0) - np.log(i + 1)
    wsp = 0.0
    for i in range(mu):
        wsp += wr[i]
    wsum2 = 0.0
    for i in range(mu):
        wsum2 += wr[i] * wr[i]
    mu_eff = wsp * wsp / wsum2
    wn = 0.0
    for i in range(mu, L):
        wn += (L - i)
    ca = 0.5 * np.exp(G * u[1])
    wsum_neg = -ca * wsp
    w = np.zeros(L)
    for i in range(L):
        if i < mu:
            w[i] = wr[i] / wsp
        else:
            w[i] = wsum_neg * (L - i) / max(wn, 1e-9)
    # fbest / stall
    fb = S[3901]
    if F[order[0]] < fb:
        S[3901] = F[order[0]]
        S[3902] = 0.0
        for j in range(n):
            S[BESTX + j] = X[order[0], j]
    else:
        S[3902] += 1.0
    S[3903] += 1.0
    # y_i = (x_i - mean)/sig
    y = np.zeros((L, n))
    for i in range(L):
        for j in range(n):
            y[i, j] = (X[i, j] - S[MEAN + j]) / sig
    # weighted mean step
    ybar = np.zeros(n)
    for i in range(L):
        fw = w[i] if i < mu else 0.0
        for j in range(n):
            ybar[j] += w[i] * y[i, j]
    # step-size path with z (positive weights)
    zbar = np.zeros(n)
    wz = 0.0
    for i in range(mu):
        wz += wr[i]
    for i in range(mu):
        for j in range(n):
            zbar[j] += (wr[i] / wz) * S[Z + order[i] * n + j]
    cs = (mu_eff + 2.0) / (n + mu_eff + 3.0) * np.exp(G * u[2])
    ds = 1.0 + 2.0 * max(0.0, np.sqrt((mu_eff - 1.0) / (n + 1.0)) - 1.0) + cs
    psn = 0.0
    for j in range(n):
        v = (1.0 - cs) * S[PS + j] + np.sqrt(cs * (2.0 - cs) * mu_eff) * zbar[j]
        S[PS + j] = v
        psn += v * v
    psn = np.sqrt(psn)
    sig *= np.exp((cs / ds) * (psn / np.sqrt(n) - 1.0))
    # covariance paths
    cc = 4.0 / (n + 4.0) * np.exp(G * u[3])
    c1 = 2.0 / ((n + 1.3) ** 2 + mu_eff) * np.exp(G * u[4])
    cmu = min(1.0 - c1, 2.0 * (mu_eff - 2.0 + 1.0 / mu_eff) / ((n + 2.0) ** 2 + mu_eff)) * np.exp(G * u[5])
    for j in range(n):
        v = (1.0 - cc) * S[PC + j] + np.sqrt(cc * (2.0 - cc) * mu_eff) * ybar[j]
        S[PC + j] = v
    # update C
    for i in range(n):
        for j in range(n):
            d = (1.0 - c1 - cmu * wsp * 0.0)  # handled below
    # do it with explicit loops
    tr = 0.0
    for i in range(n):
        tr += S[C + i * n + i]
    for i in range(n):
        for j in range(n):
            v = S[C + i * n + j]
            v *= (1.0 - c1 - cmu * (wsp / wsp))  # placeholder
    # proper: C <- (1-c1-cmu*sum|w+|) C + c1 pc pc^T + cmu * sum_i w_i y_i y_i^T  (active negative)
    ssum = 0.0
    for i in range(mu):
        ssum += w[i]
    newC = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            v = (1.0 - c1 - cmu * ssum) * S[C + i * n + j]
            v += c1 * S[PC + i] * S[PC + j]
            acc = 0.0
            for k in range(L):
                acc += cmu * w[k] * y[k, i] * y[k, j]
            v += acc
            newC[i, j] = v
    for i in range(n):
        for j in range(n):
            S[C + i * n + j] = 0.5 * (newC[i, j] + newC[j, i])
            if i == j:
                S[C + i * n + j] = max(S[C + i * n + j], 1e-14)
    # mean update
    cb = 0.05 * np.exp(G * u[6])
    for j in range(n):
        S[MEAN + j] += sig * ybar[j] + cb * (S[BESTX + j] - S[MEAN + j])
    # rescale sigma sanity
    S[0] = min(max(sig, 1e-12), 1e3)
    # stagnation rescue: restart around best with larger sigma
    st = S[3902]
    if st > 15.0 * np.exp(G * u[7]):
        for j in range(n):
            S[MEAN + j] = S[BESTX + j]
            S[PC + j] = 0.0
            S[PS + j] = 0.0
        for i in range(n):
            for j in range(n):
                S[C + i * n + j] = 1.0 if i == j else 0.0
        S[0] = min(max(S[0] * 4.0, 1e-12), 1e3)
        S[3902] = 0.0