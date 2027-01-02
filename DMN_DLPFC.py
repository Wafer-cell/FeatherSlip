import io, os, sys, json, hashlib, random, argparse
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import memgraph as mg
import walk as wk
try:
    import weights as wgt
except Exception:
    wgt = None

if __name__ != "__main__":
    mg.set_sink(mg._silent)

P_SILENT = 0.35
CUT_ALPHA = 0.05

try:
    import utils
    _DEF_ROOT = str(utils.memory_root())
except Exception:
    _DEF_ROOT = HERE
OUT = os.path.join(_DEF_ROOT, "memgraph", "main")


class Store:
    def __init__(self, out=OUT, cut_alpha=CUT_ALPHA):
        nodes, vocab, meta, embs, kwembs = mg._load_store(out)
        self.nodes = nodes
        self.embs = embs
        self.vocab = vocab
        self.kwembs = kwembs
        self.adj = wk.load_adj(os.path.join(out, "graph.json"), cut_alpha)
        self.n = len(nodes)
        self.kw_idx = []
        widx = vocab
        for nd in nodes:
            arr = []
            for w in nd.get("kw", []):
                i = widx.get(w)
                if i is not None:
                    arr.append(int(i))
            self.kw_idx.append(arr)
        self.wg = None
        self._wids: set[int] = set()
        if wgt is not None:
            try:
                self.wg = wgt.Graph(out)
            except Exception:
                self.wg = None
        if self.wg is not None:
            self.act = np.array([self.wg.activity(i) for i in range(self.n)], np.float64)
        else:
            self.act = None
        df = np.zeros(len(widx), np.float64)
        for arr in self.kw_idx:
            for i in set(arr):
                df[i] += 1.0
        self.idf = np.log((self.n + 1.0) / (df + 1.0)) + 1.0

    def kw_score(self, words):
        q = [self.idf[self.vocab[w]] for w in words if w in self.vocab]
        sc = np.zeros(self.n, np.float64)
        for i, arr in enumerate(self.kw_idx):
            if not arr:
                continue
            hit = 0.0
            for k in arr:
                if self.vocab_kw_hit(k, words):
                    hit += self.idf[k]
            sc[i] = hit
        return sc

    def sem_score(self, qv):
        return self.embs @ qv

    def seeds(self, query, qv, words, rng, p_silent=P_SILENT):
        sk = self.kw_score(words)
        ss = self.sem_score(qv)
        s1 = int(np.argmax(sk))
        s2 = int(np.argmax(ss))
        rk = (-sk).argsort().argsort()
        rs = (-ss).argsort().argsort()
        rrf = 1.0 / (1.0 + rk) + 1.0 / (1.0 + rs)
        used = [s1]
        if s2 != s1:
            used.append(s2)
        s3 = s1
        for i in np.argsort(-rrf):
            i = int(i)
            if i not in used:
                s3 = i
                break
        near = set(self.adj[s1]) | set(self.adj[s2]) | set(self.adj[s3]) | {s1, s2, s3}
        s4, src = self._pick_s4(rng, near, p_silent)
        return [s1, s2, s3, s4], (sk, ss, rrf, src)

    def _pick_s4(self, rng, near, p_silent=P_SILENT):
        silent = []
        if self.wg is not None:
            silent = [i for i in self.wg.silent_nodes() if i not in near]
        if silent and rng.random() < p_silent:
            return int(rng.choice(silent)), "silent"
        pool = [i for i in range(self.n) if i not in near]
        if pool:
            return int(rng.choice(pool)), "full"
        if silent:
            return int(rng.choice(silent)), "silent"
        return int(rng.integers(self.n)), "any"

    def vocab_kw_hit(self, kwid, words):
        return kwid in self._wids



_ST: dict[str, object] = {"obj": None, "key": None}
_EMB: "mg.Embedder | None" = None


def _quiet():
    import contextlib
    return contextlib.redirect_stdout(io.StringIO())


def _get_emb():
    global _EMB
    if _EMB is None:
        with _quiet():
            _EMB = mg.Embedder(threads=4)
    return _EMB


def _get_store(out, cut_alpha=None):
    cut_alpha = CUT_ALPHA if cut_alpha is None else float(cut_alpha)
    gj = os.path.join(out, "graph.json")
    key = (out, os.path.getmtime(gj) if os.path.exists(gj) else 0.0, cut_alpha)
    obj = _ST["obj"]
    if not isinstance(obj, Store) or _ST["key"] != key:
        obj = Store(out, cut_alpha)
        _ST["obj"] = obj
        _ST["key"] = key
    return obj


