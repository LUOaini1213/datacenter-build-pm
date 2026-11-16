"""Shared fixtures. The whole suite runs offline: any socket connection fails."""
import json
import socket
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise RuntimeError("network access is not allowed in tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)


@pytest.fixture(scope="session")
def root():
    return ROOT


@pytest.fixture(scope="session")
def results():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "results").glob("*.json"))}


@pytest.fixture(scope="session")
def assumptions():
    return json.loads((ROOT / "config" / "assumptions.json").read_text(encoding="utf-8"))
