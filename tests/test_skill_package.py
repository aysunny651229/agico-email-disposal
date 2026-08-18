from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import pytest
import pdfplumber
from pypdf import PdfReader


SKILL_DIR = Path(__file__).parents[1] / "skills" / "okki-inbox-triage-and-research"


def _load_contract_module():
    module_path = SKILL_DIR / "scripts" / "run_contract.py"
    spec = importlib.util.spec_from_file_location("okki_skill_run_contract", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_redaction_module():
    module_path = SKILL_DIR / "scripts" / "redact_customer_report.py"
    spec = importlib.util.spec_from_file_location("okki_skill_redaction", module_path)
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
        "scripts/run_contract.py",
        "scripts/validate_run.py",
        "scripts/build_customer_report_pdf.py",
        "scripts/merge_customer_reports.py",
        "scripts/redact_customer_report.py",
    }
    files = {
        str(path.relative_to(SKILL_DIR)).replace("\\", "/")
        for path in SKILL_DIR.rglob("*")
        if path.is_file()
    }
    assert required <= files
    assert not any(path.endswith((".html", "build_customer_report.py")) for path in files)


def test_operational_skill_disables_computer_use_and_planned_pauses() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    browser_contract = (SKILL_DIR / "references" / "browser-workflow.md").read_text(
        encoding="utf-8"
    )
    assert "computer-use:computer-use" not in skill
    assert "Chrome页面结构" in browser_contract
    assert "Computer Use" not in browser_contract
    assert "Pause after Stage 2" not in skill
    assert "不中途暂停" in skill
    assert "至少0.5秒" in browser_contract
    assert "邮件 ID" in browser_contract


def test_new_label_creation_auto_applies_without_second_toggle() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    browser_contract = (SKILL_DIR / "references" / "browser-workflow.md").read_text(
        encoding="utf-8"
    )
    combined = skill + "\n" + browser_contract

    assert "新建成功即自动应用到当前邮件" in combined
    assert "不得再次点击同名标签" in combined
    assert "重复点击会取消标签" in combined
    assert "新建后核验当前邮件 ID 和标签可见" in combined


def test_customer_grade_labels_are_one_to_one_including_aa() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    rules = (SKILL_DIR / "references" / "business-rules.md").read_text(encoding="utf-8")
    combined = skill + "\n" + rules

    assert "AA → AA类客户" in combined
    assert "A → A类客户" in combined
    assert "B → B类客户" in combined
    assert "C → C类客户" in combined
    assert "AA/A → A类客户" not in combined
    assert "map AA and A to OKKI label `A类客户`" not in combined


def test_grading_starts_after_validity_and_uses_aa_override_then_c_fallback() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    rules = (SKILL_DIR / "references" / "business-rules.md").read_text(encoding="utf-8")
    combined = skill + "\n" + rules

    assert "只有有效客户进入 AA/A/B/C 分级" in combined
    assert "真实水泥厂或石灰厂相关的有效客户直接评为 `AA`" in combined
    assert "无其他条件，即使邮件内容不完整" in combined
    assert "其余未满足 AA/A/B 标准的有效客户统一评为 `C`" in combined
    assert "C1 是介于垃圾邮件和非垃圾邮件之间的待核验邮件" in combined
    assert "C1 不进入 AA/A/B/C 客户价值分级" in combined
    assert "C1类待核验" in combined


def test_core_business_grades_follow_leadership_hard_thresholds() -> None:
    rules = (SKILL_DIR / "references" / "business-rules.md").read_text(encoding="utf-8")

    assert "员工人数不少于 50 人，或年销售收入不少于 2,000 万美元" in rules
    assert "员工人数不少于 10 人，或年销售收入为 500 万至 2,000 万美元" in rules
    assert "水泥、混凝土、骨料、钢铁、钙镁产业链" in rules
    assert "GCC、PCC、CCM、DBM" in rules
    assert "工程公司、中间商、贸易商、代理、服务商或泛泛合作需求不得评为核心主业 A/B" in rules


def test_non_core_business_has_separate_a_and_b_scopes_and_thresholds() -> None:
    rules = (SKILL_DIR / "references" / "business-rules.md").read_text(encoding="utf-8")

    assert "员工人数不少于 30 人，或年销售收入不少于 1,000 万美元" in rules
    assert "员工人数不少于 10 人，或年销售收入不少于 300 万美元" in rules
    assert "非核心主业 A 范围" in rules
    assert "石膏板、加气砖（AAC）" in rules
    assert "非核心主业 B 范围" in rules
    assert "制造商、工程公司、中间商、贸易商、代理或服务商均可参与非核心主业 A/B 评级" in rules
    assert "泛泛合作需求不得评为非核心主业 A 或 B" in rules


