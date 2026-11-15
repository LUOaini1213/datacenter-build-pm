"""Small directed graphs for the one-line power diagram and the cooling
topology, and a single-point-of-failure (SPOF) search.

A load is supplied when it is reachable from any live source.  A node is a
SPOF when removing it leaves at least one load unsupplied in at least one
operating state (state = which sources are live).
"""
from __future__ import annotations

from collections import deque


def reachable(edges: list[tuple[str, str]], sources: set[str], removed: frozenset = frozenset()) -> set[str]:
    adj: dict[str, list[str]] = {}
    for a, b in edges:
        adj.setdefault(a, []).append(b)
    seen = {s for s in sources if s not in removed}
    q = deque(seen)
    while q:
        n = q.popleft()
        for m in adj.get(n, []):
            if m not in removed and m not in seen:
                seen.add(m)
                q.append(m)
    return seen


def nodes(edges: list[tuple[str, str]]) -> set[str]:
    return {n for e in edges for n in e}


def single_points_of_failure(edges, states: dict[str, set[str]], loads: set[str]) -> dict[str, list[str]]:
    """{node: [states in which its loss disconnects a load]} for every SPOF."""
    out: dict[str, list[str]] = {}
    for n in sorted(nodes(edges) - set(loads)):
        bad = [s for s, src in states.items()
               if not set(loads) <= reachable(edges, src, frozenset({n}))]
        if bad:
            out[n] = bad
    return out


def power_edges(kind: str = "2N", generators: int = 14) -> list[tuple[str, str]]:
    """Simplified one-line diagram. kind '2N' or 'common_lv' (flawed)."""
    e: list[tuple[str, str]] = []
    half = generators // 2
    for i in range(1, generators + 1):
        e.append((f"GEN{i}", "GBUS_A" if i <= half else "GBUS_B"))
    for s in ("A", "B"):
        e += [(f"UTIL_{s}", f"MV_{s}"), (f"GBUS_{s}", f"MV_{s}"), (f"MV_{s}", f"TX_{s}")]
    if kind == "2N":
        for s in ("A", "B"):
            e += [(f"TX_{s}", f"LV_{s}"), (f"LV_{s}", f"UPS_{s}"), (f"UPS_{s}", f"PDU_{s}"),
                  (f"PDU_{s}", "IT_AIR"), (f"PDU_{s}", "IT_LIQ")]
    elif kind == "common_lv":
        for s in ("A", "B"):
            e += [(f"TX_{s}", "LV_COMMON"), ("LV_COMMON", f"UPS_{s}"), (f"UPS_{s}", f"PDU_{s}"),
                  (f"PDU_{s}", "IT_AIR"), (f"PDU_{s}", "IT_LIQ")]
    else:
        raise ValueError(kind)
    return e


def power_states(generators: int = 14) -> dict[str, set[str]]:
    gens = {f"GEN{i}" for i in range(1, generators + 1)}
    return {"utility_available": {"UTIL_A", "UTIL_B"} | gens, "utility_outage": gens}


def cooling_edges(kind: str = "dual", chillers: int = 5, dry_coolers: int = 4, cdus: int = 10):
    e: list[tuple[str, str]] = []
    for i in range(1, chillers + 1):
        e += [(f"CH{i}", "CHW_HDR_A"), (f"CH{i}", "CHW_HDR_B")] if kind == "dual" else [(f"CH{i}", "CHW_HDR")]
    if kind == "dual":
        e += [("CHW_HDR_A", "CRAH_A"), ("CHW_HDR_B", "CRAH_B"), ("CRAH_A", "HALL_AIR"), ("CRAH_B", "HALL_AIR")]
        for i in range(1, dry_coolers + 1):
            e += [(f"DRY{i}", "FW_A"), (f"DRY{i}", "FW_B")]
        for i in range(1, cdus + 1):
            e += [("FW_A", f"CDU{i}"), ("FW_B", f"CDU{i}"), (f"CDU{i}", "TCS_A"), (f"CDU{i}", "TCS_B")]
        e += [("TCS_A", "HALL_LIQ"), ("TCS_B", "HALL_LIQ")]
    elif kind == "single":
        e += [("CHW_HDR", "CRAH_A"), ("CHW_HDR", "CRAH_B"), ("CRAH_A", "HALL_AIR"), ("CRAH_B", "HALL_AIR")]
        for i in range(1, dry_coolers + 1):
            e.append((f"DRY{i}", "FW"))
        for i in range(1, cdus + 1):
            e += [("FW", f"CDU{i}"), (f"CDU{i}", "TCS")]
        e.append(("TCS", "HALL_LIQ"))
    else:
        raise ValueError(kind)
    return e


def cooling_states(chillers: int = 5, dry_coolers: int = 4) -> dict[str, set[str]]:
    src = {f"CH{i}" for i in range(1, chillers + 1)} | {f"DRY{i}" for i in range(1, dry_coolers + 1)}
    return {"normal": src}
