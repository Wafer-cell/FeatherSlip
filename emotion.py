import io
import os
import sys
import json
import time
import argparse
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
def _repo_root():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        if os.path.isfile(os.path.join(d, "main.py")) and os.path.isfile(os.path.join(d, "memory.json")):
            return d
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return None


def _default_main():
    env = os.environ.get("FS_V2_GRAPH_DIR")
    if env:
        return env
    try:
        import utils
        return os.path.join(str(utils.data_root()), "memgraph", "main")
    except Exception:
        pass
    r = _repo_root()
    if r:
        return os.path.join(r, "memgraph", "main")
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "FeatherSlip", "memgraph", "main298")

DEF_MAIN = _default_main()

AXES = ["好恶", "强弱", "松紧", "明暗", "亲疏", "自评"]
AXES_EN = ["vallence", "power", "arousal", "valence2", "closeness", "self"]

_say = None


def say(*a):
    (_say or print)(*a)


SYS = (
    "你是情绪标注器。给你若干条记忆事件，每条有 title 和 sum。"
    "请为每条事件在六个轴上打整数分，范围 -3 到 +3。\n"
    "六轴定义：\n"
    "  好恶    -3=极厌恶/反感  0=中性  +3=极喜欢/珍视\n"
    "  强弱    -3=被压住/无力  0=平    +3=掌控/主导\n"
    "  松紧    -3=松垮/散漫    0=平    +3=紧绷/警觉\n"
    "  明暗    -3=低落/沮丧    0=平    +3=愉快/明亮\n"
    "  亲疏    -3=疏远/对峙    0=平    +3=亲近/靠得近\n"
    "  自评    -3=自卑/被否定  0=平    +3=自信/被认可\n"
    "判断依据是事件里「我」的感受和反应，不是事件本身的好坏。"
    "平淡的技术讨论通常是全 0 或者接近全 0，不要为了填满而编造情绪。\n"
    "只输出 JSON，格式：{\"scores\":[{\"i\":序号,\"v\":[6个整数]},...]}\n"
    "**校准要求（很重要）**：不要所有条目都往正数上靠。"
    "被指摘、被否定、被叫停、发现是自己的错、被当成工具、话题被岔开——这些应该是负数。"
    "一批 20 条里，你至少要给出若干条负分；一个负分都没有说明打分失效了。"
    "六个轴也不要同向齐涨齐落：一件事可以「好恶为负但自评为正」（被批了但学到了），"
    "也可以「明暗为正但松紧为负」（开心但很放松）。\n"
    "不要输出任何其它内容。"
)


def _client():
    conf = list(yaml.safe_load_all(io.open(os.path.join(HERE, "config.yaml"), encoding="utf-8")))
    core = conf[0]["core"]
    import openai
    return openai.OpenAI(api_key=core["key"], base_url=core["url"]), core["model"]


def _payload(batch):
    lines = []
    for i, nd in enumerate(batch):
        sum_ = (nd.get("summary") or "").replace("\n", " ")[:240]
        lines.append("[%d] title: %s | sum: %s" % (i, (nd.get("title") or "")[:60], sum_))
    return "\n".join(lines)


def _norm(v):
    if not isinstance(v, (list, tuple)) or len(v) != 6:
        return None
    out = []
    for x in v:
        try:
            x = int(round(float(x)))
        except (TypeError, ValueError):
            return None
        out.append(max(-3, min(3, x)))
    return out


def score_batch(client, model, batch, retry=2):
    msgs = [{"role": "system", "content": SYS},
            {"role": "user", "content": _payload(batch)}]
    for k in range(retry + 1):
        try:
            res = client.chat.completions.create(
                messages=msgs, model=model, stream=False, temperature=0.2,
                response_format={"type": "json_object"})
            obj = json.loads(res.choices[0].message.content)
            got = {}
            for item in obj.get("scores", []):
                i = item.get("i")
                v = _norm(item.get("v"))
                if isinstance(i, int) and 0 <= i < len(batch) and v is not None:
                    got[i] = v
            if len(got) == len(batch):
                return [got[i] for i in range(len(batch))]
            msgs.append({"role": "assistant", "content": res.choices[0].message.content})
            msgs.append({"role": "user",
                         "content": "上面缺少 %d 条的分数，请补齐全部 %d 条，仍然只输出 JSON。"
                                    % (len(batch) - len(got), len(batch))})
        except Exception as e:
            if k == retry:
                raise
            time.sleep(1.5 * (k + 1))
    return None


