from __future__ import annotations

import importlib.util
import json
from datetime import datetime
from pathlib import Path

import pytest


SKILL_DIR = Path(__file__).parents[1] / "skills" / "okki-inbox-triage-and-research"


def _load_contract_module():
    module_path = SKILL_DIR / "scripts" / "run_contract.py"
    spec = importlib.util.spec_from_file_location("okki_skill_run_contract", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_skill_has_shareable_structure() -> None:
    required = {
        "SKILL.md",
        "agents/openai.yaml",
        "references/business-rules.md",
        "references/browser-workflow.md",
        "references/data-contract.md",
        "assets/customer-report-template.html",
        "scripts/run_contract.py",
        "scripts/validate_run.py",
        "scripts/build_customer_report.py",
    }
    assert required <= {
        str(path.relative_to(SKILL_DIR)).replace("\\", "/")
        for path in SKILL_DIR.rglob("*")
        if path.is_file()
    }


def test_browser_contract_allows_guarded_computer_use_fallback() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    browser_contract = (SKILL_DIR / "references" / "browser-workflow.md").read_text(
        encoding="utf-8"
    )
    assert "computer-use:computer-use" in skill
    assert "Chrome页面结构" in browser_contract
    assert "Computer Use" in browser_contract
    assert "至少0.5秒" in browser_contract
    assert "邮件 ID" in browser_contract


def test_freeze_requires_two_identical_complete_snapshots() -> None:
    contract = _load_contract_module()
    first = [
        {"mail_id": "1", "received_at": "2026-08-11T08:00:00+08:00"},
        {"mail_id": "2", "received_at": "2026-08-11T07:00:00+08:00"},
    ]
    second = first + [{"mail_id": "3", "received_at": "2026-08-11T08:33:00+08:00"}]
    assert not contract.index_is_stable(first, second)
    assert contract.index_is_stable(second, list(reversed(second)))


def test_window_membership_uses_received_time_not_discovery_time() -> None:
    contract = _load_contract_module()
    start = datetime.fromisoformat("2026-08-11T00:01:00+08:00")
    end = datetime.fromisoformat("2026-08-11T16:37:00+08:00")
    late_discovered = {
        "mail_id": "105690891157507",
        "received_at": "2026-08-11T08:33:00+08:00",
        "discovered_at": "2026-08-11T17:00:00+08:00",
    }
    assert contract.in_frozen_window(late_discovered, start=start, end=end)
    frozen = contract.freeze_index(
        [[{"mail_id": "1", "received_at": "2026-08-11T08:00:00+08:00"}]] * 2
    )
    assert frozen == ("1",)
    assert contract.post_freeze_disposition(late_discovered, frozen) == "ignore_current_run"


def test_reconciliation_separates_primary_duplicate_and_deleted() -> None:
    contract = _load_contract_module()
    result = contract.validate_counts(
        processed=15,
        valid_primary=6,
        duplicate=1,
        grades={"AA": 0, "A": 1, "B": 4, "C": 1},
        deleted={"D": 3, "E": 5, "N": 0},
    )
    assert result["status"] == "pass"
    with pytest.raises(ValueError, match="processed"):
        contract.validate_counts(
            processed=14,
            valid_primary=6,
            duplicate=1,
            grades={"AA": 0, "A": 1, "B": 4, "C": 1},
            deleted={"D": 3, "E": 5, "N": 0},
        )


def test_report_builder_renders_required_audit_fields(tmp_path: Path) -> None:
    script = SKILL_DIR / "scripts" / "build_customer_report.py"
    payload = {
        "mail_id": "mail-1",
        "customer_name": "Example Buyer",
        "company_name": "Example Industrial Co.",
        "grade": "B",
        "country": "Brazil",
        "products": ["Crusher"],
        "email_body": "Please quote one crusher.",
        "research_summary": "Public evidence supports an operating company.",
        "evidence": [{"title": "Official site", "url": "https://example.com"}],
        "risk_notes": ["Confirm purchasing authority."],
    }
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "report.html"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    import subprocess
    import sys

    completed = subprocess.run(
        [sys.executable, str(script), "--input", str(input_path), "--output", str(output_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    rendered = output_path.read_text(encoding="utf-8")
    assert "mail-1" in rendered
    assert "B" in rendered
    assert "https://example.com" in rendered
    assert "Please quote one crusher." in rendered
