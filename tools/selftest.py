"""selftest.py —— 证明交付产物与 Markdown 同源：重新生成并逐字节比对。"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = [
    "docs/tone-guide-ch1.docx",
    "assets/spectrum_data.json",
    "assets/tone-spectrum.svg",
    "assets/tone-spectrum.png",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def regenerate(out_dir: Path) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_assets.py"), "--out", str(out_dir)],
        check=True,
        cwd=ROOT,
        capture_output=True,
    )


def compare(out_dir: Path) -> list[tuple[str, str, str]]:
    rows = []
    for rel in ARTIFACTS:
        delivered = sha256(ROOT / rel)
        rebuilt = sha256(out_dir / rel)
        rows.append((rel, delivered, rebuilt))
    return rows


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        regenerate(out)
        rows = compare(out)
    ok = True
    for rel, delivered, rebuilt in rows:
        same = delivered == rebuilt
        ok = ok and same
        print(f"{rel} delivered={delivered[:16]} rebuilt={rebuilt[:16]} {'OK' if same else 'MISMATCH'}")
    print("SELFTEST", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
