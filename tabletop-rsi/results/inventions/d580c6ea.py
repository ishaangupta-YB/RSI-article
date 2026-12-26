D = 16
G = 0.15

MEAN = 16
PC = 128
C_OFF = 256

@njit
def chol(S, n, off, out):
    for i in range(n):
        for j in range(i + 1):
            v = S[off + i * n + j]
            for k in range(j):
                v -= out[i, k] * out[j, k]
            if i == j:
                if v < 1e-12:
                    v = 1e-12
                out[i, j] = np.sqrt(v)
            else:
                out[i, j] = v / out[j, j]

@njit
def init(S, n, L, x0, u):
    S[:] = 0.0
    S[0] = 0.6 * np.exp(G * u[0])
    S[1] = np.inf
    S[2] = 0.0
    S[3] = 0.2
    S[4] = np.sqrt(n)
    for j in range(n):
        S[MEAN + j] = x0[j]
        S[PC + j] = 0.0
        for k in range(n):
            if j == k:
                S[C_OFF + j * n + k] = 1.0
            else:
                S[C_OFF + j * n + k] = 0.0

@njit
def ask(S, n, L, u, X):
    Lmat = np.zeros((n, n))
    chol(S, n, C_OFF, Lmat)
    sig = S[0]
    z = np.zeros(n)
    for i in range(L):
        for j in range(n):
            z[j] = np.random.normal()
        for j in range(n):
            v = 0.0
            for k in range(j + 1):
                v += Lmat[j, k] * z[k]
            X[i, j] = S[MEAN + j] + sig * v

@njit
def tell(S, n, L, u, X, F, order):
    mu = L // 2
    w = np.zeros(L)
    wn = np.zeros(L)
    sumw = 0.0
    for k in range(mu):
        w[k] = np.log(mu + 0.5) - np.log(k + 1.0)
        sumw += w[k]
    for k in range(mu):
        w[k] = w[k] / sumw
    mueff = 0.0
    for k in range(mu):
        mueff += w[k] * w[k]
    mueff = 1.0 / mueff

    sumn = 0.0
    for k in range(mu, L):
        wn[k] = np.log(k + 1.0) - np.log(mu + 0.5)
        sumn += wn[k]
    if sumn > 0.0:
        for k in range(mu, L):
            wn[k] = wn[k] / sumn

    c1s = 2.0 * np.exp(G * u[1])
    cmus = 2.0 * np.exp(G * u[2])
    cnegm = 0.5 * np.exp(G * u[3])
    ccs = 1.5 * np.exp(G * u[4])
    css = 1.5 * np.exp(G * u[5])
    dscale = 0.8 * np.exp(G * u[6])
    sad = 1.5 * np.exp(G * u[7])

    cc = ((4.0 + mueff / n) / (n + 4.0 + 2.0 * mueff / n)) * ccs
    cs = ((mueff + 2.0) / (n + mueff + 5.0)) * css
    c1 = (2.0 / ((n + 1.3) * (n + 1.3) + mueff)) * c1s
    cmu = (2.0 * (mueff - 2.0 + 1.0 / mueff) / ((n + 2.0) * (n + 2.0) + mueff)) * cmus
    if cmu > 1.0 - c1:
        cmu = 1.0 - c1
    if cc > 0.9:
        cc = 0.9
    if cs > 0.9:
        cs = 0.9
    damp = (1.0 + 2.0 * max(0.0, np.sqrt((mueff - 1.0) / (n + 1.0)) - 1.0) + cs) * dscale
    cneg = cmu * cnegm
    if cneg > cmu:
        cneg = cmu
    if c1 + cmu > 0.9:
        scale = 0.9 / (c1 + cmu)
        c1 = c1 * scale
        cmu = cmu * scale
        cneg = cmu * cnegm
    decay = 1.0 - c1 - cmu + cneg
    if decay < 0.1:
        decay = 0.1

    sig = S[0]
    oldmean = np.zeros(n)
    newmean = np.zeros(n)
    diff = np.zeros(n)
    for j in range(n):
        oldmean[j] = S[MEAN + j]
        newmean[j] = 0.0
    for j in range(n):
        v = 0.0
        for k in range(mu):
            v += w[k] * X[order[k], j]
        newmean[j] = v
        diff[j] = (newmean[j] - oldmean[j]) / sig

    Lmat = np.zeros((n, n))
    chol(S, n, C_OFF, Lmat)
    z = np.zeros(n)
    for i in range(n):
        v = diff[i]
        for k in range(i):
            v -= Lmat[i, k] * z[k]
        z[i] = v / Lmat[i, i]
    norm2 = 0.0
    for i in range(n):
        norm2 += z[i] * z[i]
    mlen = np.sqrt(norm2 * mueff)
    S[4] = (1.0 - cs) * S[4] + cs * mlen
    adapt = (cs / damp) * sad
    S[0] = sig * np.exp(adapt * (S[4] / np.sqrt(n) - 1.0))
    if S[0] < 1e-12:
        S[0] = 1e-12
    if S[0] > 1e3:
        S[0] = 1e3

    coef = np.sqrt(cc * (2.0 - cc) * mueff)
    for j in range(n):
        S[PC + j] = (1.0 - cc) * S[PC + j] + coef * diff[j]

    for i in range(n):
        yi_old = oldmean[i]
        for j in range(n):
            v = decay * S[C_OFF + i * n + j]
            v += c1 * S[PC + i] * S[PC + j]
            for k in range(mu):
                yi = (X[order[k], i] - yi_old) / sig
                yj = (X[order[k], j] - oldmean[j]) / sig
                v += cmu * w[k] * yi * yj
            for k in range(mu, L):
                yi = (X[order[k], i] - yi_old) / sig
                yj = (X[order[k], j] - oldmean[j]) / sig
                v -= cneg * wn[k] * yi * yj
            S[C_OFF + i * n + j] = v

    for i in range(n):
        d = S[C_OFF + i * n + i]
        if d < 1e-12:
            S[C_OFF + i * n + i] = 1e-12
        if d > 1e6:
            S[C_OFF + i * n + i] = 1e6

    for j in range(n):
        S[MEAN + j] = newmean[j]

    if F[order[0]] < S[1]:
        S[1] = F[order[0]]
        S[2] = 0.0
    else:
        S[2] += 1.0