def _revisions(out):
    p = os.path.join(out, "revisions.json")
    try:
        with io.open(p, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {}
    items = d.get("items") if isinstance(d, dict) else None
    return items if isinstance(items, dict) else {}


def recall(query, d=0.3, k=8, lam=None, lam_a=None, p_silent=None,
           commit=False, out=OUT, seed="", summary_chars=120, lam_w=None,
           cut_alpha=None):
    lam = wk.LAM_Q if lam is None else float(lam)
    lam_a = wk.LAM_A if lam_a is None else float(lam_a)
    lam_w = wk.LAM_W if lam_w is None else float(lam_w)
    cut_alpha = CUT_ALPHA if cut_alpha is None else float(cut_alpha)
    p_silent = P_SILENT if p_silent is None else float(p_silent)
    k = max(1, int(k))
    d = min(1.0, max(0.0, float(d)))

    st = _get_store(out, cut_alpha)
    if st.n == 0:
        return {"query": query, "kw": [], "seeds": [], "s4": "", "path_len": 0,
                "items": [], "mean_sem": 0.0, "empty": True}
    words = mg.kw_extract(query)
    st._wids = set(st.vocab[w] for w in words if w in st.vocab)
    qv = mg.encode_query(_get_emb(), [query])[0]

    rng = np.random.default_rng(
        int(hashlib.md5(seed.encode("utf-8")).hexdigest()[:8], 16) if seed else None)
    qsim = st.sem_score(qv)
    sd, extra = st.seeds(query, qv, words, rng, p_silent=p_silent)
    sk, ss, _rrf, s4src = extra

    if st.wg is not None and s4src == "silent":
        st.wg.revive(int(sd[3]))
        st.act = np.array([st.wg.activity(i) for i in range(st.n)], np.float64)

    if not words or float(np.max(sk)) <= 0:
        used = []
        for i in np.argsort(-ss):
            i = int(i)
            if i not in used:
                used.append(i)
            if len(used) >= 3:
                break
        sd = [used[1] if len(used) > 1 else used[0], used[0],
              used[2] if len(used) > 2 else used[0], sd[3]]

    seq = wk.walk(st.adj, sd, d, prefer=sd[1], qsim=qsim, lam=lam,
                  act=st.act, lam_act=lam_a, lam_w=lam_w) or sd

    revs = _revisions(out)
    items, seen, tot = [], set(), 0.0
    for i in seq:
        i = int(i)
        if i in seen:
            continue
        seen.add(i)
        nd = st.nodes[i]
        item = {
            "idx": i,
            "addr": nd.get("addr", ""),
            "date": nd["date"],
            "title": nd["title"],
            "summary": (nd["summary"] or "")[:summary_chars],
            "sem": round(float(qsim[i]), 3),
        }
        rev = revs.get(nd.get("addr", ""))
        if isinstance(rev, dict):
            item["rev"] = {"state": rev.get("state", "contested"),
                            "title": rev.get("title", ""),
                            "sum": rev.get("sum", "")}
        items.append(item)
        tot += float(qsim[i])
        if len(items) >= k:
            break

    res = {
        "query": query,
        "kw": words,
        "seeds": [int(x) for x in sd],
        "s4": s4src,
        "path_len": len(seq),
        "items": items,
        "mean_sem": round(tot / max(len(items), 1), 3),
    }

    if commit and st.wg is not None:
        before = int(st.wg.clock)
        st.wg.clock += 1
        hit = st.wg.touch([int(x) for x in seq])
        st.wg.save()
        st.act = np.array([st.wg.activity(i) for i in range(st.n)], np.float64)
        gj = os.path.join(out, "graph.json")
        _ST["key"] = (out, os.path.getmtime(gj), cut_alpha)
        res["commit"] = {"edges": hit, "clock_before": before,
                         "clock_after": int(st.wg.clock)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--d", type=float, default=0.4, help="发散度 0~1")
    ap.add_argument("--k", type=int, default=8, help="最多展示几个节点")
    ap.add_argument("--seed", default="", help="随机种子，留空则用系统熵（每次不同）")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--sweep", action="store_true", help="扫 d=0..1 看路径长度")
    ap.add_argument("--rnd", type=int, default=1,
                    help="用不用第 4 个随机种子（1 用 / 0 不用，不用则只连 3 个种子）")
    ap.add_argument("--lam", type=float, default=wk.LAM_Q,
                    help="查询偏置权重，0 = 关掉（退回只按边相似度游走）")
    ap.add_argument("--commit", action="store_true",
                    help="写回图：路径上的边 counter+1、节点归一、时钟+1。默认关")
    ap.add_argument("--p-silent", type=float, default=P_SILENT,
                    help="s4 从沉默池抽的概率（0=关掉这条缝）")
    ap.add_argument("--lam-a", type=float, default=wk.LAM_A,
                    help="活性惩罚权重，0 = 关掉（凉掉的节点不再变贵）")
    ap.add_argument("--lam-w", type=float, default=wk.LAM_W,
                    help="边强度惩罚权重（w_eff*deg 相对均匀份额），0 = 关掉")
    ap.add_argument("--cut-alpha", type=float, default=CUT_ALPHA,
                    help="读时剪枝：w_eff < alpha/deg 的边不进 adj，0 = 不剪")
    a = ap.parse_args()

    st = Store(a.out, a.cut_alpha)
    if st.n == 0:
        print("这张图还是空的。先用 memgraph.py append 把事件加进来。")
        return
    words = mg.kw_extract(a.query)
    wid = set(st.vocab[w] for w in words if w in st.vocab)
    st._wids = wid
    emb = mg.Embedder(threads=4)
    qv = mg.encode_query(emb, [a.query])[0]

    rng = np.random.default_rng(int(hashlib.md5(a.seed.encode()).hexdigest()[:8], 16) if a.seed else None)
    tag = ["s1 kw", "s2 sem", "s3 rrf", "s4 rnd"]
    qsim = st.sem_score(qv)
    sd, (sk, ss, rrf, s4src) = st.seeds(a.query, qv, words, rng, p_silent=a.p_silent)
    if s4src == "silent":
        tag[3] = "s4 sil"
    if wgt is not None and st.wg is not None and s4src == "silent":
        st.wg.revive(sd[3])
        st.act = np.array([st.wg.activity(i) for i in range(st.n)], np.float64)
    if not words or float(np.max(sk)) <= 0:
        order = [int(i) for i in np.argsort(-ss)]
        used = []
        for i in order:
            if i not in used:
                used.append(i)
            if len(used) >= 3:
                break
        sd = [used[1] if len(used) > 1 else used[0], used[0],
              used[2] if len(used) > 2 else used[0], sd[3]]
        tag = ["s1 sem2", "s2 sem", "s3 sem3", "s4 rnd"]
    if not a.rnd:
        sd, tag = sd[:3], tag[:3]
    if not words:
        print("提示: 查询没抽出关键词，只能说语义，s1/s3 用 sem 的第 2/3 名补位")
    def dump(seq, k):
        seen = set()
        n = 0
        for i in seq:
            if i in seen:
                continue
            seen.add(i)
            print("  %2d. [%s] %s" % (n, st.nodes[i]["date"], st.nodes[i]["title"][:60]))
            n += 1
            if n >= k:
                break

    print("查询: %s" % a.query)
    print("kw : %s" % (" ".join(words) if words else "(空)"))
    print("")
    print("")
    for t, i in zip(tag, sd):
        print("  %-7s #%-3d kw=%.2f sem=%.3f  %s" % (t, i, sk[i], ss[i], st.nodes[i]["title"][:56]))
    print("")

    if a.sweep:
        import time
        print("d     路径长  耗时ms")
        for dd in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
            t0 = time.time()
            sq = wk.walk(st.adj, sd, dd, prefer=sd[1], qsim=qsim, lam=a.lam,
                        act=st.act, lam_act=a.lam_a, lam_w=a.lam_w) or sd
            print("%.1f   %3d    %.1f" % (dd, len(sq), (time.time() - t0) * 1000))
        print("")

    seq = wk.walk(st.adj, sd, a.d, prefer=sd[1], qsim=qsim, lam=a.lam,
                  act=st.act, lam_act=a.lam_a, lam_w=a.lam_w) or sd

    print("d = %.2f   路径 %d 节点" % (a.d, len(seq)))
    print("")
    dump(seq, a.k)

    if a.commit:
        if st.wg is None:
            print("\n[commit] 权重层没加载，跳过")
            return
        st.wg.clock += 1
        hit = st.wg.touch(seq)
        st.wg.save()
        print("\n[commit] counter+1 边 %d 条, 归一节点 %d 个, clock=%d -> %s"
              % (hit, len(set(seq)), st.wg.clock, st.wg.path))
    else:
        print("\n(只读态，未写回。加 --commit 才会更新 counter 和时间刻度)")

if __name__ == "__main__":
    main()