def test_legacy_score_no_longer_determines_customer_grade() -> None:
    rules = (SKILL_DIR / "references" / "business-rules.md").read_text(encoding="utf-8")

    assert "100 分综合权重不决定 AA/A/B/C 等级" in rules
    assert "demand authenticity 25" not in rules


def test_research_parallelism_preserves_per_customer_depth() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    rules = (SKILL_DIR / "references" / "business-rules.md").read_text(encoding="utf-8")
    combined = skill + "\n" + rules
    assert "最多三个" in combined or "最多 3 个" in combined
    assert "每个客户" in combined
    assert "不得降低" in combined
    assert "质量门" in combined
    assert "分批" in combined or "波次" in combined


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


def test_reconciliation_counts_c1_as_preserved_pending_review() -> None:
    contract = _load_contract_module()
    result = contract.validate_counts(
        processed=16,
        valid_primary=6,
        duplicate=1,
        c1=1,
        grades={"AA": 0, "A": 1, "B": 4, "C": 1},
        deleted={"D": 3, "E": 5, "N": 0},
    )

    assert result["status"] == "pass"
    assert result["c1"] == 1
    assert result["deleted"] == 8


def _report_payload(mail_id: str, customer_name: str) -> dict[str, object]:
    return {
        "mail_id": mail_id,
        "customer_name": customer_name,
        "company_name": "Example Industrial Co.",
        "project_name": "20 t/h grinding line",
        "report_purpose": "外销员用",
        "report_no": "RPT-20260812-001",
        "customer_no": "待分配",
        "contact_name": customer_name,
        "inquiry_date": "2026-08-12",
        "received_at": "2026-08-12T08:15:00+08:00",
        "grade": "B",
        "grade_score": 76,
        "country": "Brazil",
        "products": ["Grinding line"],
        "email_body": "Please quote one grinding line.",
        "email_translation_cn": "请为一条粉磨生产线报价。",
        "research_summary": "Public evidence supports an operating company.",
        "company_profile": {
            "full_name": "Example Industrial Co.",
            "short_name": "Example Industrial",
            "country": "Brazil",
            "location": "Sao Paulo",
            "legal_form": "Limited company",
            "registration_label": "Registration No.",
            "registration_no": "123456",
            "tax_no": "待确认",
            "registered_industry": "Industrial manufacturing",
            "email": "buyer@example.com",
            "website_url": "https://example.com",
            "website_label": "Official site",
        },
        "evidence": [
            {
                "title": "Official site",
                "url": "https://example.com",
                "claim": "The company publicly describes industrial operations.",
                "accessed_at": "2026-08-12",
                "reliability": "high",
            }
        ],
        "risk_notes": ["Confirm purchasing authority."],
        "follow_up": ["Confirm target capacity."],
    }


def test_supply_chain_payload_is_fully_redacted() -> None:
    redaction = _load_redaction_module()
    payload = _report_payload("mail-1", "Alex Example")
    payload["company_name"] = "Example Materials Systems Limited"
    payload["email_body"] = (
        "Alex Example of Example Materials Systems Limited, buyer@example.com, "
        "+1 212 704 6500, https://example.com, Sao Paulo, registration 123456."
    )
    payload["email_translation_cn"] = payload["email_body"]
    payload["research_summary"] = "Example Materials Systems Limited is verified."
    payload["company_profile"]["full_name"] = "Example Materials Systems Limited"
    payload["company_profile"]["location"] = "Sao Paulo"
    redacted, forbidden = redaction.derive_supply_chain_payload(payload)

    assert redacted["company_name"] == "EMS"
    assert redacted["customer_name"] == "EMS"
    assert not redacted.get("contact_name")
    assert redacted["report_audience"] == "supply_chain"
    assert redacted["report_purpose"] == "供应链版"
    serialized = json.dumps(redacted, ensure_ascii=False)
    assert "已脱敏" not in serialized
    assert '"--"' not in serialized
    profile = redacted["company_profile"]
    for removed_field in (
        "full_name",
        "location",
        "registration_no",
        "registration_extra_no",
        "tax_no",
        "email",
        "website_url",
        "website_label",
    ):
        assert removed_field not in profile
    for secret in (
        "Alex Example",
        "Example Materials Systems Limited",
        "buyer@example.com",
        "+1 212 704 6500",
        "https://example.com",
        "Sao Paulo",
        "123456",
    ):
        assert secret.casefold() not in serialized.casefold()
        assert secret in forbidden
    assert redacted["evidence"][0]["source_type"] == "官方网站"
    assert "url" not in redacted["evidence"][0]
    assert "title" not in redacted["evidence"][0]


