"""test_sync.py —— 证明交付的 Word/图片确实由 Markdown 重新生成（逐字节同源）。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("selftest", ROOT / "tools" / "selftest.py")
S = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(S)


def test_delivered_artifacts_match_regeneration(tmp_path):
    S.regenerate(tmp_path)
    rows = S.compare(tmp_path)
    mismatch = [(rel, a, b) for rel, a, b in rows if a != b]
    assert not mismatch, mismatch
