import io
import os
import sys
import json
import math
import argparse
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import utils
    _DEF_ROOT = str(utils.memory_root())
except Exception:
    _DEF_ROOT = HERE
DEF_STORE = os.path.join(_DEF_ROOT, "memgraph", "main")

ALPHA = 0.5
STEPS_PER_DAY = 48
P_DECAY = 0.001
W_ABS = 1e-6
W_CAP = 0.999
BETA = 0.15
N_COUNTER = 10
C_MAX = 255

M_TABLE = ((1, 1.00), (2, 1.00), (3, 0.90), (4, 0.80), (5, 0.70),
           (6, 0.60), (7, 0.50), (8, 0.50), (9, 0.50))

ACT_FLOOR = 0.05


def m_of(c):
    if c <= 1:
        return 1.0
    return 1.0 / (1.0 + 0.5 * math.log(c))


class Graph:
    def __init__(self, out=DEF_STORE):
        self.out = out
        self.path = os.path.join(out, "graph.json")
        with io.open(self.path, "r", encoding="utf-8") as f:
            self.g = json.load(f)
        self.n = int(self.g["n"])
        self.edges = self.g["edges"]
        self.eidx = [[] for _ in range(self.n)]
        for k in range(len(self.edges)):
            self.eidx[int(self.edges[k][0])].append(k)
        self.deg = np.array([len(x) for x in self.eidx], np.int64)
        init = self.g.get("w_init")
        self.init = ([float(x) for x in init]
                     if init and len(init) == len(self.edges)
                     else [float(e[4]) for e in self.edges])
        pk = self.g.get("peak")
        self.peak = ([int(x) for x in pk]
                     if pk and len(pk) == len(self.edges)
                     else [int(e[5]) for e in self.edges])
        self.clock = int(self.g.get("clock", 0))
        lc = self.g.get("node_clock")
        self.lc = ([int(x) for x in lc]
                   if lc and len(lc) == self.n else [0] * self.n)
        ec = self.g.get("edge_clock")
        self.ec = ([int(x) for x in ec]
                   if ec and len(ec) == len(self.edges) else [0] * len(self.edges))

    def w_eff(self, k):
        age = self.clock - int(getattr(self, "ec", [0] * len(self.edges))[k])
        if age <= 0:
            return float(self.edges[k][4])
        m = m_of(self.peak[k])
        return float(self.edges[k][4]) * math.exp(-P_DECAY * m * age)

    def activity(self, i):
        ks = self.eidx[i]
        if not ks:
            return 0.0
        return float(sum(self.w_eff(k) for k in ks))


    def wsum(self, i):
        return float(sum(self.edges[k][4] for k in self.eidx[i]))

    def edge_threshold(self, i):
        return ALPHA / max(float(self.deg[i]), 1.0)


    def normalize(self, i, stamp=True, only=None):
        ks = self.eidx[i]
        if not ks:
            return
        tot = 0.0
        buf = []
        for k in ks:
            c = int(self.edges[k][5])
            f = 1.0 + BETA * math.log(c) if c > 1 else 1.0
            v = self.init[k] * f
            buf.append(v)
            tot += v
        if stamp:
            self.lc[i] = self.clock
            for k in ks:
                if only is None or k in only:
                    self.ec[k] = self.clock
        if tot <= 0:
            return
        inv = 1.0 / tot
        for k, v in zip(ks, buf):
            self.edges[k][4] = min(W_CAP, v * inv)

    def normalize_all(self):
        for i in range(self.n):
            self.normalize(i)


    def decay(self, steps=1, p=P_DECAY):
        self.clock += int(steps)
        d = int(steps // N_COUNTER)
        if d:
            for e in self.edges:
                if e[5] > 1:
                    e[5] = max(1, int(e[5]) - d)
        for e in self.edges:
            if e[5] > C_MAX:
                e[5] = C_MAX


    def touch(self, path):
        hit = 0
        seen = set()
        for a, b in zip(path, path[1:]):
            a, b = int(a), int(b)
            for k in self.eidx[a]:
                if int(self.edges[k][1]) == b:
                    if k in seen:
                        continue
                    seen.add(k)
                    c = int(self.edges[k][5]) + 1
                    self.edges[k][5] = min(C_MAX, c)
                    if c > self.peak[k]:
                        self.peak[k] = min(C_MAX, c)
                    hit += 1
        for i in dict.fromkeys(path):
            self.normalize(int(i), only=seen)
        return hit

    def revive(self, i):
        i = int(i)
        before = self.activity(i)
        self.normalize(i)
        return max(0, len(self.eidx[i])) if before < ALPHA else 0

    def silent_nodes(self, frac=0.15):
        if self.n == 0:
            return []
        act = np.array([self.activity(i) for i in range(self.n)], np.float64)
        k = max(3, int(round(self.n * frac)))
        idx = np.nonzero(act < ALPHA)[0]
        if idx.size > k:
            idx = idx[np.argsort(act[idx])[:k]]
        if idx.size < k:
            idx = np.argsort(act)[:k]
        return [int(i) for i in idx]


    def status(self):
        if self.n == 0 or not self.edges:
            z = 0.0
            return {"edges": 0, "n": self.n, "w_min": z, "w_p10": z, "w_p50": z,
                    "w_p90": z, "w_max": z, "sum_p10": z, "sum_p50": z, "sum_p90": z,
                    "silent_edge": 0, "silent_edge_pct": z, "silent_node": 0,
                    "silent_node_pct": z, "silent_pool": 0, "counter_max": 0,
                    "counter_gt1": 0}
        we = np.array([self.w_eff(k) for k in range(len(self.edges))], np.float64)
        w = we
        sums = np.array([self.activity(i) for i in range(self.n)])
        thr = np.array([self.edge_threshold(i) for i in range(self.n)])
        silent_edge = 0
        for k, e in enumerate(self.edges):
            if we[k] < thr[int(e[0])]:
                silent_edge += 1
        silent_node = int((sums < ALPHA).sum())
        c = np.array([e[5] for e in self.edges], np.int64)
        return {
            "edges": len(self.edges),
            "n": self.n,
            "w_min": float(w.min()), "w_p10": float(np.percentile(w, 10)),
            "w_p50": float(np.percentile(w, 50)), "w_p90": float(np.percentile(w, 90)),
            "w_max": float(w.max()),
            "sum_p10": float(np.percentile(sums, 10)),
            "sum_p50": float(np.percentile(sums, 50)),
            "sum_p90": float(np.percentile(sums, 90)),
            "silent_edge": silent_edge,
            "silent_edge_pct": 100.0 * silent_edge / max(len(self.edges), 1),
            "silent_node": silent_node,
            "silent_node_pct": 100.0 * silent_node / max(self.n, 1),
            "silent_pool": len(self.silent_nodes()),
            "counter_max": int(c.max()), "counter_gt1": int((c > 1).sum()),
        }

    def rebase_dates(self, steps_per_day=None):
        import io as _io
        if steps_per_day is None:
            steps_per_day = STEPS_PER_DAY
        with _io.open(os.path.join(self.out, "nodes.json"), "r", encoding="utf-8") as f:
            nodes = json.load(f)
        def _d(s):
            y, m, d = (int(x) for x in s.split("-"))
            return (y * 372 + m * 31 + d)
        idx = [_d(nd["date"]) for nd in nodes]
        if len(idx) != self.n:
            raise SystemExit("nodes.json 与 graph.json 节点数不一致")
        base = max(idx)
        self.clock = int((base - min(idx)) * steps_per_day)
        self.lc = [int((i - min(idx)) * steps_per_day) for i in idx]
        for k, e in enumerate(self.edges):
            self.ec[k] = self.lc[int(e[0])]
        return min(idx), base

    def save(self):
        self.g["edges"] = self.edges
        self.g["w_init"] = [round(float(x), 8) for x in self.init]
        self.g["peak"] = [int(x) for x in self.peak]
        self.g["clock"] = int(self.clock)
        self.g["node_clock"] = [int(x) for x in self.lc]
        self.g["edge_clock"] = [int(x) for x in self.ec]
        self.g["alpha"] = ALPHA
        self.g["beta"] = BETA
        self.g["n_counter"] = N_COUNTER
        self.g["p_decay"] = P_DECAY
        self.g["w_abs"] = W_ABS
        with io.open(self.path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(self.g, f, ensure_ascii=False)


def _fmt(st):
    return ("边 %d  节点 %d\n"
            "w    min %.5f  p10 %.5f  p50 %.5f  p90 %.5f  max %.5f\n"
            "节点出边和  p10 %.3f  p50 %.3f  p90 %.3f\n"
            "沉默边 %d (%.1f%%)   沉默节点(和<ALPHA) %d (%.1f%%)\n"
            "s4 沉默池(最低 15%%) %d 个\n"
            "counter  max %d   >1 的边 %d"
            % (st["edges"], st["n"], st["w_min"], st["w_p10"], st["w_p50"],
               st["w_p90"], st["w_max"], st["sum_p10"], st["sum_p50"], st["sum_p90"],
               st["silent_edge"], st["silent_edge_pct"], st["silent_node"],
               st["silent_node_pct"], st["silent_pool"], st["counter_max"],
               st["counter_gt1"]))


def main():
    ap = argparse.ArgumentParser(description="记忆图权重层")
    ap.add_argument("cmd", choices=["status", "norm", "decay", "touch", "revive", "rebase"])
    ap.add_argument("--out", default=DEF_STORE)
    ap.add_argument("--steps", type=int, default=1)
    ap.add_argument("--p", type=float, default=P_DECAY)
    ap.add_argument("--path", default="")
    ap.add_argument("--node", type=int, default=-1)
    ap.add_argument("--steps-per-day", type=int, default=48,
                    help="rebase 用：一天推进多少 tick（48 = 每 30 分钟一步）")
    a = ap.parse_args()

    g = Graph(a.out)
    if a.cmd == "status":
        print(_fmt(g.status()))
        return

    if a.cmd == "rebase":
        lo, hi = g.rebase_dates(a.steps_per_day)
        print("时钟按日期回溯: clock=%d  最早/最晚日期序 %d/%d  steps_per_day=%d\n"
              % (g.clock, lo, hi, a.steps_per_day) + _fmt(g.status()))
        g.save()
        print("\n已落盘 %s" % g.path)
        return

    if a.cmd == "norm":
        print("归一前:\n" + _fmt(g.status()))
        g.normalize_all()
        print("\n归一后:\n" + _fmt(g.status()))
        g.save()
        print("\n已落盘 %s" % g.path)
        return

    if a.cmd == "decay":
        print("衰减前:\n" + _fmt(g.status()))
        g.decay(a.steps, a.p)
        print("\n衰减 %d 步 (p=%.3f, 系数 %.4f):\n" % (a.steps, a.p, math.exp(-a.p * a.steps)) + _fmt(g.status()))
        g.save()
        return

    if a.cmd == "touch":
        if not a.path:
            raise SystemExit("--path 必填，例如 --path 12,45,67")
        path = [int(x) for x in a.path.split(",") if x.strip()]
        n = g.touch(path)
        print("counter+1 的边 %d 条，归一节点 %d 个\n" % (n, len(set(path))) + _fmt(g.status()))
        g.save()
        return

    if a.cmd == "revive":
        if a.node < 0:
            raise SystemExit("--node 必填")
        n = g.revive(a.node)
        print("节点 #%d 复活 %d 条沉默边\n" % (a.node, n) + _fmt(g.status()))
        g.save()
        return


if __name__ == "__main__":
    main()
