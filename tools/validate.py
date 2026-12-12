"""validate.py —— 逐条校验语气指南第一章是否满足验收标准 AC1–AC4。

用法：python tools/validate.py [--json evidence/validation.json]
退出码：0 全通过；1 有失败项。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "tone-guide-ch1.md"
DATA = ROOT / "assets" / "spectrum_data.json"
DOCX = ROOT / "docs" / "tone-guide-ch1.docx"
PNG = ROOT / "assets" / "tone-spectrum.png"
SVG = ROOT / "assets" / "tone-spectrum.svg"
TERMS = ROOT / "validation" / "forbidden_terms.txt"

KEYWORDS = ["专业可靠", "善于连接", "务实高效", "真诚温暖"]
AXES = ["正式 ↔ 亲切", "克制 ↔ 热情", "简洁 ↔ 详尽"]
SCENES = ["对外宣传", "会员服务通知", "员工内部沟通", "活动推广", "问题与投诉回应", "AI 助手回答"]

PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# 条件式规则：名称使用法定后缀时，必须同时带显式虚构标记（「示例」前缀或「（虚构…）」）。
LEGAL_SUFFIX = r"(?:股份有限公司|有限责任公司|有限公司|分公司|集团|控股|股份|工作室)"
NAMED_ENTITY = re.compile(rf"[\u4e00-\u9fa5A-Za-z0-9]{{1,20}}{LEGAL_SUFFIX}")
MARK = re.compile(r"（虚构(?:示例)?）")


def unnamed_entities(text: str) -> list[str]:
    bad = []
    for m in NAMED_ENTITY.finditer(text):
        name = m.group(0)
        tail = text[m.end() : m.end() + 6]
        if name.startswith("示例") or "（虚构" in name or tail.startswith("（虚构"):
            continue
        bad.append(name)
    return bad


def section(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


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
    cleaned = []
    for t in out:
        rows = [r for r in t if not all(re.fullmatch(r":?-{3,}:?", c) for c in r)]
        cleaned.append(rows)
    return cleaned


def check_keywords(text: str) -> tuple[list[str], dict]:
    sec = section(text, "## 一、", "## 二、")
    heads = re.findall(r"^### \d+\. (.+)$", sec, re.M)
    errors = []
    if heads != KEYWORDS:
        errors.append(f"关键词标题应为 {KEYWORDS}，实际 {heads}")
    blocks = re.split(r"^### \d+\. .+$", sec, flags=re.M)[1:]
    pairs = 0
    for name, block in zip(heads, blocks):
        rows = tables(block)
        data = rows[0][1:] if rows else []
        if len(data) != 3:
            errors.append(f"{name} 的「是/不是」对照应为 3 组，实际 {len(data)}")
        for row in data:
            if len(row) != 2 or not row[0].startswith("是") or not row[1].startswith("不是"):
                errors.append(f"{name} 存在不合规对照行：{row}")
        pairs += len(data)
    return errors, {"keywords": len(heads), "pairs": pairs}


def load_data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def check_spectrum(text: str) -> tuple[list[str], dict]:
    sec = section(text, "## 二、", "## 三、")
    errors = []
    for axis in AXES:
        if axis not in sec:
            errors.append(f"缺少轴：{axis}")
    rows = tables(sec)[0][1:]
    if len(rows) != 6:
        errors.append(f"场景行应为 6 行，实际 {len(rows)}")
    data = load_data()
    positions = {s["scene"]: s for s in data["scenarios"]}
    for row in rows:
        if len(row) != 5:
            errors.append(f"场景行列数错误：{row}")
            continue
        scene = row[0]
        if scene not in SCENES:
            errors.append(f"未知场景：{scene}")
            continue
        nums = []
        for cell in row[1:4]:
            if not re.fullmatch(r"\d{1,3}", cell):
                errors.append(f"{scene} 轴位置不是 0–100 整数：{cell}")
                nums.append(None)
            else:
                v = int(cell)
                if not 0 <= v <= 100:
                    errors.append(f"{scene} 轴位置越界：{v}")
                nums.append(v)
        if not row[4].startswith("「") or not row[4].endswith("」"):
            errors.append(f"{scene} 缺少示范句")
        saved = positions.get(scene, {}).get("axes", {})
        for axis, v in zip(AXES, nums):
            if v is not None and saved.get(axis) != v:
                errors.append(f"{scene}/{axis} 表格值 {v} 与 spectrum_data.json {saved.get(axis)} 不一致")
    return errors, {"scenes": len(rows), "axes": len(AXES)}


def check_principles(text: str) -> tuple[list[str], dict]:
    sec = section(text, "## 三、", "## 四、")
    items = re.findall(r"^\d+\. \S", sec, re.M)
    errors = []
    if len(items) < 8:
        errors.append(f"写作原则应不少于 8 条，实际 {len(items)}")
    return errors, {"principles": len(items)}


def check_rewrites(text: str) -> tuple[list[str], dict]:
    sec = section(text, "## 四、", "## 五、")
    before = re.findall(r"^\*\*改写前\*\*：", sec, re.M)
    after = re.findall(r"^\*\*改写后\*\*：", sec, re.M)
    groups = re.findall(r"^### \d+\. ", sec, re.M)
    errors = []
    if not (len(before) == len(after) == len(groups) == 10):
        errors.append(f"改写组应各为 10，实际 前{len(before)} 后{len(after)} 组{len(groups)}")
    return errors, {"rewrite_pairs": len(before)}


def load_terms() -> list[str]:
    if not TERMS.exists():
        return []
    return [t.strip() for t in TERMS.read_text(encoding="utf-8").splitlines() if t.strip()]


def check_compliance(text: str, terms: list[str] | None = None) -> tuple[list[str], dict]:
    """AC4：逐类判红，命中项一律并入 errors（不存在只算不报的分支）。"""
    terms = load_terms() if terms is None else terms
    errors: list[str] = []
    phones = PHONE.findall(text)
    emails = EMAIL.findall(text)
    errors.extend(f"出现电话：{p}" for p in phones)
    errors.extend(f"出现邮箱：{e}" for e in emails)
    bad = sorted(set(unnamed_entities(text)))
    errors.extend(f"机构名含法定后缀但无虚构标记：{t}" for t in bad)
    hits = [t for t in terms if t in text]
    errors.extend(f"出现真实品牌词：{t}" for t in hits)
    entities = MARK.findall(text)
    if not entities:
        errors.append("缺少「（虚构）」/「（虚构示例）」标注")
    return errors, {
        "phones": len(phones),
        "emails": len(emails),
        "entities": len(entities),
        "brand_hits": len(hits),
    }


def check_files() -> tuple[list[str], dict]:
    errors = []
    for p in (DOCX, PNG, SVG):
        if not p.exists() or p.stat().st_size < 1024:
            errors.append(f"缺少或过小的产物：{p.relative_to(ROOT)}")
    for p in (DOCX, PNG, SVG):
        if not p.exists():
            continue
    if DOCX.exists():
        from docx import Document

        doc_text = "\n".join(p.text for p in Document(DOCX).paragraphs)
        for kw in KEYWORDS:
            if kw not in doc_text:
                errors.append(f"Word 文档缺少关键词：{kw}")
        if "场景位置表" not in doc_text:
            errors.append("Word 文档缺少场景位置表章节")
    if SVG.exists():
        svg_text = SVG.read_text(encoding="utf-8", errors="ignore")
        for scene in SCENES:
            if scene not in svg_text:
                errors.append(f"光谱图 SVG 缺少场景：{scene}")
    return errors, {
        "docx": DOCX.stat().st_size if DOCX.exists() else 0,
        "png": PNG.stat().st_size if PNG.exists() else 0,
    }


def run() -> dict:
    text = GUIDE.read_text(encoding="utf-8")
    results = {}
    all_errors = []
    for ac, fn in (
        ("AC1", check_keywords),
        ("AC2", check_spectrum),
        ("AC3", check_principles),
        ("AC4", check_compliance),
    ):
        errors, stats = fn(text)
        results[ac] = {"pass": not errors, "errors": errors, **stats}
        all_errors += errors
    errors, stats = check_files()
    results["AC5-files"] = {"pass": not errors, "errors": errors, **stats}
    all_errors += errors
    return {"pass": not all_errors, "errors": all_errors, "results": results}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()
    report = run()
    for name, r in report["results"].items():
        mark = "PASS" if r["pass"] else "FAIL"
        detail = ", ".join(f"{k}={v}" for k, v in r.items() if k not in ("pass", "errors"))
        print(f"{name} {mark} ({detail})")
        for e in r["errors"]:
            print(f"  - {e}")
    print("RESULT", "PASS" if report["pass"] else "FAIL")
    if args.json:
        out = ROOT / args.json
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("report ->", args.json)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