def test_supply_chain_pdf_uses_same_layout_without_identity_links(tmp_path: Path) -> None:
    redaction = _load_redaction_module()
    payload = _report_payload("mail-1", "Alex Example")
    payload["company_name"] = "Example Materials Systems Limited"
    payload["company_profile"]["full_name"] = "Example Materials Systems Limited"
    redacted, forbidden = redaction.derive_supply_chain_payload(payload)
    output = tmp_path / "customer_mail-1_supply-chain.pdf"
    _build_pdf(redacted, output)

    reader = PdfReader(output)
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "报告用途：供应链版" in extracted
    assert "已脱敏" not in extracted
    assert "--" not in extracted
    assert "EMS" in extracted
    assert "https://example.com" not in extracted
    extracted_lines = {line.strip() for line in extracted.splitlines()}
    for removed_label in ("联系人", "公司全称", "所在地", "工商注册号", "税号", "邮箱", "网站"):
        assert removed_label not in extracted_lines
    assert "询盘日期" in extracted
    assert "客户代号" in extracted
    assert redaction.validate_redacted_pdf(output, forbidden) == []


def _build_pdf(payload: dict[str, object], output_path: Path) -> None:
    script = SKILL_DIR / "scripts" / "build_customer_report_pdf.py"
    input_path = output_path.with_suffix(".json")
    input_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, str(script), "--input", str(input_path), "--output", str(output_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_sales_pdf_masks_email_and_starts_research_on_a_new_page(tmp_path: Path) -> None:
    payload = _report_payload("mail-1", "Example Buyer")
    payload["email_body"] = "Please reply to buyer@example.com about the grinding line."
    payload["email_translation_cn"] = "请通过 buyer@example.com 回复粉磨生产线事宜。"
    payload["research_summary"] = "The request from buyer@example.com is actionable."
    payload["evidence"][0]["claim"] = "Contact buyer@example.com is shown on the source."
    payload["demand_summary"] = "The customer requests a grinding line quotation."
    payload["demand_points"] = ["Confirm capacity and feed material."]
    payload["identity_summary"] = "Public evidence supports a real operating company."
    payload["identity_points"] = ["The website and registration record are consistent."]
    payload["ai_reply_suggestion"] = "Acknowledge the request and ask for technical inputs."
    payload["motivation_message"] = "明确需求就是推进项目的起点，及时回应会让机会更清晰。"
    output_path = tmp_path / "sales-two-part.pdf"

    _build_pdf(payload, output_path)

    reader = PdfReader(output_path)
    pages = [page.extract_text() or "" for page in reader.pages]
    extracted = "\n".join(pages)
    metadata_text = "\n".join(str(value or "") for value in reader.metadata.values())
    assert "buyer@example.com" not in f"{extracted}\n{metadata_text}"
    assert "[邮箱已隐藏]" in extracted
    assert "邮箱" not in {line.strip() for line in extracted.splitlines()}

    part1_index = next(
        index for index, text in enumerate(pages) if "一、客户邮件原文与中文译文" in text
    )
    part2_marker = "Example Industrial Co. 公司背景调查（Brazil）"
    part2_index = next(index for index, text in enumerate(pages) if part2_marker in text)
    assert part1_index == 0
    assert part2_index > part1_index
    assert all(part2_marker not in text for text in pages[:part2_index])
    assert all("公司基本信息" not in text for text in pages[:part2_index])
    assert "公司基本信息" in "\n".join(pages[part2_index:])

    ordered_part1 = [
        "一、客户邮件原文与中文译文",
        "客户需求与跟进建议",
        "客户整体评分",
        "销售寄语",
    ]
    positions = [extracted.index(heading) for heading in ordered_part1]
    assert positions == sorted(positions)
    assert positions[-1] < extracted.index(part2_marker)


def test_sales_part1_uses_approval_blanks_compact_tables_and_star_dashboard(
    tmp_path: Path,
) -> None:
    payload = _report_payload("mail-2", "Example Buyer")
    payload["demand_summary"] = "The customer needs a compact grinding line."
    payload["demand_points"] = ["20 t/h capacity", "Fine finished product"]
    payload["demand_keywords"] = ["20 t/h", "Grinding line", "Fine product"]
    payload["ai_reply_suggestion"] = (
        "Confirm capacity, feed size and target fineness first. "
        + "EXCESS-DETAIL " * 80
    )
    payload["research_summary"] = "LONG-RESEARCH-CONCLUSION-MOVED-TO-PART-2"
    payload["identity_points"] = [
        "客户自报邮箱为buyer@example.com，域名与官网一致。"
    ]
    payload["score_breakdown"] = [
        {"dimension": "需求真实性", "score": "25/25", "basis": "Explicit RFQ."},
        {"dimension": "项目价值", "score": "12/20", "basis": "Moderate scale."},
        {"dimension": "业务匹配", "score": "16/20", "basis": "Core equipment."},
        {"dimension": "参数完整度", "score": "6/10", "basis": "Some gaps."},
    ]
    payload["motivation_message"] = "抓住关键参数，专业回复就是推进项目的第一步。"
    payload["footer_motivation"] = "专业跟进，让每一次沟通更接近成果。"
    output_path = tmp_path / "sales-action-card.pdf"

    _build_pdf(payload, output_path)

    reader = PdfReader(output_path)
    pages = [page.extract_text() or "" for page in reader.pages]
    extracted = "\n".join(pages)
    assert "PART 1 | 客户跟进与回复" not in extracted
    assert all(
        label in pages[0]
        for label in ("业务员签字", "财务审核", "审批结果", "领导签字")
    )
    assert pages[0].index("审批结果") < pages[0].index("一、客户邮件原文与中文译文")
    assert all(
        label in extracted
        for label in ("客户需求与跟进建议", "需求分析与要点速览", "跟进与回复建议")
    )
    assert "跟进动作：" in extracted
    assert "回复重点：" in extracted
    assert "需确认：" not in extracted
    assert "EXCESS-DETAIL" not in extracted
    assert "buyer@example.com" not in extracted
    assert "客户自报邮箱为[邮箱已隐藏]" in extracted
    assert "AA 综合独立评分 76/100" not in extracted
    assert "B 综合独立评分 76/100" in extracted
    for expected in ("需求真实性：5星", "项目价值：3星", "业务匹配：4星", "参数完整度：3星"):
        assert expected in extracted

    part2_marker = "Example Industrial Co. 公司背景调查（Brazil）"
    part2_index = next(index for index, text in enumerate(pages) if part2_marker in text)
    assert "LONG-RESEARCH-CONCLUSION-MOVED-TO-PART-2" not in "\n".join(pages[:part2_index])
    assert "LONG-RESEARCH-CONCLUSION-MOVED-TO-PART-2" not in "\n".join(pages[part2_index:])
    assert "抓住关键参数，专业回复就是推进项目的第一步。" in "\n".join(
        pages[:part2_index]
    )
    assert all("专业跟进，让每一次沟通更接近成果。" in page for page in pages)

    with pdfplumber.open(output_path) as pdf:
        tables = pdf.pages[0].extract_tables()
    follow_up_card = next(
        table
        for table in tables
        if any("业务员签字" in str(cell or "") for row in table for cell in row)
    )
    signature_row = next(row for row in follow_up_card if "业务员签字" in row)
    approval_row = next(row for row in follow_up_card if "审批结果" in row)
    assert all(not str(value or "").strip() for value in (signature_row[1], signature_row[3]))
    assert approval_row[2] == "领导签字"
    assert all(not str(value or "").strip() for value in (approval_row[1], approval_row[3]))


def test_sales_part1_keeps_only_message_and_uses_compact_two_row_action_card(
    tmp_path: Path,
) -> None:
    payload = _report_payload("mail-3", "Example Buyer")
    payload["email_body"] = (
        "Name: ORIGINAL-NAME-METADATA\n"
        "E-mail: original@example.com\n"
        "Message: ORIGINAL-MESSAGE-ONLY\n"
        "Country: Brazil\n"
        "From: https://example.com/form"
    )
    payload["email_translation_cn"] = (
        "姓名：译文姓名元数据\n"
        "电子邮箱：translated@example.com\n"
        "留言：仅保留中文留言正文\n"
        "国家：巴西\n"
        "来源：https://example.com/form"
    )
    payload["demand_summary"] = (
        "客户计划建设一条紧凑型粉磨线，要求20吨每小时处理能力，成品细度需要进一步确认。"
    )
    payload["demand_keywords"] = ["粉磨线", "20吨/小时", "成品细度"]
    payload["motivation_message"] = "MOTIVATIONCARD"
    output_path = tmp_path / "sales-condensed-part1.pdf"

    _build_pdf(payload, output_path)

    with pdfplumber.open(output_path) as pdf:
        tables = [table for page in pdf.pages[:2] for table in page.extract_tables()]
        words = [word for page in pdf.pages[:2] for word in page.extract_words(extra_attrs=["size"])]

    follow_up_card = next(
        table
        for table in tables
        if any("业务员签字" in str(cell or "") for row in table for cell in row)
    )
    signoff_rows = [
        row
        for row in follow_up_card
        if any(label in row for label in ("业务员签字", "审批结果"))
    ]
    assert signoff_rows == [
        ["业务员签字", "", "财务审核", ""],
        ["审批结果", "", "领导签字", ""],
    ]

    inquiry_table = next(
        table
        for table in tables
        if any("一、客户邮件原文与中文译文" in str(cell or "") for row in table for cell in row)
    )
    original_text = next(row[1] for row in inquiry_table if row[0] == "原文")
    translation_text = next(row[1] for row in inquiry_table if row[0] == "译文")
    assert "ORIGINAL-MESSAGE-ONLY" in original_text
    assert "ORIGINAL-NAME-METADATA" not in original_text
    assert "E-mail" not in original_text
    assert "Country:" not in original_text
    assert "From:" not in original_text
    assert "仅保留中文留言正文" in translation_text
    assert "译文姓名元数据" not in translation_text
    assert "电子邮箱" not in translation_text
    assert "国家：" not in translation_text
    assert "来源：" not in translation_text

    demand_table = next(
        table
        for table in tables
        if any("客户需求与跟进建议" in str(cell or "") for row in table for cell in row)
    )
    demand_labels = [str(row[0] or "").strip() for row in demand_table[1:]]
    assert demand_labels == ["需求分析与要点速览", "跟进与回复建议"]
    overview = " ".join(str(demand_table[1][1] or "").split())
    assert "粉磨线" in overview and "20吨/小时" in overview
    assert len(overview) <= 220

    motivation_words = [word for word in words if word["text"] == "MOTIVATIONCARD"]
    assert motivation_words and min(float(word["size"]) for word in motivation_words) >= 11
    assert "销售寄语" in {word["text"] for word in words}
    assert "正向激励" not in {word["text"] for word in words}


def test_part2_uses_concise_chat_style_and_compact_source_list(tmp_path: Path) -> None:
    payload = _report_payload("mail-4", "Example Buyer")
    payload["demand_summary"] = (
        "客户需要一条20吨/小时粉磨生产线，项目参数仍需澄清。"
        "该项目与AGICO粉磨业务直接匹配，但最终业主和采购时间尚未确认。"
    )
    payload["identity_summary"] = "官网与登记信息相互印证，主体身份可信。"
    payload["identity_points"] = [
        "官网名称、国家和登记主体一致，Chief Manufacturing Officer公开任职信息完整。",
        "公开资料可以确认该公司持续运营。",
    ]
    payload["score_breakdown"] = [
        {"dimension": "需求真实性", "score": "20/25", "basis": "邮件提出明确设备需求。"},
        {"dimension": "业务匹配", "score": "18/20", "basis": "粉磨线与AGICO业务匹配。"},
    ]
    payload["risk_notes"] = [
        "采购权限（未知）：需要核实联系人是否具有采购授权。",
        "项目时间（待确认）：需要确认预计采购和投产时间。",
    ]
    payload["follow_up"] = [
        "确认目标产能、原料和成品细度。",
        "请提供20万吨/年产能的定义、年运行小时数、单线/多线方案、目标投产日期。",
    ]
    payload["business_scope"] = [
        "粉磨设备",
        "物料输送设备",
        "工业项目技术服务",
    ]
    payload["company_profile"]["registered_industry"] = (
        "工业粉磨装备、物料输送系统、自动化控制设备的设计制造；"
        "面向水泥、矿业和建材项目提供工程技术支持与长期备件服务"
    )
    payload["company_profile"].update(
        {
            "registration_area": "São Paulo",
            "established_at": "2012",
            "company_nature": "私营工业设备制造商",
            "employee_scale": "约50–100人",
        }
    )
    payload["evidence"] = [
        {
            "title": f"Source {index}",
            "url": f"https://example.com/source-{index}",
            "claim": f"SOURCE-CLAIM-{index}：这是只应保留在研究JSON中的详细支持事实。",
            "accessed_at": "2026-08-12",
            "reliability": "high",
        }
        for index in range(1, 13)
    ]
    payload["final_judgment"] = "SHOULD-NOT-RENDER-FINAL-JUDGMENT"
    output_path = tmp_path / "sales-concise-part2.pdf"

    _build_pdf(payload, output_path)

    reader = PdfReader(output_path)
    pages = [page.extract_text() or "" for page in reader.pages]
    part2_page = next(
        index
        for index, text in enumerate(pages)
        if "Example Industrial Co. 公司背景调查（Brazil）" in text
    )
    assert part2_page > 0
    assert all("Example Industrial Co. 公司背景调查（Brazil）" not in text for text in pages[:part2_page])
    part2_text = "\n".join(pages[part2_page:])
    expected_headings = [
        "一、公司基本信息",
        "二、公司定位",
        "三、主要产品及范围",
        "四、行业能力分析",
        "五、股东及管理团队信息",
        "六、区域市场价值分析",
        "七、风险分析",
        "八、合作价值评估分析",
        "九、建议下一步动作",
        "十、公开信息来源",
    ]
    positions = [part2_text.index(heading) for heading in expected_headings]
    assert positions == sorted(positions)
    for legacy_heading in (
        "PART 2 | 客户背调",
        "背调结论",
        "评分明细",
        "标签建议",
        "公开证据矩阵",
        "公司定位与业务性质",
        "公开业务与运营能力",
        "客户主体与管理团队核验",
        "区域市场与合作价值",
        "与 AGICO 合作价值评估",
    ):
        assert legacy_heading not in part2_text
    assert len(pages) - part2_page <= 5
    assert "综合判断" not in part2_text
    assert "SHOULD-NOT-RENDER-FINAL-JUDGMENT" not in part2_text
    assert all(symbol in part2_text for symbol in ("★", "✅", "⚠", "◎"))
    assert "SOURCE-CLAIM-1" not in part2_text
    assert "邮件提出明确设备需求。" not in part2_text
    for index in range(1, 13):
        assert f"F{index}. Source {index}" in part2_text
    assert "访问日期" in part2_text and "2026-08-12" in part2_text
    assert "可信度" in part2_text and "high" in part2_text

    def display_width(value: str) -> int:
        return sum(
            2 if unicodedata.east_asian_width(char) in "WFA" else 1
            for char in value
        )

    body_text = "\n".join(pages[part2_page:-1])
    body_lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    too_wide = [(display_width(line), line) for line in body_lines if display_width(line) > 64]
    assert not too_wide
    assert "…" not in body_text
    assert "Chief Manufacturing Officer" in body_text
    assert "单线/多线方案" in body_text

    link_count = 0
    for page in reader.pages[part2_page:]:
        for annotation in page.get("/Annots") or []:
            if annotation.get_object().get("/Subtype") == "/Link":
                link_count += 1
    assert link_count >= 12

    with pdfplumber.open(output_path) as pdf:
        part2_tables = [
            table for page in pdf.pages[part2_page:] for table in page.extract_tables()
        ]
    company_table = next(
        table
        for table in part2_tables
        if table and table[0] == ["项目", "信息"]
    )
    assert ["公司名称", "Example Industrial Co."] in company_table
    assert ["注册地/国家", "Brazil"] in company_table
    assert ["注册区域", "São Paulo"] in company_table
    assert ["成立时间", "2012"] in company_table
    assert ["公司性质", "私营工业设备制造商"] in company_table
    assert ["员工规模", "约50–100人"] in company_table
    value_table = next(
        table
        for table in part2_tables
        if table and table[0] == ["评估项目", "星级"]
    )
    assert ["需求真实性", "★★★★☆"] in value_table


def test_part2_sources_follow_actions_without_forced_page_break(tmp_path: Path) -> None:
    payload = _report_payload("mail-5", "Example Buyer")
    payload["business_scope"] = ["粉磨设备"]
    payload["identity_summary"] = "主体信息已核验。"
    payload["identity_points"] = ["官网与登记主体一致。"]
    payload["risk_notes"] = ["采购时间待确认。"]
    payload["follow_up"] = ["确认项目时间。"]
    payload["evidence"] = [payload["evidence"][0]]
    output_path = tmp_path / "sales-sources-flow.pdf"

    _build_pdf(payload, output_path)

    pages = [page.extract_text() or "" for page in PdfReader(output_path).pages]
    actions_page = next(i for i, text in enumerate(pages) if "九、建议下一步动作" in text)
    sources_page = next(i for i, text in enumerate(pages) if "十、公开信息来源" in text)
    assert actions_page == sources_page


def test_part2_product_section_does_not_pull_unrelated_evidence_claims(
    tmp_path: Path,
) -> None:
    payload = _report_payload("mail-6", "Example Buyer")
    payload.pop("business_scope", None)
    payload["company_profile"]["registered_industry"] = "水泥设备制造；长期备件服务"
    payload["evidence"][0]["claim"] = "MANAGEMENT-ONLY-EVIDENCE"
    output_path = tmp_path / "sales-product-boundary.pdf"

    _build_pdf(payload, output_path)

    text = "\n".join(page.extract_text() or "" for page in PdfReader(output_path).pages)
    product_section = text.split("三、主要产品及范围", 1)[1].split("四、行业能力分析", 1)[0]
    assert "水泥设备制造" in product_section
    assert "长期备件服务" in product_section
    assert "MANAGEMENT-ONLY-EVIDENCE" not in product_section


def test_report_builder_creates_auditable_pdf(tmp_path: Path) -> None:
    output_path = tmp_path / "report.pdf"
    _build_pdf(_report_payload("mail-1", "Example Buyer"), output_path)
    reader = PdfReader(output_path)
    assert len(reader.pages) >= 1
    assert reader.metadata.title == "Brazil-Example Industrial Co.-20 t/h grinding line"
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "mail-1" in extracted
    assert "2026-08-12T08:15:00+08:00" in extracted
    assert "Example Buyer" in extracted
    link_targets = {
        annotation.get_object().get("/A", {}).get("/URI")
        for page in reader.pages
        for annotation in (page.get("/Annots") or [])
        if annotation.get_object().get("/Subtype") == "/Link"
    }
    assert "https://example.com" in link_targets
    assert "<b>" not in extracted
    assert "<a href" not in extracted
    with pdfplumber.open(output_path) as pdf:
        first_page = pdf.pages[0]
        first_text = first_page.extract_text() or ""
        assert all(
            heading in first_text
            for heading in (
                "建机新客户跟进卡",
                "客户邮件原文与中文译文",
                "原文",
                "译文",
            )
        )
        assert "PART 1 | 客户跟进与回复" not in first_text
        assert "公司信息" not in first_text
        top_grade = next(
            char for char in first_page.chars if char.get("text") == "B" and char.get("top", 999) < 100
        )
        assert top_grade["x0"] < 100


def test_report_builder_rejects_missing_full_chinese_translation(tmp_path: Path) -> None:
    payload = _report_payload("mail-1", "Example Buyer")
    payload.pop("email_translation_cn")
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "report.pdf"
    input_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    script = SKILL_DIR / "scripts" / "build_customer_report_pdf.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--input", str(input_path), "--output", str(output_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
    assert "email_translation_cn" in completed.stderr


def test_merge_report_keeps_individual_pdfs_and_records_order(tmp_path: Path) -> None:
    first = tmp_path / "customer_mail-1.pdf"
    second = tmp_path / "customer_mail-2.pdf"
    _build_pdf(_report_payload("mail-1", "First Buyer"), first)
    _build_pdf(_report_payload("mail-2", "Second Buyer"), second)
    output = tmp_path / "merged.pdf"
    manifest = tmp_path / "merged_report_manifest.json"
    script = SKILL_DIR / "scripts" / "merge_customer_reports.py"
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            "--audience",
            "supply_chain",
            "--output",
            str(output),
            "--manifest",
            str(manifest),
            str(first),
            str(second),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert first.is_file() and second.is_file() and output.is_file()
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert [item["path"] for item in data["sources"]] == [first.name, second.name]
    assert data["source_count"] == 2
    assert data["audience"] == "supply_chain"
    assert data["page_count"] == sum(len(PdfReader(path).pages) for path in (first, second))


def test_run_validator_requires_audited_merged_pdf_for_valid_customers(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    reports = run_dir / "reports"
    reports.mkdir(parents=True)
    individual = reports / "customer_mail-1.pdf"
    _build_pdf(_report_payload("mail-1", "Example Buyer"), individual)
    (run_dir / "run_manifest.json").write_text(
        json.dumps({"run_id": "run-1", "frozen_mail_ids": ["mail-1"]}),
        encoding="utf-8",
    )
    (run_dir / "mail_ledger.json").write_text(
        json.dumps(
            [
                {
                    "mail_id": "mail-1",
                    "final_class": "valid_primary",
                    "grade": "B",
                    "status": "completed",
                    "browser_verified": True,
                    "report_path": "reports/customer_mail-1.pdf",
                }
            ]
        ),
        encoding="utf-8",
    )
    script = SKILL_DIR / "scripts" / "validate_run.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--run-dir", str(run_dir)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
    assert "merged" in completed.stderr.lower()

    merged = reports / "有效客户背调合并报告_run-1.pdf"
    merge_manifest = run_dir / "merged_report_manifest.json"
    merge_script = SKILL_DIR / "scripts" / "merge_customer_reports.py"
    merged_result = subprocess.run(
        [
            sys.executable,
            str(merge_script),
            "--output",
            str(merged),
            "--manifest",
            str(merge_manifest),
            str(individual),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert merged_result.returncode == 0, merged_result.stderr
    (run_dir / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": "run-1",
                "report_contract_version": 2,
                "frozen_mail_ids": ["mail-1"],
                "merged_report_order": ["mail-1"],
                "merged_report_path": "reports/有效客户背调合并报告_run-1.pdf",
                "merged_report_manifest_path": "merged_report_manifest.json",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--run-dir", str(run_dir)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode != 0
    assert "supply-chain" in completed.stderr

    redaction = _load_redaction_module()
    supply_payload, forbidden = redaction.derive_supply_chain_payload(
        _report_payload("mail-1", "Example Buyer")
    )
    supply_dir = reports / "supply_chain"
    supply_dir.mkdir()
    supply_individual = supply_dir / "customer_mail-1_supply-chain.pdf"
    _build_pdf(supply_payload, supply_individual)
    assert redaction.validate_redacted_pdf(supply_individual, forbidden) == []
    supply_merged = supply_dir / "有效客户背调合并报告_供应链版_run-1.pdf"
    supply_manifest = run_dir / "supply_chain_merged_report_manifest.json"
    supply_result = subprocess.run(
        [
            sys.executable,
            str(merge_script),
            "--audience",
            "supply_chain",
            "--output",
            str(supply_merged),
            "--manifest",
            str(supply_manifest),
            str(supply_individual),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert supply_result.returncode == 0, supply_result.stderr
    ledger = json.loads((run_dir / "mail_ledger.json").read_text(encoding="utf-8"))
    ledger[0]["supply_chain_report_path"] = (
        "reports/supply_chain/customer_mail-1_supply-chain.pdf"
    )
    ledger[0]["supply_chain_redaction_status"] = "pass"
    (run_dir / "mail_ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["supply_chain_merged_report_path"] = (
        "reports/supply_chain/有效客户背调合并报告_供应链版_run-1.pdf"
    )
    manifest["supply_chain_merged_report_manifest_path"] = (
        "supply_chain_merged_report_manifest.json"
    )
    (run_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--run-dir", str(run_dir)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert '"status": "pass"' in completed.stdout


def test_run_validator_accepts_verified_c1_without_reports(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-c1"
    run_dir.mkdir()
    (run_dir / "run_manifest.json").write_text(
        json.dumps(
            {
                "run_id": "run-c1",
                "frozen_mail_ids": ["mail-c1"],
                "merged_report_path": None,
                "merged_report_manifest_path": None,
                "supply_chain_merged_report_path": None,
                "supply_chain_merged_report_manifest_path": None,
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "mail_ledger.json").write_text(
        json.dumps(
            [
                {
                    "mail_id": "mail-c1",
                    "final_class": "C1",
                    "grade": None,
                    "status": "completed",
                    "browser_verified": True,
                    "deleted": False,
                    "final_labels": ["C1类待核验"],
                    "report_path": None,
                    "supply_chain_report_path": None,
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts" / "validate_run.py"),
            "--run-dir",
            str(run_dir),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert '"c1": 1' in completed.stdout
