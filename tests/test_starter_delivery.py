"""Guard the public demo, the agent contract and the files included in the offline kit."""

import json
import re
from pathlib import Path

import pytest

from scripts.package_starter import public_sample

ROOT = Path(__file__).resolve().parents[1]


def test_only_the_unmodified_demo_inputs_can_ship(tmp_path):
    for name in ("config.json", "orders.json"):
        original = ROOT / "starter" / name
        clean = public_sample(original)
        assert json.loads(clean) == json.loads(original.read_bytes())
        changed = tmp_path / name
        changed.write_text('{"customer":"never ship this"}', encoding="utf-8")
        with pytest.raises(ValueError):
            public_sample(changed)


def test_offline_page_examples_match_the_frozen_report():
    page = (ROOT / "starter/index.html").read_text(encoding="utf-8")
    block = re.search(r'<script id="scenarios" type="application/json">(.*?)</script>', page, re.S)
    assert block and not re.search(r"<(script|img|iframe)[^>]+\bsrc=", page)
    cases = json.loads(block.group(1))
    report = json.loads((ROOT / "docs/testing/v0.6/replay.json").read_bytes())
    assert set(cases) == {"Q196", "Q503", "Q112"}
    for key, example in cases.items():
        before, after = [r for r in report["rows"] if r["order"] == key]
        assert before["role"] in example["people"]
        assert before["decision"]["action"] == example["before"]
        assert before["decision"]["source"] in example["old"]
        if after["status"] == "blocked":
            assert example["after"] == "暂停办理"
        else:
            assert after["decision"]["action"] == example["after"]
            assert after["decision"]["source"] in example["current"]


def test_double_click_report_saves_the_comparison_and_explains_the_control(tmp_path, monkeypatch):
    from starter import demo

    def sample(target):
        target.mkdir()
        return json.loads((ROOT / "docs/testing/v0.6/replay.json").read_bytes())

    monkeypatch.setattr(demo, "replay", sample)
    result = demo.replay_demo(tmp_path)
    summary = demo.describe(result)
    assert "漏掉 4" in summary and "规则表" in summary and "AGL" in summary
    assert "16" in summary and "接单" in summary
    saved = tmp_path.parent / result["comparison"]
    assert saved.is_relative_to(tmp_path / ".agl")
    assert json.loads(saved.read_bytes()) == result["recheck"]
