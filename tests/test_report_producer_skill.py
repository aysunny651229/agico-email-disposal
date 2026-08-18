from __future__ import annotations

import json
import importlib.util
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).parents[1]
SKILL_DIR = ROOT / "skills" / "report-producer"


def _load_builder(path: Path):
    spec = importlib.util.spec_from_file_location(f"builder_{path.parent.parent.name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _payload(mail_id: str, company: str, email: str) -> dict[str, object]:
    return {
        "mail_id": mail_id,
        "customer_name": f"Contact {mail_id}",
        "company_name": company,
        "project_name": "20 t/h grinding line",
        "report_purpose": "外销员用",
        "report_no": f"RPT-{mail_id}",
        "customer_no": "待分配",
        "contact_name": f"Contact {mail_id}",
        "inquiry_date": "2026-08-14",
        "received_at": "2026-08-14T11:30:00+08:00",
        "grade": "B",
        "grade_score": 78,
        "country": "Brazil",
        "products": ["Grinding line"],
        "email_body": f"Message: Please reply to {email} about the grinding line.",
        "email_translation_cn": "留言：请提供粉磨生产线方案和报价。",
        "demand_summary": "客户需要一条20吨/小时粉磨生产线。",
        "demand_points": ["确认原料", "确认成品细度", "确认电源条件"],
        "demand_keywords": ["20 t/h", "粉磨生产线", "报价"],
        "ai_reply_suggestion": "先确认原料、成品细度和电源，再提交针对性方案。",
        "customer_questions": [
            "原料种类、含水率和进料粒度分别是多少？",
            "目标产能和成品细度要求是什么？",
            "项目所在地的电源、燃料及环保条件如何？",
            "预计供货范围和计划投产时间是什么？",
        ],
        "research_summary": "公开资料支持其为真实经营企业。",
        "company_positioning": (
            "低碳水泥和碳矿化工艺的开发、制造、项目合作与知识产权许可。"
            "运营加州Redding小型商业化ReCarb工厂。"
        ),
        "company_profile": {
            "full_name": company,
            "short_name": company.split()[0],
            "country": "Brazil",
            "location": "Sao Paulo",
            "legal_form": "Limited company",
            "registration_label": "Registration No.",
            "registration_no": f"REG-{mail_id}",
            "tax_no": "待确认",
            "registered_industry": "Industrial manufacturing",
            "email": email,
            "website_url": "https://example.com",
            "website_label": "Official site",
        },
        "business_scope": ["Industrial equipment", "Grinding systems"],
        "operating_evidence": ["Official website shows ongoing industrial operations."],
        "management_team": ["Public management information is limited."],
        "regional_value": ["Suitable for regional industrial-project follow-up."],
        "cooperation_recommendation": ["Prioritize technical clarification."],
        "evidence": [
            {
                "title": "Official site",
                "url": "https://example.com",
                "claim": "The company publicly describes industrial operations.",
                "accessed_at": "2026-08-14",
                "reliability": "high",
            }
        ],
        "risk_notes": ["Confirm purchasing authority."],
        "follow_up": ["Confirm target capacity."],
    }


def _run_producer(input_path: Path, output_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(SKILL_DIR / "scripts" / "produce_reports.py"),
            "--input",
            str(input_path),
            "--output-dir",
            str(output_dir),
            "--run-id",
            "test-run",
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_report_producer_builds_audited_dual_audience_package(tmp_path: Path) -> None:
    input_path = tmp_path / "customers.json"
    input_path.write_text(
        json.dumps(
            {
                "customers": [
                    _payload("mail-1", "Example Materials Limited", "buyer1@example.com"),
                    _payload("mail-2", "Second Industrial Limited", "buyer2@example.com"),
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    output_dir = tmp_path / "reports"

    completed = _run_producer(input_path, output_dir)

    assert completed.returncode == 0, completed.stderr
    manifest_path = output_dir / "report_package_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["run_id"] == "test-run"
    assert manifest["customer_count"] == 2
    assert manifest["source_order"] == ["mail-1", "mail-2"]
    assert manifest["status"] == "validated"

    sales_files = [output_dir / item["sales_pdf"] for item in manifest["customers"]]
    supply_files = [output_dir / item["supply_chain_pdf"] for item in manifest["customers"]]
    assert all(path.is_file() for path in sales_files + supply_files)

    sales_merged = output_dir / manifest["merged"]["sales_pdf"]
    supply_merged = output_dir / manifest["merged"]["supply_chain_pdf"]
    assert len(PdfReader(sales_merged).pages) == sum(
        len(PdfReader(path).pages) for path in sales_files
    )
    assert len(PdfReader(supply_merged).pages) == sum(
        len(PdfReader(path).pages) for path in supply_files
    )

    sales_text = "\n".join(
        page.extract_text() or "" for path in sales_files for page in PdfReader(path).pages
    )
    supply_text = "\n".join(
        page.extract_text() or "" for path in supply_files for page in PdfReader(path).pages
    )
    for secret in (
        "buyer1@example.com",
        "buyer2@example.com",
        "Contact mail-1",
        "Contact mail-2",
        "Example Materials Limited",
        "Second Industrial Limited",
    ):
        assert secret not in supply_text
    assert "buyer1@example.com" not in sales_text
    assert "buyer2@example.com" not in sales_text
    assert "Example Materials Limited" in sales_text
    assert "Second Industrial Limited" in sales_text

    first_sales_pages = [page.extract_text() or "" for page in PdfReader(sales_files[0]).pages]
    assert "需询问客户的问题" in first_sales_pages[0]
    assert "销售寄语" in first_sales_pages[0]
    assert "公司背景调查" in first_sales_pages[1]

    validation = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(SKILL_DIR / "scripts" / "validate_report_package.py"),
            "--input",
            str(input_path),
            "--manifest",
            str(manifest_path),
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert validation.returncode == 0, validation.stderr
    assert "REPORT_PACKAGE_VALID=PASS" in validation.stdout


def test_report_producer_rejects_duplicate_mail_ids(tmp_path: Path) -> None:
    input_path = tmp_path / "duplicates.json"
    input_path.write_text(
        json.dumps(
            {
                "customers": [
                    _payload("same-id", "First Company", "one@example.com"),
                    _payload("same-id", "Second Company", "two@example.com"),
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    completed = _run_producer(input_path, tmp_path / "reports")

    assert completed.returncode != 0
    assert "duplicate mail_id" in completed.stderr


def test_report_producer_skill_passes_official_validation() -> None:
    validator = (
        Path.home()
        / ".codex"
        / "skills"
        / ".system"
        / "skill-creator"
        / "scripts"
        / "quick_validate.py"
    )
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", str(validator), str(SKILL_DIR)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert "Skill is valid!" in completed.stdout


def test_semantic_line_breaks_keep_complete_phrases() -> None:
    sample = (
        "低碳水泥和碳矿化工艺的开发、制造、项目合作与知识产权许可。"
        "运营加州Redding小型商业化ReCarb工厂。"
    )
    expected = [
        "低碳水泥和碳矿化工艺的开发、制造、",
        "项目合作与知识产权许可。",
        "运营加州Redding小型商业化ReCarb工厂。",
    ]
    builders = [
        SKILL_DIR / "scripts" / "build_customer_report_pdf.py",
        ROOT
        / "skills"
        / "okki-inbox-triage-and-research"
        / "scripts"
        / "build_customer_report_pdf.py",
    ]

    for path in builders:
        builder = _load_builder(path)
        assert builder._core_lines(sample, max_lines=4, max_width=52) == expected
        assert builder._wrap_display_width("项目合作与知识产权许可", 10) == [
            "项目合作与知识产权许可"
        ]


def test_follow_up_section_includes_professional_customer_questions() -> None:
    payload = _payload("mail-questions", "Example Industrial Limited", "buyer@example.com")
    expected_questions = payload["customer_questions"]
    builders = [
        SKILL_DIR / "scripts" / "build_customer_report_pdf.py",
        ROOT
        / "skills"
        / "okki-inbox-triage-and-research"
        / "scripts"
        / "build_customer_report_pdf.py",
    ]

    for path in builders:
        builder = _load_builder(path)
        follow_up = builder._follow_up_reply(payload)
        assert "需询问客户的问题：" in follow_up
        for index, question in enumerate(expected_questions, start=1):
            assert f"{index}. {question}" in follow_up
