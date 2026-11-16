"""Critical path method on an activity-on-node network with FS/SS/FF lags.

forward pass   ES_j = max(0, ES_i + w_ij) over predecessors, where the
               start-to-start weight is w = d_i + lag (FS), lag (SS),
               d_i + lag - d_j (FF)
backward pass  LS_i = min(D - d_i, LS_j - w_ij) over successors
total float    TF = LS - ES; free float = min(project finish - EF, slack on
               every successor relation) with the same weights.
`longest_path_bellman_ford` recomputes ES with a different algorithm
(edge relaxation until no change) and `brute_force_es` enumerates every
path; both are used to cross-check the pass on the real and on random
networks.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import numpy as np

RISK_PESSIMISTIC = {"civil": 1.30, "steel": 1.30, "procurement": 1.40, "external": 1.60, "mep": 1.25,
                    "fitout": 1.20, "commissioning": 1.30, "none": 1.0}
OPTIMISTIC = 0.85


@dataclass
class Network:
    ids: list[str]
    durations: np.ndarray            # most likely, days
    relations: list[tuple[int, int, str, float]]   # (pred index, succ index, type, lag)
    info: list[dict]

    def index(self, aid: str) -> int:
        return self.ids.index(aid)


def parse_predecessors(text: str) -> list[tuple[str, str, float]]:
    out = []
    for tok in text.split():
        if ":" in tok:
            aid, rel = tok.split(":")
            typ = rel[:2]
            lag = float(rel[2:]) if len(rel) > 2 else 0.0
        else:
            aid, typ, lag = tok, "FS", 0.0
        if typ not in ("FS", "SS", "FF"):
            raise ValueError(f"unknown relation {tok}")
        out.append((aid, typ, lag))
    return out


def load_wbs(path) -> Network:
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    ids = [r["id"] for r in rows]
    rel = []
    for j, r in enumerate(rows):
        for aid, typ, lag in parse_predecessors(r["predecessors"]):
            rel.append((ids.index(aid), j, typ, lag))
    info = [{"id": r["id"], "name": r["name"], "discipline": r["discipline"], "crew": float(r["crew"]),
             "weight": float(r["weight"]), "account": r["account"], "risk": r["risk"],
             "fixed": r["fixed"] == "1"} for r in rows]
    return Network(ids, np.array([float(r["duration"]) for r in rows]), rel, info)


def topo_order(n: int, relations) -> list[int]:
    indeg = [0] * n
    succ: list[list[int]] = [[] for _ in range(n)]
    for i, j, _, _ in relations:
        indeg[j] += 1
        succ[i].append(j)
    order = [k for k in range(n) if indeg[k] == 0]
    out = []
    while order:
        k = order.pop(0)
        out.append(k)
        for j in succ[k]:
            indeg[j] -= 1
            if indeg[j] == 0:
                order.append(j)
    if len(out) != n:
        raise ValueError("network has a cycle")
    return out


def weight(typ: str, lag, d_i, d_j):
    if typ == "FS":
        return d_i + lag
    if typ == "SS":
        return lag + 0.0 * d_i
    if typ == "FF":
        return d_i + lag - d_j
    raise ValueError(typ)


def passes(net: Network, durations=None) -> dict:
    """Forward/backward pass. durations: (A,) or (N, A) array; returns arrays shaped likewise."""
    d = np.asarray(net.durations if durations is None else durations, dtype=float)
    A = len(net.ids)
    order = topo_order(A, net.relations)
    preds: list[list] = [[] for _ in range(A)]
    succs: list[list] = [[] for _ in range(A)]
    for i, j, t, lag in net.relations:
        preds[j].append((i, t, lag))
        succs[i].append((j, t, lag))
    es = np.zeros_like(d)
    for j in order:
        for i, t, lag in preds[j]:
            es[..., j] = np.maximum(es[..., j], es[..., i] + weight(t, lag, d[..., i], d[..., j]))
    ef = es + d
    finish = ef.max(axis=-1)
    ls = np.broadcast_to(finish[..., None], d.shape) - d
    ls = ls.copy()
    for i in reversed(order):
        for j, t, lag in succs[i]:
            ls[..., i] = np.minimum(ls[..., i], ls[..., j] - weight(t, lag, d[..., i], d[..., j]))
    tf = ls - es
    ff = np.broadcast_to(finish[..., None], d.shape) - ef
    ff = ff.copy()
    for i in range(A):
        if succs[i]:
            vals = [es[..., j] - es[..., i] - weight(t, lag, d[..., i], d[..., j]) for j, t, lag in succs[i]]
            # an SS-linked activity can also be limited by the project finish itself
            ff[..., i] = np.minimum(ff[..., i], np.minimum.reduce(vals))
    return {"es": es, "ef": ef, "ls": ls, "lf": ls + d, "tf": tf, "ff": ff, "finish": finish, "order": order}


def critical_path(net: Network, res: dict, tol: float = 1e-6) -> list[str]:
    """Ordered chain of zero-float activities ending at the last finisher; each
    step back follows a driving relation (ES_j = ES_i + w_ij)."""
    tf, es, ef = res["tf"], res["es"], res["ef"]
    dur = ef - es
    crit = {k for k in range(len(net.ids)) if tf[k] <= tol}
    end = max(crit, key=lambda k: (ef[k], -es[k]))
    preds: dict[int, list] = {}
    for i, j, t, lag in net.relations:
        preds.setdefault(j, []).append((i, t, lag))
    chain = [end]
    cur = end
    while True:
        cands = [i for i, t, lag in preds.get(cur, [])
                 if i in crit and abs(es[i] + weight(t, lag, dur[i], dur[cur]) - es[cur]) <= tol]
        if not cands:
            break
        cur = max(cands, key=lambda k: ef[k])
        chain.append(cur)
    return [net.ids[k] for k in reversed(chain)]


def longest_path_bellman_ford(net: Network, durations=None) -> np.ndarray:
    """ES by repeated edge relaxation (independent of the topological pass)."""
    d = np.asarray(net.durations if durations is None else durations, dtype=float)
    es = np.zeros(len(d))
    for _ in range(len(d) + 1):
        changed = False
        for i, j, t, lag in net.relations:
            cand = es[i] + weight(t, lag, d[i], d[j])
            if cand > es[j] + 1e-12:
                es[j] = cand
                changed = True
        if not changed:
            return es
    raise ValueError("positive cycle")


def brute_force_es(net: Network, durations=None) -> tuple[np.ndarray, np.ndarray, float]:
    """Enumerate every path (small networks only): ES, total float, project duration.
    ES_j  = longest path from any start node to j (start edges weigh 0)
    tail_k = longest path from k to the end, including the last activity's duration."""
    d = np.asarray(net.durations if durations is None else durations, dtype=float)
    A = len(d)
    succ: dict[int, list] = {}
    for i, j, t, lag in net.relations:
        succ.setdefault(i, []).append((j, weight(t, lag, d[i], d[j])))

    def paths_from(k):
        yield [k], 0.0
        for j, w in succ.get(k, []):
            for p, length in paths_from(j):
                yield [k] + p, w + length

    es = np.zeros(A)
    tail = np.full(A, -np.inf)
    for k in range(A):
        for p, length in paths_from(k):
            es[p[-1]] = max(es[p[-1]], length)
            tail[k] = max(tail[k], length + d[p[-1]])
    D = float(np.max(es + d))
    return es, (D - tail) - es, D


