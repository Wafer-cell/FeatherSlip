import io, os, json, heapq
import numpy as np

L_MAX = 12
LAM_Q = 1.5
LAM_A = 0.5
ACT_FLOOR = 0.05


def load_adj(path):
    with io.open(path, encoding="utf-8") as f:
        gd = json.load(f)
    n = gd["n"]
    adj = [dict() for _ in range(n)]
    for a, b, k, sim, w, c in gd["edges"]:
        a, b = int(a), int(b)
        cur = adj[a].get(b)
        if cur is None or sim > cur[1]:
            adj[a][b] = (int(k), float(sim))
            adj[b][a] = (int(k), float(sim))
    return adj


def cost(u, v, s, d, qsim=None, lam=LAM_Q, act=None, lam_act=LAM_A):
    c = (1.0 - d) * (1.0 - s) + d * s
    if qsim is not None and lam > 0.0:
        c += lam * (1.0 - float(qsim[v]))
    if act is not None and lam_act > 0.0:
        a = float(act[v])
        if a < 0.999:
            c *= 1.0 + lam_act * (1.0 / max(a, ACT_FLOOR) - 1.0)
    return c


def build_cost(adj, d, qsim=None, lam=LAM_Q, act=None, lam_act=LAM_A):
    n = len(adj)
    C = np.full((n, n), np.inf, np.float64)
    qpen = None
    if qsim is not None and lam > 0.0:
        qpen = lam * (1.0 - np.asarray(qsim, np.float64))
    mult = None
    if act is not None and lam_act > 0.0:
        a = np.maximum(np.asarray(act, np.float64), ACT_FLOOR)
        mult = 1.0 + lam_act * (1.0 / a - 1.0)
        mult[a >= 0.999] = 1.0
    for u in range(n):
        row = C[u]
        for v, (k, s) in adj[u].items():
            c = (1.0 - d) * (1.0 - s) + d * s
            if qpen is not None:
                c += qpen[v]
            row[v] = c
        if mult is not None:
            row *= mult
    return C


def dijkstra(adj, src, d, qsim=None, lam=LAM_Q, act=None, lam_act=LAM_A,
             max_pops=200000, C=None):
    n = len(adj)
    if C is None:
        C = build_cost(adj, d, qsim, lam, act, lam_act)
    dist = np.full(n, np.inf, np.float64)
    prev = np.full(n, -1, np.int32)
    dist[src] = 0.0
    done = np.zeros(n, dtype=bool)
    for _ in range(n):
        cand = np.where(done, np.inf, dist)
        u = int(np.argmin(cand))
        if not np.isfinite(cand[u]):
            break
        done[u] = True
        nd = dist[u] + C[u]
        better = (nd < dist) & (~done)
        if better.any():
            prev[better] = u
            dist = np.where(better, nd, dist)
    return dist, prev


def path_of(dist, prev, s, t):
    if not np.isfinite(dist[t]):
        return None
    out, cur = [], t
    while cur != -1:
        out.append(cur)
        if cur == s:
            break
        cur = prev[cur]
    return out[::-1] if out and out[-1] == s else None


def dp_steps(adj, src, tgt, steps, d, qsim=None, lam=LAM_Q, act=None,
             lam_act=LAM_A, C=None):
    n = len(adj)
    if C is None:
        C = build_cost(adj, d, qsim, lam, act, lam_act)
    layer = np.full(n, np.inf, np.float64)
    layer[src] = 0.0
    prevv = np.full(n, -1, np.int32)
    hist = []
    ar = np.arange(n)
    for _ in range(steps):
        tmp = layer[:, None] + C
        m = prevv >= 0
        tmp[ar[m], prevv[m]] = np.inf
        arg = np.argmin(tmp, axis=0)
        nv = tmp[arg, ar]
        hist.append(arg)
        layer, prevv = nv, np.where(np.isfinite(nv), arg, -1).astype(np.int32)
        if not np.isfinite(layer).any():
            return None
    if not np.isfinite(layer[tgt]):
        return None
    seq, v = [tgt], tgt
    for step in range(steps, 0, -1):
        u = int(hist[step - 1][v])
        if u < 0:
            return None
        seq.append(u)
        v = u
    return seq[::-1]


def segment(adj, a, b, d, qsim=None, lam=LAM_Q, act=None, lam_act=LAM_A, C=None):
    if C is None:
        C = build_cost(adj, d, qsim, lam, act, lam_act)
    dist, prev = dijkstra(adj, a, d, C=C)
    short = path_of(dist, prev, a, b)
    if short is None:
        return None
    if d <= 0.0:
        return short
    L = len(short) - 1
    want = int(round(L + d * (L_MAX - L)))
    want = max(L, min(want, L_MAX))
    if want == L:
        return short
    seq = dp_steps(adj, a, b, want, d, C=C)
    return seq if seq else short


def tsp_order(adj, seeds, d, qsim=None, lam=LAM_Q, act=None, lam_act=LAM_A, C=None):
    k = len(seeds)
    if C is None:
        C = build_cost(adj, d, qsim, lam, act, lam_act)
    D = {}
    for s in seeds:
        dist, prev = dijkstra(adj, s, d, C=C)
        for t in seeds:
            if t != s:
                D[(s, t)] = dist[t]
    best, parent = {}, {}
    for i in range(k):
        best[(1 << i, i)] = 0.0
    for mask in range(1, 1 << k):
        for i in range(k):
            if not (mask & (1 << i)) or (mask, i) not in best:
                continue
            for j in range(k):
                if mask & (1 << j):
                    continue
                key = (mask | (1 << j), j)
                c = best[(mask, i)] + D[(seeds[i], seeds[j])]
                if c < best.get(key, float("inf")):
                    best[key] = c
                    parent[key] = i
    full = (1 << k) - 1
    if not any(np.isfinite(best.get((full, i), float("inf"))) for i in range(k)):
        return None
    end = min(range(k), key=lambda i: best.get((full, i), float("inf")))
    order, mask, i = [], full, end
    while True:
        order.append(i)
        p = parent.get((mask, i))
        mask &= ~(1 << i)
        if p is None:
            break
        i = p
    return order[::-1]


def walk(adj, seeds, d=0.0, prefer=None, qsim=None, lam=LAM_Q, act=None,
         lam_act=LAM_A):
    seeds = list(dict.fromkeys(seeds))
    if len(seeds) < 2:
        return seeds
    C = build_cost(adj, d, qsim, lam, act, lam_act)
    order = tsp_order(adj, seeds, d, C=C)
    if order is None:
        return None
    if prefer is not None and prefer in seeds:
        i0 = order.index(seeds.index(prefer))
        order = order[i0:] + order[:i0]
    seq = []
    for a, b in zip(order, order[1:]):
        seg = segment(adj, seeds[a], seeds[b], d, C=C)
        if seg is None:
            return None
        seq += seg if not seq else seg[1:]
    return seq or [seeds[0]]
