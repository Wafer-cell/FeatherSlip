import os
import re
import io
import sys
import json
import time
import hashlib
import argparse
import threading

import numpy as np


EMB_DIM = 512
DOC_CHARS = 400
MAX_TOKENS = 512
BATCH = 16
KW_TOPK = 16
KW_POS = ("n", "nr", "ns", "nt", "nz", "vn", "v", "an", "i", "l", "eng")
KW_STOP = frozenset({"ta"})

DEF_OUT = "./memgraph/main"

_ASCII_UP = re.compile(r"[A-Z]")

_BPRINT = print
_KW_QUIET = False
_LOCAL = threading.local()


def set_sink(fn):
    _LOCAL.sink = fn


def say(*parts):
    text = " ".join(str(x) for x in parts)
    sink = getattr(_LOCAL, "sink", None)
    if sink is None:
        _BPRINT(text)
    else:
        try:
            sink(text)
        except Exception:
            pass


def _silent(_text):
    pass


MODEL_REL = os.path.join("models", "bge-small-zh-v1.5")


def _has_model(base: str) -> str:
    cand = os.path.join(base, MODEL_REL)
    return cand if os.path.isfile(os.path.join(cand, "onnx_model.onnx")) else ""


def _repo_model() -> str:
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        found = _has_model(d)
        if found:
            return found
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return ""


def model_dir() -> str:
    v = os.environ.get("MEMGRAPH_MODEL")
    if v:
        return v
    found = _repo_model()
    if not found and getattr(sys, "frozen", False):
        found = _has_model(os.path.dirname(sys.executable))
    if found:
        return found
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "FeatherSlip", "models", "bge-small-zh-v1.5")



def ascii_lower(text: str) -> str:
    return _ASCII_UP.sub(lambda m: m.group().lower(), text)


def kw_extract(text: str) -> list:
    import logging as _lg
    import jieba
    import jieba.analyse
    global _KW_QUIET
    if not _KW_QUIET:
        jieba.setLogLevel(_lg.ERROR)
        _KW_QUIET = True
    tags = jieba.analyse.extract_tags(text, topK=KW_TOPK + len(KW_STOP), allowPOS=KW_POS)
    return [w for w in tags if str(w).lower() not in KW_STOP][:KW_TOPK]



class Embedder:

    def __init__(self, threads: int = 4):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        md = model_dir()
        onnx_path = os.path.join(md, "onnx_model.onnx")
        tk_path = os.path.join(md, "tokenizer.json")
        for p in (onnx_path, tk_path):
            if not os.path.isfile(p):
                if getattr(sys, "frozen", False):
                    raise SystemExit("模型文件缺失: %s\n"
                                     "把 bge-small-zh-v1.5 解压到 %s"
                                     % (p, os.path.join(os.path.dirname(sys.executable), MODEL_REL)))
                raise SystemExit("模型文件缺失: %s\n"
                                 "跑 python fetch_model.py 下到仓库 models/ 下" % p)

        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.enable_cpu_mem_arena = False
        self.sess = ort.InferenceSession(
            onnx_path, so, providers=["CPUExecutionProvider"])
        self.in_names = [i.name for i in self.sess.get_inputs()]

        self.tk = Tokenizer.from_file(tk_path)
        self.tk.enable_truncation(max_length=MAX_TOKENS)
        self.tk.no_padding()

        say("[embed] %s  threads=%d  inputs=%s" % (md, threads, self.in_names))

    def raw(self, texts: list) -> np.ndarray:
        out = []
        for i in range(0, len(texts), BATCH):
            chunk = [ascii_lower(t) for t in texts[i:i + BATCH]]
            encs = self.tk.encode_batch(chunk)
            mx = max(e.ids.__len__() for e in encs)
            ids = np.zeros((len(encs), mx), dtype=np.int64)
            am = np.zeros((len(encs), mx), dtype=np.int64)
            for r, e in enumerate(encs):
                n = len(e.ids)
                ids[r, :n] = e.ids
                am[r, :n] = e.attention_mask
            feed = {"input_ids": ids, "attention_mask": am}
            if "token_type_ids" in self.in_names:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self.sess.run(None, feed)[0]
            out.append(h[:, 0, :].astype(np.float32))
        return np.vstack(out) if out else np.zeros((0, EMB_DIM), np.float32)