def three_point(net: Network, scale_durations=None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    m = np.asarray(net.durations if scale_durations is None else scale_durations, dtype=float)
    p = np.array([RISK_PESSIMISTIC[x["risk"]] for x in net.info]) * m
    o = np.where(m > 0, OPTIMISTIC * m, 0.0)
    return o, m, p


def scaled(net: Network, k: float) -> np.ndarray:
    fixed = np.array([x["fixed"] for x in net.info])
    return np.where(fixed, net.durations, net.durations * k)


def calibrate_scale(net: Network, target_days: float, lo: float = 0.3, hi: float = 3.0) -> float:
    """Scale factor on non-fixed durations so the CPM finish equals target_days."""
    f = lambda k: float(passes(net, scaled(net, k))["finish"]) - target_days  # noqa: E731
    if f(lo) > 0 or f(hi) < 0:
        raise ValueError("target outside the reachable range")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def monte_carlo(net: Network, base: np.ndarray, n: int, seed: int) -> dict:
    o, m, p = three_point(net, base)
    rng = np.random.default_rng(seed)
    draws = np.where(p > o, rng.triangular(o, m, np.maximum(p, o + 1e-9), size=(n, len(m))), m)
    res = passes(net, draws)
    fin = res["finish"]
    crit = (res["tf"] <= 1e-6).mean(axis=0)
    return {"n": n, "seed": seed, "p50": float(np.percentile(fin, 50)), "p80": float(np.percentile(fin, 80)),
            "p10": float(np.percentile(fin, 10)), "p90": float(np.percentile(fin, 90)),
            "mean": float(fin.mean()), "finish_samples": fin,
            "criticality_index": {net.ids[k]: float(crit[k]) for k in range(len(m))}}


def resource_histogram(net: Network, es, durations) -> np.ndarray:
    d = np.asarray(durations, dtype=float)
    days = int(np.ceil(float(np.max(np.asarray(es) + d))))
    h = np.zeros(days)
    for k, info in enumerate(net.info):
        if d[k] <= 0 or info["crew"] <= 0:
            continue
        a, b = float(es[k]), float(es[k] + d[k])
        for day in range(int(np.floor(a)), int(np.ceil(b))):
            overlap = min(b, day + 1) - max(a, day)
            if overlap > 0:
                h[day] += info["crew"] * overlap
    return h


__all__ = ["Network", "load_wbs", "passes", "critical_path", "longest_path_bellman_ford", "brute_force_es",
           "three_point", "calibrate_scale", "scaled", "monte_carlo", "resource_histogram"]
