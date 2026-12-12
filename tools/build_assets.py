"""build_assets.py —— 从 Markdown 单一事实源生成语气光谱图（SVG/PNG）与 Word 文档。

用法：python tools/build_assets.py
产物：assets/spectrum_data.json、assets/tone-spectrum.svg、assets/tone-spectrum.png、
      docs/tone-guide-ch1.docx
"""

from __future__ import annotations

import argparse
import io
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.shared import Pt

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "tone-guide-ch1.md"
AXES = ["正式 ↔ 亲切", "克制 ↔ 热情", "简洁 ↔ 详尽"]


def tables(block: str) -> list[list[list[str]]]:
    out, cur = [], []
    for line in block.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cur.append([c.strip() for c in s.strip("|").split("|")])
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [[r for r in t if not all(re.fullmatch(r":?-{3,}:?", c) for c in r)] for t in out]


def read_spectrum(text: str) -> list[dict]:
    sec = text[text.index("## 二、") : text.index("## 三、")]
    rows = tables(sec)[0][1:]
    data = []
    for row in rows:
        data.append(
            {
                "scene": row[0],
                "axes": {AXES[0]: int(row[1]), AXES[1]: int(row[2]), AXES[2]: int(row[3])},
                "example": row[4],
            }
        )
    return data


def draw_chart(data: list[dict], out_root: Path) -> None:
    matplotlib.rcParams["font.family"] = ["Microsoft YaHei", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["svg.fonttype"] = "none"
    scenes = [d["scene"] for d in data]
    ys = list(range(len(scenes)))[::-1]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.4), sharey=True)
    colors = ["#1f6feb", "#d29922", "#2da44e"]
    for i, (ax, axis_name) in enumerate(zip(axes, AXES)):
        vals = [d["axes"][axis_name] for d in data]
        ax.scatter(vals, ys, s=110, color=colors[i], zorder=3, edgecolor="white", linewidth=0.8)
        for v, y in zip(vals, ys):
            ax.annotate(str(v), (v, y), textcoords="offset points", xytext=(0, 10), ha="center", fontsize=9)
        ax.set_xlim(0, 100)
        ax.set_xticks(range(0, 101, 20))
        ax.grid(axis="x", linestyle=":", alpha=0.55)
        ax.set_title(axis_name, fontsize=12)
        ax.set_xlabel("0 = 左端    100 = 右端", fontsize=9)
        ax.set_ylim(-0.6, len(scenes) - 0.4)
    axes[0].set_yticks(ys)
    axes[0].set_yticklabels(scenes, fontsize=10)
    fig.suptitle("会员空间平台 · 语气光谱（三条轴，0–100）", fontsize=14)
    fig.text(0.5, 0.01, "数值为校准锚点，同一场景允许 ±15 浮动", ha="center", fontsize=9, color="#555555")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    root = out_root / "assets"
    root.mkdir(parents=True, exist_ok=True)
    fig.savefig(root / "tone-spectrum.png", dpi=180)
    svg_path = root / "tone-spectrum.svg"
    fig.savefig(svg_path)
    # 固定 SVG 内嵌的生成时间，保证同一份 Markdown 生成的矢量图逐字节一致。
    svg_text = relabel_svg(svg_path.read_text(encoding="utf-8"))
    svg_path.write_text(svg_text, encoding="utf-8")
    plt.close(fig)


def parse_blocks(text: str) -> list[tuple[str, str]]:
    blocks, table_buf = [], []
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("|") and line.strip().endswith("|"):
            table_buf.append(line.strip())
            continue
        if table_buf:
            blocks.append(("table", "\n".join(table_buf)))
            table_buf = []
        if not line.strip():
            continue
        if line.startswith("# "):
            blocks.append(("h0", line[2:].strip()))
        elif line.startswith("## "):
            blocks.append(("h1", line[3:].strip()))
        elif line.startswith("### "):
            blocks.append(("h2", line[4:].strip()))
        elif line.startswith("> "):
            blocks.append(("quote", line[2:].strip()))
        elif line.startswith("- "):
            blocks.append(("bullet", line[2:].strip()))
        elif re.match(r"^\d+\. ", line):
            blocks.append(("numbered", re.sub(r"^\d+\. ", "", line)))
        else:
            blocks.append(("p", line.strip()))
    if table_buf:
        blocks.append(("table", "\n".join(table_buf)))
    return blocks


def add_runs(par, text: str) -> None:
    for part in re.split(r"(\*\*[^*]+\*\*)", text):
        if part.startswith("**") and part.endswith("**"):
            run = par.add_run(part[2:-2])
            run.bold = True
        elif part:
            par.add_run(part)


def relabel_svg(svg: str) -> str:
    """固定 SVG 的生成时间与随机 clipPath id，让同一份 Markdown 生成的矢量图逐字节一致。"""
    svg = re.sub(r"<dc:date>[^<]*</dc:date>", "<dc:date>2020-01-01T00:00:00</dc:date>", svg)
    return re.sub(r"\b([mp])[0-9a-f]{10}\b", r"\g<1>0f0f0f0f0", svg)


def normalize_docx(path: Path) -> None:
    """固定 zip 条目时间戳与顺序，让同一份 Markdown 生成逐字节相同的 docx。"""
    src = zipfile.ZipFile(io.BytesIO(path.read_bytes()))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            dst.writestr(info, src.read(name))
    path.write_bytes(buf.getvalue())


def build_docx(text: str, out_root: Path) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(10.5)
    core = doc.core_properties
    core.created = datetime(2020, 1, 1)
    core.modified = datetime(2020, 1, 1)
    core.last_modified_by = ""
    core.revision = 1
    for kind, payload in parse_blocks(text):
        if kind == "h0":
            doc.add_heading(payload, level=0)
        elif kind == "h1":
            doc.add_heading(payload, level=1)
        elif kind == "h2":
            doc.add_heading(payload, level=2)
        elif kind == "quote":
            par = doc.add_paragraph()
            run = par.add_run(payload)
            run.italic = True
        elif kind == "bullet":
            add_runs(doc.add_paragraph(style="List Bullet"), payload)
        elif kind == "numbered":
            add_runs(doc.add_paragraph(style="List Number"), payload)
        elif kind == "table":
            rows = tables(payload)[0]
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, cell in enumerate(row):
                    table.cell(r, c).text = cell
        else:
            add_runs(doc.add_paragraph(), payload)
    target = out_root / "docs" / "tone-guide-ch1.docx"
    target.parent.mkdir(parents=True, exist_ok=True)
    doc.save(target)
    normalize_docx(target)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT), help="产物输出根目录（默认仓库根）")
    args = ap.parse_args(argv)
    out_root = Path(args.out).resolve()
    text = GUIDE.read_text(encoding="utf-8")
    data = read_spectrum(text)
    if len(data) != 6:
        raise SystemExit(f"场景应为 6 个，实际 {len(data)}")
    (out_root / "assets").mkdir(parents=True, exist_ok=True)
    (out_root / "assets" / "spectrum_data.json").write_text(
        json.dumps({"axes": AXES, "scenarios": data}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    draw_chart(data, out_root)
    build_docx(text, out_root)
    for name in (
        "assets/spectrum_data.json",
        "assets/tone-spectrum.svg",
        "assets/tone-spectrum.png",
        "docs/tone-guide-ch1.docx",
    ):
        p = out_root / name
        print(f"{name} {p.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