def center_normalize(mat: np.ndarray, mean=None):
    if mat.shape[0] == 0:
        z = np.zeros((EMB_DIM,), np.float32) if mean is None else np.asarray(mean, np.float32).ravel()
        return mat, z
    m = mat.mean(axis=0) if mean is None else np.asarray(mean, dtype=np.float32).ravel()
    v = mat - m.reshape(1, -1)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (v / n).astype(np.float32), m.astype(np.float32)


def l2_only(mat: np.ndarray) -> np.ndarray:
    if mat.shape[0] == 0:
        return mat
    n = np.linalg.norm(mat, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (mat / n).astype(np.float32)


def encode_query(emb, texts: list) -> np.ndarray:
    return l2_only(emb.raw(texts))



def _uid(title: str, summary: str) -> str:
    return hashlib.sha256((title + "\0" + summary).encode("utf-8")).hexdigest()


def load_corpus(path: str) -> dict:
    with io.open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise SystemExit("memory.json 顶层应当是 {日期: [事件]}")
    return data


def build_nodes(corpus: dict) -> list:
    nodes = []
    for date in sorted(corpus):
        evs = corpus[date]
        for idx, ev in enumerate(evs):
            if isinstance(ev, str):
                text = ev.strip()
                if not text:
                    continue
                title, summary = text[:40], text
                raw_ref, session, legacy = [], 0, True
            elif isinstance(ev, dict):
                title = (ev.get("title") or "").strip()
                summary = (ev.get("sum") or ev.get("summary") or "").strip()
                if not title and not summary:
                    continue
                raw_ref = ev.get("raw_ref") or []
                session = int(ev.get("session") or 0)
                legacy = False
            else:
                continue
            nodes.append({
                "addr": "%s|%d|%d" % (date, session, idx),
                "uid": _uid(title, summary),
                "date": date,
                "session": session,
                "index": idx,
                "title": title,
                "summary": summary,
                "raw_ref": raw_ref if isinstance(raw_ref, list) else [],
                "legacy": legacy,
                "kw": kw_extract(title + "。" + summary),
            })
    return nodes


def doc_text(node: dict) -> str:
    if node["legacy"]:
        return node["summary"][:DOC_CHARS]
    return node["title"] + "。" + node["summary"][:DOC_CHARS]




TAU_KW = 0.80
NEI_KW = 16
NEI_SEM = 16
NEI_EMO = 8
EMO_SCALE = 12.0
EMO_INTEN = 2.0

W_CAP = 0.9
W_SIM = 0.7
W_FLOOR = 0.01

KIND = {"kw": 0, "sem": 1, "emo": 2}
KIND_NAME = {0: "kw", 1: "sem", 2: "emo"}


def kw_pair_matrix(nodes: list, vocab: dict, kw_mat: np.ndarray) -> np.ndarray:
    n = len(nodes)
    S = np.full((n, n), -1.0, dtype=np.float32)
    idx = np.full((n, KW_TOPK), -1, dtype=np.int64)
    for i, nd in enumerate(nodes):
        ws = [w.strip() for w in nd["kw"] if w.strip() in vocab][:KW_TOPK]
        for k, w in enumerate(ws):
            idx[i, k] = vocab[w]
    has = idx >= 0
    safe = np.where(has, idx, 0)
    for i in range(n):
        if not has[i].any():
            continue
        v = (kw_mat[safe[i]] @ kw_mat.T).max(0)
        sc = np.where(has, v[safe], -1.0)
        S[i] = sc.max(1)
    np.fill_diagonal(S, -1.0)
    return np.maximum(S, S.T)


def sem_pair_matrix(embs: np.ndarray) -> np.ndarray:
    D = (embs @ embs.T).astype(np.float32)
    np.fill_diagonal(D, -1.0)
    return D


def load_emos(out: str) -> dict:
    p = os.path.join(out, "emos.json")
    if not os.path.isfile(p):
        return {}
    with io.open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    return d if isinstance(d, dict) else {}


def emo_pair_matrix(nodes: list, emos: dict) -> np.ndarray:
    n = len(nodes)
    M = np.zeros((n, 6), np.float32)
    has = np.zeros(n, dtype=bool)
    for i, nd in enumerate(nodes):
        v = emos.get(nd.get("addr"))
        if isinstance(v, (list, tuple)) and len(v) == 6:
            M[i] = [float(x) for x in v]
            has[i] = True
    if not has.any():
        return np.full((n, n), -1.0, dtype=np.float32)
    med = np.median(M[has], axis=0).astype(np.float32)
    C = M - med.reshape(1, -1)
    inten = np.linalg.norm(C, axis=1)
    D = np.linalg.norm(C[:, None, :] - C[None, :, :], axis=2).astype(np.float32)
    S = np.maximum(0.0, 1.0 - D / EMO_SCALE)
    S *= np.minimum(1.0, np.minimum(inten[:, None], inten[None, :]) / EMO_INTEN)
    S[~has, :] = -1.0
    S[:, ~has] = -1.0
    np.fill_diagonal(S, -1.0)
    return S.astype(np.float32)


def topk_adj(score: np.ndarray, k: int, tie=None, thresh=None) -> np.ndarray:
    n = score.shape[0]
    A = np.zeros((n, n), dtype=bool)
    for i in range(n):
        s = score[i]
        cand = np.nonzero(s >= thresh)[0] if thresh is not None else np.arange(n)
        cand = cand[cand != i]
        if cand.size == 0:
            continue
        if cand.size > k:
            if tie is None:
                order = np.argsort(-s[cand], kind="stable")
            else:
                order = np.lexsort((tie[i][cand], -s[cand]))
            cand = cand[order[:k]]
        A[i, cand] = True
    A |= A.T
    np.fill_diagonal(A, False)
    return A


def _components(A: np.ndarray):
    n = A.shape[0]
    seen = np.zeros(n, dtype=bool)
    sizes = []
    for s in range(n):
        if seen[s]:
            continue
        stack = [s]
        seen[s] = True
        cnt = 0
        while stack:
            u = stack.pop()
            cnt += 1
            for v in np.nonzero(A[u])[0]:
                if not seen[v]:
                    seen[v] = True
                    stack.append(int(v))
        sizes.append(cnt)
    sizes.sort(reverse=True)
    return len(sizes), sizes


def _report(tag: str, A: np.ndarray):
    deg = A.sum(1)
    ncomp, sizes = _components(A)
    say("[edge] %-4s 边 %6d  平均度 %5.1f  最大 %3d  孤立 %3d  分量 %d  最小分量 %d"
          % (tag, A.sum() // 2, deg.mean(), deg.max(), int((deg == 0).sum()),
             ncomp, sizes[-1] if sizes else 0))
    return deg


def cmd_edges(args):
    t0 = time.time()
    out = args.out
    nodes, vocab, meta, embs, kw_mat = _load_store(out)
    n = len(nodes)
    say("[edge] 载入 %d 节点  %d 词  doc %s" % (n, len(vocab), embs.shape))

    S = kw_pair_matrix(nodes, vocab, kw_mat)
    D = sem_pair_matrix(embs)
    say("[edge] 相似度矩阵算完 %.1fs" % (time.time() - t0))

    A_kw = topk_adj(S, NEI_KW, tie=D, thresh=TAU_KW)
    A_sem = topk_adj(D, NEI_SEM)
    emos = load_emos(out)
    have_emo = sum(1 for nd in nodes if isinstance(emos.get(nd.get("addr")), (list, tuple)))
    if have_emo:
        E = emo_pair_matrix(nodes, emos)
        A_emo = topk_adj(E, NEI_EMO, thresh=0.0)
    else:
        E = None
        A_emo = np.zeros((n, n), dtype=bool)

    say("[edge] ---- 单通道 ----")
    _report("kw", A_kw)
    _report("sem", A_sem)
    if have_emo:
        _report("emo", A_emo)
    else:
        say("[edge] emo  跳过: 没有 emos.json（先跑 emotion.py fill）")

    U = A_kw | A_sem | A_emo
    say("[edge] ---- 并集 ----")
    udeg = _report("all", U)
    say("[edge] 超 %d 邻居的节点 %d (%.1f%%)  重叠(kw&sem) %d 对"
          % (NEI_KW, int((udeg > NEI_KW).sum()), 100.0 * (udeg > NEI_KW).mean(),
             (A_kw & A_sem).sum() // 2))

    ties = np.abs(S[np.triu_indices(n, 1)] - 1.0) < 1e-6
    say("[edge] kw 恰好 1.000 的节点对 %d (%.1f%%)" % (ties.sum(), 100.0 * ties.mean()))

    deg_safe = np.maximum(udeg, 1)
    inv_n = 1.0 / deg_safe

    def _w(sim, i, j):
        w = W_SIM * float(sim) + (1.0 - W_SIM) * inv_n[i]
        return round(float(min(W_CAP, max(w, W_FLOOR))), 5)

    edges = []
    for i in range(n):
        for j in np.nonzero(A_kw[i] & (np.arange(n) > i))[0]:
            sim = float(S[i, j])
            edges.append([int(i), int(j), KIND["kw"], round(sim, 5), _w(sim, i, j), 1])
            edges.append([int(j), int(i), KIND["kw"], round(sim, 5), _w(sim, j, i), 1])
        for j in np.nonzero(A_sem[i] & (np.arange(n) > i))[0]:
            sim = float(D[i, j])
            edges.append([int(i), int(j), KIND["sem"], round(sim, 5), _w(sim, i, j), 1])
            edges.append([int(j), int(i), KIND["sem"], round(sim, 5), _w(sim, j, i), 1])
        if E is not None:
            for j in np.nonzero(A_emo[i] & (np.arange(n) > i))[0]:
                sim = float(E[i, j])
                edges.append([int(i), int(j), KIND["emo"], round(sim, 5), _w(sim, i, j), 1])
                edges.append([int(j), int(i), KIND["emo"], round(sim, 5), _w(sim, j, i), 1])

    graph = {
        "n": n,
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tau_kw": TAU_KW, "nei_kw": NEI_KW, "nei_sem": NEI_SEM, "nei_emo": NEI_EMO, "emo_scale": EMO_SCALE,
        "w_cap": W_CAP, "w_floor": W_FLOOR,
        "w_sim": W_SIM,
        "w_init": "clamp(w_cap, W_SIM*sim + (1-W_SIM)*(1/deg))",
        "edges": edges,
        "directed": True,
    }
    _dump_json(os.path.join(out, "graph.json"), graph)
    say("[edge] 落盘 %d 条边 -> graph.json  总耗时 %.1fs"
          % (len(edges), time.time() - t0))



def cmd_init(args):
    out = args.out
    os.makedirs(out, exist_ok=True)
    _dump_json(os.path.join(out, "nodes.json"), [])
    _dump_json(os.path.join(out, "vocab.json"), {})
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "corpus": os.path.abspath(args.corpus) if args.corpus else "",
        "n_nodes": 0, "n_kw": 0, "emb_dim": EMB_DIM,
        "pooling": "cls", "center": False, "l2": True,
        "pooling_note": "cls+l2only (2026-11-29 起不再减均值)",
        "doc_chars": DOC_CHARS, "max_tokens": MAX_TOKENS, "kw_topk": KW_TOPK,
        "model": model_dir(),
    }
    _dump_json(os.path.join(out, "meta.json"), meta)
    z = np.zeros((0, EMB_DIM), np.float32)
    np.save(os.path.join(out, "embs.npy"), z)
    np.save(os.path.join(out, "kwembs.npy"), z)
    np.save(os.path.join(out, "mean_doc.npy"), np.zeros((EMB_DIM,), np.float32))
    np.save(os.path.join(out, "mean_kw.npy"), np.zeros((EMB_DIM,), np.float32))
    graph = {
        "n": 0, "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tau_kw": TAU_KW, "nei_kw": NEI_KW, "nei_sem": NEI_SEM,
        "nei_emo": NEI_EMO, "emo_scale": EMO_SCALE,
        "incomplete": False, "emo_missing": 0,
        "w_cap": W_CAP, "w_floor": W_FLOOR, "w_sim": W_SIM,
        "w_init": "clamp(w_cap, w_sim*sim + (1-w_sim)*(1/deg))",
        "edges": [], "peak": [], "w_init_list_missing": True,
        "clock": 0, "node_clock": [], "edge_clock": [], "directed": True,
    }
    _dump_json(os.path.join(out, "graph.json"), graph)
    say("[init] 空图 -> %s" % os.path.abspath(out))
    say("[init] 之后: python memgraph.py append --corpus ./memory.json")


def _day_seq(s):
    y, m, d = (int(x) for x in s.split("-"))
    return y * 372 + m * 31 + d


def cmd_append(args):
    APPEND_WARN = 4000
    t0 = time.time()
    out = args.out
    gpath = os.path.join(out, "graph.json")
    if not os.path.isfile(gpath):
        raise SystemExit("没有 %s；先跑 `python memgraph.py init --out %s`" % (gpath, out))

    nodes_old, vocab_old, meta_old, embs_old, kw_old = _load_store(out)
    if kw_old.shape[0] != len(vocab_old):
        raise SystemExit("旧图词表与向量行数不一致: %d vs %d"
                         % (kw_old.shape[0], len(vocab_old)))
    corpus = load_corpus(args.corpus)
    nodes_all = build_nodes(corpus)

    old_addr = {nd["addr"]: i for i, nd in enumerate(nodes_old)}
    now_addr = {nd["addr"] for nd in nodes_all}
    new_nodes = [nd for nd in nodes_all if nd["addr"] not in old_addr]
    gone = [a for a in old_addr if a not in now_addr]
    say("[append] 旧 %d / 语料 %d / 新增 %d / 语料里消失 %d"
          % (len(nodes_old), len(nodes_all), len(new_nodes), len(gone)))
    if gone:
        say("[append] 消失的 addr 保留在图中、不再更新: %s%s"
              % (", ".join(gone[:4]), " ..." if len(gone) > 4 else ""))
    if not new_nodes:
        say("[append] 没有新事件，图不动  %.2fs" % (time.time() - t0))
        return {"incomplete": False, "nodes": len(nodes_old), "edges": 0, "skipped": True}

    emb = Embedder(threads=args.threads)

    t1 = time.time()
    embs_new = l2_only(emb.raw([doc_text(nd) for nd in new_nodes]))
    nodes = list(nodes_old) + new_nodes
    embs = (np.vstack([embs_old, embs_new]).astype(np.float32)
            if len(nodes_old) else embs_new)
    say("[append] 新 doc 向量 %s  %.1fs" % (embs_new.shape, time.time() - t1))

    vocab = dict(vocab_old)
    order_new = []
    for nd in new_nodes:
        for w in nd["kw"]:
            w = w.strip()
            if w and w not in vocab:
                vocab[w] = len(vocab)
                order_new.append(w)
    if order_new:
        t2 = time.time()
        kw_mat = np.vstack([kw_old, l2_only(emb.raw(order_new))]).astype(np.float32)
        say("[append] 新词 %d 个  %.1fs" % (len(order_new), time.time() - t2))
    else:
        kw_mat = kw_old

    n = len(nodes)
    if n > APPEND_WARN:
        say("[append] 警告: %d 节点，全量相似度矩阵开始变贵（n^2）。到 5k 以上该改分块" % n)

    t3 = time.time()
    S = kw_pair_matrix(nodes, vocab, kw_mat)
    D = sem_pair_matrix(embs)
    A_kw = topk_adj(S, NEI_KW, tie=D, thresh=TAU_KW)
    A_sem = topk_adj(D, NEI_SEM)

    emos = load_emos(out)
    need = [nd for nd in nodes if not isinstance(emos.get(nd.get("addr")), (list, tuple))]
    emo_ok = True
    if need:
        say("[append] 新节点缺六轴分 %d 条, 先补分" % len(need))
        try:
            import emotion as _emo
            done, failed = _emo.fill_store(out, log=say, nodes=nodes)
            say("[append] emo 补分 完成 %d 失败 %d" % (done, failed))
            if failed:
                emo_ok = False
            emos = load_emos(out)
        except Exception as e:
            emo_ok = False
            say("[append] emo 打分异常(%s: %s), 本次只建 kw/sem" % (type(e).__name__, e))
    have_emo = sum(1 for nd in nodes if isinstance(emos.get(nd.get("addr")), (list, tuple)))
    if have_emo >= n:
        E = emo_pair_matrix(nodes, emos)
        A_emo = topk_adj(E, NEI_EMO, thresh=0.0)
    elif have_emo:
        E = emo_pair_matrix(nodes, emos)
        A_emo = topk_adj(E, NEI_EMO, thresh=0.0)
        emo_ok = False
    else:
        E = None
        A_emo = np.zeros((n, n), dtype=bool)
        emo_ok = False
    if not emo_ok:
        say("[append] emo 通道不完整: %d/%d 节点有分" % (have_emo, n))

    U = A_kw | A_sem | A_emo
    udeg = U.sum(1)
    say("[append] 重建边 %.1fs  平均度 %.1f  孤立 %d"
          % (time.time() - t3, udeg.mean(), int((udeg == 0).sum())))

    with io.open(gpath, "r", encoding="utf-8") as f:
        g_old = json.load(f)
    g_old = g_old if isinstance(g_old, dict) else {}
    old_edges = g_old.get("edges") or []
    old_peak = g_old.get("peak") or []
    old_ec = g_old.get("edge_clock") or []
    keep = {}
    eck = {}
    for k, e in enumerate(old_edges):
        key = (int(e[0]), int(e[1]), int(e[2]))
        pk = int(old_peak[k]) if k < len(old_peak) else int(e[5])
        keep[key] = (int(e[5]), pk)
        if k < len(old_ec):
            eck[key] = int(old_ec[k])

    deg_safe = np.maximum(udeg, 1)
    inv_n = 1.0 / deg_safe
    edges, peak, ecl = [], [], []

    def _emit(i, j, kind, sim, use_deg):
        for a, b in ((int(i), int(j)), (int(j), int(i))):
            w = W_SIM * sim + (1.0 - W_SIM) * inv_n[use_deg]
            w = round(min(W_CAP, max(w, W_FLOOR)), 5)
            c, pk = keep.get((a, b, kind), (1, 1))
            edges.append([a, b, kind, round(sim, 5), w, c])
            peak.append(pk)
            ecl.append(eck.get((a, b, kind), -1))

    for i in range(n):
        for j in np.nonzero(A_kw[i] & (np.arange(n) > i))[0]:
            _emit(i, j, KIND["kw"], float(S[i, j]), i)
        for j in np.nonzero(A_sem[i] & (np.arange(n) > i))[0]:
            _emit(i, j, KIND["sem"], float(D[i, j]), i)
        if E is not None:
            for j in np.nonzero(A_emo[i] & (np.arange(n) > i))[0]:
                _emit(i, j, KIND["emo"], float(E[i, j]), i)

    clock_old = int(g_old.get("clock", 0))
    lc_old = list(g_old.get("node_clock") or [])
    lc_old = (lc_old + [0] * len(nodes_old))[:len(nodes_old)]
    dates_old = [_day_seq(nd["date"]) for nd in nodes_old]
    dmin = min(dates_old) if dates_old else min(_day_seq(nd["date"]) for nd in new_nodes)
    spd = int(args.steps_per_day)
    lc_new = [int((_day_seq(nd["date"]) - dmin) * spd) for nd in new_nodes]
    lc = lc_old + lc_new
    clock = max([clock_old] + lc)
    for k, e in enumerate(edges):
        if ecl[k] < 0:
            ecl[k] = lc[int(e[0])]

    graph = {
        "n": n,
        "built": g_old.get("built", time.strftime("%Y-%m-%d %H:%M:%S")),
        "appended": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tau_kw": TAU_KW, "nei_kw": NEI_KW, "nei_sem": NEI_SEM,
        "w_cap": W_CAP, "w_floor": W_FLOOR, "w_sim": W_SIM,
        "w_init": [round(float(e[4]), 8) for e in edges],
        "edges": edges, "peak": peak,
        "clock": int(clock), "node_clock": [int(x) for x in lc],
        "edge_clock": [int(x) for x in ecl],
        "directed": True,
        "incomplete": bool(not emo_ok),
        "emo_missing": int(n - have_emo),
    }
    _dump_json(gpath, graph)
    _dump_json(os.path.join(out, "nodes.json"), nodes)
    _dump_json(os.path.join(out, "vocab.json"), vocab)
    np.save(os.path.join(out, "embs.npy"), embs)
    np.save(os.path.join(out, "kwembs.npy"), kw_mat)
    meta_old.update({"n_nodes": n, "n_kw": len(vocab),
                     "appended": time.strftime("%Y-%m-%d %H:%M:%S")})
    _dump_json(os.path.join(out, "meta.json"), meta_old)

    import weights as wgt
    g = wgt.Graph(out)
    for i in range(n):
        g.normalize(i, stamp=False)
    g.save()
    say("[append] 落盘 %d 节点 / %d 边，clock=%d  总耗时 %.1fs"
          % (n, len(edges), g.clock, time.time() - t0))
    say("[append] 提示: 增量只重建拓扑，不重算已有的 w 分配比例；"
          "想全量重排就跑 build -> edges -> norm -> rebase")
    return {"incomplete": (not emo_ok), "nodes": n, "edges": len(edges),
            "emo_missing": n - have_emo, "skipped": False}


def cmd_build(args):
    t0 = time.time()
    corpus = load_corpus(args.corpus)
    nodes = build_nodes(corpus)
    say("[build] 事件 %d 条（legacy %d 条）  日期 %d 天  耗时 %.1fs"
          % (len(nodes), sum(1 for n in nodes if n["legacy"]),
             len(corpus), time.time() - t0))

    emb = Embedder(threads=args.threads)

    t1 = time.time()
    docs = [doc_text(n) for n in nodes]
    doc_mat = l2_only(emb.raw(docs))
    mean_doc = emb.raw(docs).mean(axis=0)
    say("[build] doc 向量 %s  %.1fs" % (doc_mat.shape, time.time() - t1))

    t2 = time.time()
    vocab, order = {}, []
    for n in nodes:
        for w in n["kw"]:
            w = w.strip()
            if w and w not in vocab:
                vocab[w] = len(order)
                order.append(w)
    kw_mat = l2_only(emb.raw(order))
    mean_kw = kw_mat.mean(axis=0)
    say("[build] kw 词向量 %s（%d 个不同词）  %.1fs"
          % (kw_mat.shape, len(order), time.time() - t2))

    out = args.out
    os.makedirs(out, exist_ok=True)
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "corpus": os.path.abspath(args.corpus),
        "n_nodes": len(nodes),
        "n_kw": len(order),
        "emb_dim": EMB_DIM,
        "pooling": "cls",
        "center": False,
        "l2": True,
        "pooling_note": "cls+l2only (2026-11-29 起不再减均值)",
        "doc_chars": DOC_CHARS,
        "max_tokens": MAX_TOKENS,
        "kw_topk": KW_TOPK,
        "model": model_dir(),
    }
    _dump_json(os.path.join(out, "nodes.json"), nodes)
    _dump_json(os.path.join(out, "vocab.json"), vocab)
    _dump_json(os.path.join(out, "meta.json"), meta)
    np.save(os.path.join(out, "embs.npy"), doc_mat)
    np.save(os.path.join(out, "kwembs.npy"), kw_mat)
    np.save(os.path.join(out, "mean_doc.npy"), mean_doc)
    np.save(os.path.join(out, "mean_kw.npy"), mean_kw)
    say("[build] 落盘 -> %s" % os.path.abspath(out))
    say("[build] 总耗时 %.1fs" % (time.time() - t0))
    _selfcheck(nodes, doc_mat, kw_mat, vocab)


def _dump_json(path, obj):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _load_store(out: str):
    def _j(name):
        with io.open(os.path.join(out, name), "r", encoding="utf-8") as f:
            return json.load(f)
    nodes = _j("nodes.json")
    vocab = _j("vocab.json")
    meta = _j("meta.json")
    embs = np.load(os.path.join(out, "embs.npy"))
    kwembs = np.load(os.path.join(out, "kwembs.npy"))
    return nodes, vocab, meta, embs, kwembs


def load_mean(out: str):
    g = lambda f: np.load(os.path.join(out, f))
    return g("mean_doc.npy"), g("mean_kw.npy")


def _selfcheck(nodes, doc_mat, kw_mat, vocab):
    say("\n[check] ---- 自检 ----")
    assert doc_mat.shape == (len(nodes), EMB_DIM), doc_mat.shape
    assert kw_mat.shape == (len(vocab), EMB_DIM), kw_mat.shape
    assert doc_mat.dtype == np.float32 and kw_mat.dtype == np.float32

    dn = np.linalg.norm(doc_mat, axis=1)
    say("[check] doc 向量模长 min/max = %.6f / %.6f" % (dn.min(), dn.max()))
    assert abs(dn.min() - 1.0) < 1e-3 and abs(dn.max() - 1.0) < 1e-3, "L2 归一没生效"

    uids = [n["uid"] for n in nodes]
    say("[check] uid 唯一 %d / %d" % (len(set(uids)), len(uids)))
    addrs = [n["addr"] for n in nodes]
    say("[check] addr 唯一 %d / %d" % (len(set(addrs)), len(addrs)))

    nk = [len(n["kw"]) for n in nodes]
    say("[check] kw 数 min/p50/max = %d / %d / %d（空 kw 的节点 %d 条）"
          % (min(nk), int(np.median(nk)), max(nk), sum(1 for x in nk if x == 0)))

    idx = np.linspace(0, len(nodes) - 1, min(20, len(nodes))).astype(int)
    sub = doc_mat[idx]
    sim = sub @ sub.T
    off = sim[~np.eye(len(idx), dtype=bool)]
    say("[check] doc 抽样两两 cos: p50 %.3f  p90 %.3f  max %.3f"
          % (float(np.percentile(off, 50)), float(np.percentile(off, 90)), float(off.max())))

    ln = [len(doc_text(n)) for n in nodes]
    say("[check] 送入模型的文本长度 min/p50/max = %d / %d / %d"
          % (min(ln), int(np.median(ln)), max(ln)))


def cmd_stats(args):
    out = args.out
    if not os.path.isdir(out):
        raise SystemExit("没有找到 %s，先跑 build" % os.path.abspath(out))
    nodes, vocab, meta, embs, kwembs = _load_store(out)
    say(json.dumps(meta, ensure_ascii=False, indent=1))
    say("nodes %d  embs %s  kw %d  kwembs %s"
          % (len(nodes), embs.shape, len(vocab), kwembs.shape))
    dates = {}
    for n in nodes:
        dates[n["date"]] = dates.get(n["date"], 0) + 1
    say("按日期:", " ".join("%s:%d" % (d, c) for d, c in sorted(dates.items())))
    say("legacy %d 条" % sum(1 for n in nodes if n["legacy"]))
    _selfcheck(nodes, embs, kwembs, vocab)


def main():
    ap = argparse.ArgumentParser(description="记忆系统 v2 图存储层")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="从 memory.json 建节点表和向量")
    b.add_argument("--corpus", default="./memory.json")
    b.add_argument("--out", default=DEF_OUT)
    b.add_argument("--threads", type=int, default=4,
                   help="onnx 线程数，别开满，昨天开到 8 把内存吃穿了")
    b.set_defaults(func=cmd_build)

    s = sub.add_parser("stats", help="查看已落盘的图存储")
    s.add_argument("--out", default=DEF_OUT)
    s.set_defaults(func=cmd_stats)

    e = sub.add_parser("edges", help="三通道建边，落 graph.json")
    e.add_argument("--out", default=DEF_OUT)
    e.set_defaults(func=cmd_edges)

    i0 = sub.add_parser("init", help="建一张空图（新实例/新人格用）")
    i0.add_argument("--out", default=DEF_OUT)
    i0.add_argument("--corpus", default="")
    i0.set_defaults(func=cmd_init)

    ap_ = sub.add_parser("append", help="增量：把 memory.json 新增的事件追加进图")
    ap_.add_argument("--corpus", default="./memory.json")
    ap_.add_argument("--out", default=DEF_OUT)
    ap_.add_argument("--threads", type=int, default=4)
    ap_.add_argument("--steps-per-day", type=int, default=48)
    ap_.set_defaults(func=cmd_append)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