def load_nodes(store):
    return json.load(io.open(os.path.join(store, "nodes.json"), encoding="utf-8"))


def load_emos(store):
    p = os.path.join(store, "emos.json")
    if os.path.exists(p):
        return json.load(io.open(p, encoding="utf-8"))
    return {}


def cmd_sample(a):
    client, model = _client()
    nodes = load_nodes(a.store)
    n = min(a.n, len(nodes))
    batch = nodes[:n]
    out = score_batch(client, model, batch) or []
    for nd, v in zip(batch, out):
        say("%s  %-40s  %s   (%s)" % (
            nd["date"], nd["title"][:38],
            " ".join("%+d" % x for x in v),
            " ".join("%s%+d" % (AXES[k], v[k]) for k in range(6))))


def fill_store(store, step=20, log=None, nodes=None):
    sayf = log or (lambda *a: None)
    client, model = _client()
    if nodes is None:
        nodes = load_nodes(store)
    emos = load_emos(store)
    todo = [(i, nd) for i, nd in enumerate(nodes) if nd["addr"] not in emos]
    if not todo:
        return 0, 0
    done, failed = 0, 0
    for s0 in range(0, len(todo), step):
        chunk = todo[s0:s0 + step]
        batch = [nd for _, nd in chunk]
        try:
            out = score_batch(client, model, batch)
        except Exception as e:
            sayf("  emo 批次 %d 失败: %s: %s" % (s0, type(e).__name__, e))
            failed += len(chunk)
            continue
        if out is None:
            sayf("  emo 批次 %d 返回不完整, 跳过" % s0)
            failed += len(chunk)
            continue
        for (i, nd), v in zip(chunk, out):
            emos[nd["addr"]] = v
        done += len(chunk)
        with io.open(os.path.join(store, "emos.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(emos, f, ensure_ascii=False)
        sayf("  emo 进度 %d/%d" % (done + failed, len(todo)))
    return done, failed


def cmd_fill(a):
    client, model = _client()
    nodes = load_nodes(a.store)
    emos = load_emos(a.store)
    todo = [(i, nd) for i, nd in enumerate(nodes) if nd["addr"] not in emos]
    say("待打分 %d 条（已有 %d 条）  每批 %d" % (len(todo), len(emos), a.step))
    t0 = time.time()
    done = 0
    for s in range(0, len(todo), a.step):
        chunk = todo[s:s + a.step]
        batch = [nd for _, nd in chunk]
        out = score_batch(client, model, batch)
        if out is None:
            say("批次 %d 失败，跳过" % s)
            continue
        for (i, nd), v in zip(chunk, out):
            emos[nd["addr"]] = v
        done += len(chunk)
        p = os.path.join(a.store, "emos.json")
        with io.open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(emos, f, ensure_ascii=False)
        say("  进度 %d/%d  已用 %.1fs" % (done, len(todo), time.time() - t0))
    say("完成: %d 条, 耗时 %.1fs" % (done, time.time() - t0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sample", "fill", "stats"])
    ap.add_argument("--store", default=DEF_MAIN)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--step", type=int, default=20)
    a = ap.parse_args()

    if a.cmd == "sample":
        cmd_sample(a)
    elif a.cmd == "fill":
        cmd_fill(a)
    else:
        emos = load_emos(a.store)
        nodes = load_nodes(a.store)
        say("已打分 %d / %d" % (len(emos), len(nodes)))
        if emos:
            import statistics
            for k in range(6):
                col = [v[k] for v in emos.values()]
                say("  %-8s min %+d  p25 %+d  p50 %+d  p75 %+d  max %+d   非零 %.0f%%" % (
                    AXES[k], min(col),
                    int(statistics.quantiles(col, n=4)[0]), int(statistics.median(col)),
                    int(statistics.quantiles(col, n=4)[2]), max(col),
                    100.0 * sum(1 for x in col if x != 0) / len(col)))


if __name__ == "__main__":
    main()
