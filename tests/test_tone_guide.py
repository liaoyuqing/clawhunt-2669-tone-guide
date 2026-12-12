"""test_tone_guide.py —— 验收标准回归测试与反向对照。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("validate", ROOT / "tools" / "validate.py")
V = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(V)

TEXT = V.GUIDE.read_text(encoding="utf-8")


def test_ac1_four_keywords_three_pairs_each():
    errors, stats = V.check_keywords(TEXT)
    assert errors == []
    assert stats == {"keywords": 4, "pairs": 12}


def test_ac2_spectrum_three_axes_six_scenes():
    errors, stats = V.check_spectrum(TEXT)
    assert errors == []
    assert stats == {"scenes": 6, "axes": 3}


def test_ac3_principles_and_ten_rewrites():
    errors, stats = V.check_principles(TEXT)
    assert errors == []
    assert stats["principles"] >= 8
    errors, stats = V.check_rewrites(TEXT)
    assert errors == []
    assert stats == {"rewrite_pairs": 10}


def test_ac4_no_real_brand_phone_email():
    errors, stats = V.check_compliance(TEXT)
    assert errors == []
    assert stats["phones"] == 0 and stats["emails"] == 0 and stats["brand_hits"] == 0
    assert stats["entities"] >= 3


def test_full_report_passes():
    report = V.run()
    assert report["pass"] is True, report["errors"]


def test_reverse_control_missing_rewrite_detected():
    before = "**改写前**：「亲，您的资料我们收到啦，后续会有专人处理的哦~」"
    after = "**改写后**：「您的入驻资料已收到，初审结果将在 3 个工作日内发送到您预留的邮箱。」"
    broken = TEXT.replace(before + "\n\n" + after + "\n\n", "")
    errors, _ = V.check_rewrites(broken)
    assert errors, "删除一组改写后校验器必须报错"


def test_reverse_control_phone_detected():
    errors, stats = V.check_compliance(TEXT + "\n联系电话 13800138000\n")
    assert stats["phones"] == 1 and errors


def test_reverse_control_brand_detected():
    term = V.TERMS.read_text(encoding="utf-8").split()[0]
    errors, stats = V.check_compliance(TEXT + f"\n对标{term}的做法\n")
    assert stats["brand_hits"] == 1 and errors


FICTIONAL_NAMES = (
    "示例星海科技有限公司（虚构）",
    "星海（虚构示例）",
    "示例云帆科技有限公司（虚构）",
    "云帆（虚构示例）",
    "示例青禾咨询有限公司（虚构）",
    "星海文化（虚构示例）",
    "示例远山实业有限公司（虚构）",
    "川行传媒（虚构示例）",
    "示例北辰科技有限公司（虚构）",
    "白鹭文化（虚构示例）",
)

LEGAL_FORM_NAMES = (
    "某某科技有限公司",
    "某某集团",
    "星海科技有限公司",
    "星辰大海实业有限公司",
    "华信数据股份有限公司",
    "恒通文化有限责任公司",
)


@pytest.mark.parametrize("name", FICTIONAL_NAMES)
def test_fictional_names_pass(name):
    errors, stats = V.check_compliance(TEXT + f"\n团队隶属于{name}。\n")
    assert errors == [], errors
    assert stats["entities"] >= 1


@pytest.mark.parametrize("name", LEGAL_FORM_NAMES)
def test_legal_form_names_fail(name):
    errors, _ = V.check_compliance(TEXT + f"\n合作方为{name}。\n")
    assert any("法定后缀" in e for e in errors), errors


def test_artifacts_exist():
    errors, stats = V.check_files()
    assert errors == []
    assert stats["png"] > 10_000
    assert stats["docx"] > 10_000
