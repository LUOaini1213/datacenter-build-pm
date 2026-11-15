"""Deterministic JSON output: numpy types converted, floats rounded to 6 dp."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np


def clean(obj, ndigits: int = 6):
    if isinstance(obj, dict):
        return {str(k): clean(v, ndigits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v, ndigits) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        x = float(obj)
        if math.isnan(x) or math.isinf(x):
            return None
        r = round(x, ndigits)
        return 0.0 if r == 0 else r
    if isinstance(obj, np.ndarray):
        return clean(obj.tolist(), ndigits)
    return obj


def dump_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(clean(obj), indent=1, ensure_ascii=False) + "\n")


def write_text(path, text: str) -> None:
    """Write text with LF line endings on every platform."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
