"""Build one deterministic, A4 customer background-research PDF from JSON."""

from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


REQUIRED = (
    "mail_id",
    "customer_name",
    "company_name",
    "project_name",
    "received_at",
    "grade",
    "country",
    "products",
    "email_body",
    "email_translation_cn",
    "research_summary",
    "company_profile",
    "evidence",
    "risk_notes",
    "follow_up",
)
VALID_GRADES = {"AA", "A", "B", "C"}
NAVY = colors.HexColor("#173B63")
NAVY_DEEP = colors.HexColor("#123558")
RED = colors.HexColor("#C00000")
LIGHT_BLUE = colors.HexColor("#E9F1F7")
PALE_BLUE = colors.HexColor("#EEF6FB")
PALE_ORANGE = colors.HexColor("#FFF3E8")
TEXT = colors.HexColor("#172033")
MUTED = colors.HexColor("#5D6878")


def _clean(value: object, fallback: str = "待确认") -> str:
    text = str(value or "").strip()
    return text or fallback


def _markup(value: object, *, preserve_newlines: bool = False) -> str:
    escaped = html.escape(_clean(value), quote=True)
    return escaped.replace("\n", "<br/>") if preserve_newlines else escaped


def _safe_url(value: object) -> str | None:
    url = str(value or "").strip()
    parsed = urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return url


def _register_fonts(explicit_font: Path | None = None) -> tuple[str, str]:
    candidates = [
        explicit_font,
        Path(os.environ["WINDIR"]) / "Fonts" / "simhei.ttf" if os.environ.get("WINDIR") else None,
        Path("C:/Windows/Fonts/simhei.ttf"),
    ]
    regular = next((path for path in candidates if path and path.is_file()), None)
    if regular:
        pdfmetrics.registerFont(TTFont("OKKI-CJK", str(regular)))
        return "OKKI-CJK", "OKKI-CJK"
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light", "STSong-Light"


class WatermarkedParagraph(Paragraph):
    """Paragraph with a faint in-flow watermark; it remains splittable."""

    def draw(self) -> None:
        canvas = self.canv
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#E8EEF4"))
        canvas.setFont(self.style.fontName, 30)
        canvas.drawCentredString(self.width / 2, max(self.height / 2, 16), "AGICO GROUP")
        canvas.restoreState()
        super().draw()


def _validate_payload(payload: dict[str, object]) -> None:
    missing = [name for name in REQUIRED if not payload.get(name)]
    if missing:
        raise ValueError(f"missing required report fields: {', '.join(missing)}")
    if payload.get("grade") not in VALID_GRADES:
        raise ValueError("grade must be one of AA, A, B, C")
    if not isinstance(payload.get("products"), list):
        raise ValueError("products must be a list")
    if not isinstance(payload.get("company_profile"), dict):
        raise ValueError("company_profile must be an object")
    for field in ("evidence", "risk_notes", "follow_up"):
        if not isinstance(payload.get(field), list):
            raise ValueError(f"{field} must be a list")
    supply_chain = payload.get("report_audience") == "supply_chain"
    for index, item in enumerate(payload["evidence"], start=1):
        if not isinstance(item, dict):
            raise ValueError(f"evidence[{index}] must be an object")
        required_evidence = (
            ("source_type", "claim", "accessed_at", "reliability")
            if supply_chain
            else ("title", "url", "claim", "accessed_at", "reliability")
        )
        missing_evidence = [field for field in required_evidence if not item.get(field)]
        if missing_evidence:
            raise ValueError(f"evidence[{index}] missing: {', '.join(missing_evidence)}")
        if not supply_chain and not _safe_url(item.get("url")):
            raise ValueError(f"evidence[{index}] url must be http/https")


def _styles(font: str, bold: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()["BodyText"]
    return {
        "body": ParagraphStyle(
            "Body",
            parent=base,
            fontName=font,
            fontSize=9.4,
            leading=13.2,
            textColor=TEXT,
            alignment=TA_JUSTIFY,
            spaceAfter=5,
            wordWrap="CJK",
        ),
        "body_left": ParagraphStyle(
            "BodyLeft",
            parent=base,
            fontName=font,
            fontSize=9.2,
            leading=12.8,
            textColor=TEXT,
            alignment=TA_LEFT,
            wordWrap="CJK",
        ),
        "title": ParagraphStyle(
            "Title",
            parent=base,
            fontName=bold,
            fontSize=18,
            leading=23,
            textColor=NAVY_DEEP,
            spaceAfter=9,
            wordWrap="CJK",
        ),
        "section": ParagraphStyle(
            "Section",
            parent=base,
            fontName=bold,
            fontSize=12.5,
            leading=16,
            textColor=NAVY,
            spaceBefore=11,
            spaceAfter=5,
            keepWithNext=True,
            wordWrap="CJK",
        ),
        "bar": ParagraphStyle(
            "Bar",
            parent=base,
            fontName=bold,
            fontSize=11.5,
            leading=15,
            textColor=colors.white,
            alignment=TA_CENTER,
        ),
        "label": ParagraphStyle(
            "Label",
            parent=base,
            fontName=bold,
            fontSize=9,
            leading=12,
            textColor=NAVY_DEEP,
            alignment=TA_CENTER,
            wordWrap="CJK",
        ),
        "small": ParagraphStyle(
            "Small",
            parent=base,
            fontName=font,
            fontSize=8.1,
            leading=10.5,
            textColor=TEXT,
            wordWrap="CJK",
        ),
        "small_bold": ParagraphStyle(
            "SmallBold",
            parent=base,
            fontName=bold,
            fontSize=8.1,
            leading=10.5,
            textColor=NAVY_DEEP,
            wordWrap="CJK",
        ),
        "small_header": ParagraphStyle(
            "SmallHeader",
            parent=base,
            fontName=bold,
            fontSize=8.1,
            leading=10.5,
            textColor=colors.white,
            alignment=TA_CENTER,
            wordWrap="CJK",
        ),
        "mail": ParagraphStyle(
            "Mail",
            parent=base,
            fontName=font,
            fontSize=8.8,
            leading=12.4,
            textColor=TEXT,
            borderWidth=0.5,
            borderColor=NAVY,
            borderPadding=7,
            wordWrap="CJK",
        ),
    }


def _p(value: object, style: ParagraphStyle, *, preserve_newlines: bool = False) -> Paragraph:
    return Paragraph(_markup(value, preserve_newlines=preserve_newlines), style)


def _section_bar(title: str, styles: dict[str, ParagraphStyle], width: float) -> Table:
    table = Table([[_p(title, styles["bar"])]], colWidths=[width])
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("BOX", (0, 0), (-1, -1), 0.6, NAVY), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return table


def _info_table(rows: list[list[object]], widths: list[float], styles: dict[str, ParagraphStyle]) -> Table:
    rendered: list[list[Paragraph]] = []
    for row in rows:
        rendered_row: list[Paragraph] = []
        for index, value in enumerate(row):
            if isinstance(value, Paragraph):
                rendered_row.append(value)
            else:
                rendered_row.append(_p(value, styles["label"] if index % 2 == 0 else styles["body_left"]))
        rendered.append(rendered_row)
    table = Table(rendered, colWidths=widths, repeatRows=0, hAlign="LEFT")
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.45, NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for col in range(0, len(widths), 2):
        commands.append(("BACKGROUND", (col, 0), (col, -1), LIGHT_BLUE))
    table.setStyle(TableStyle(commands))
    return table


def _company_info_table(
    profile: dict[str, object], payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> Table:
    if payload.get("report_audience") == "supply_chain":
        return _info_table(
            [
                ["客户代号", payload["company_name"], "国家", profile.get("country") or payload["country"]],
                ["公司形式", profile.get("legal_form"), "登记行业", profile.get("registered_industry")],
            ],
            [width * 0.18, width * 0.32, width * 0.18, width * 0.32],
            styles,
        )
    website_url = _safe_url(profile.get("website_url"))
    website_label = _clean(profile.get("website_label"))
    website_markup = _markup(website_label)
    if website_url:
        website_markup = (
            f'<a href="{html.escape(website_url, quote=True)}" color="#0F5A78">'
            f"{html.escape(website_label)}</a>"
        )
    rows: list[list[object]] = [
        ["公司全称", profile.get("full_name") or payload["company_name"], "", ""],
        ["简称", profile.get("short_name"), "国家", profile.get("country")],
        ["所在地", profile.get("location"), "公司形式", profile.get("legal_form")],
        [
            profile.get("registration_label") or "工商注册号",
            profile.get("registration_no"),
            "税号",
            profile.get("tax_no"),
        ],
    ]
    extra_label = profile.get("registration_extra_label")
    extra_no = profile.get("registration_extra_no")
    industry_row = len(rows)
    if extra_label or extra_no:
        rows.append([extra_label or "其他登记编号", extra_no, "登记行业", profile.get("registered_industry")])
    else:
        rows.append(["登记行业", profile.get("registered_industry"), "", ""])
    rows.append(
        [
            "邮箱",
            profile.get("email"),
            "网站",
            Paragraph(website_markup, styles["body_left"]),
        ]
    )
    rendered: list[list[Paragraph]] = []
    for row in rows:
        rendered_row: list[Paragraph] = []
        for index, value in enumerate(row):
            if isinstance(value, Paragraph):
                rendered_row.append(value)
            else:
                rendered_row.append(_p(value, styles["label"] if index % 2 == 0 else styles["body_left"]))
        rendered.append(rendered_row)
    table = Table(
        rendered,
        colWidths=[width * 0.18, width * 0.32, width * 0.18, width * 0.32],
        hAlign="LEFT",
    )
    commands = [
        ("SPAN", (1, 0), (3, 0)),
        ("GRID", (0, 0), (-1, -1), 0.45, NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
        ("BACKGROUND", (2, 1), (2, -1), LIGHT_BLUE),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if not (extra_label or extra_no):
        commands.extend(
            [
                ("SPAN", (1, industry_row), (3, industry_row)),
                ("BACKGROUND", (2, industry_row), (3, industry_row), colors.white),
            ]
        )
    table.setStyle(TableStyle(commands))
    return table


def _text_chunks(value: object, limit: int = 1200) -> list[str]:
    text = _clean(value)
    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True) or [text]:
        while len(line) > limit:
            head, line = line[:limit], line[limit:]
            if current:
                chunks.append(current)
                current = ""
            chunks.append(head)
        if current and len(current) + len(line) > limit:
            chunks.append(current)
            current = ""
        current += line
    if current:
        chunks.append(current)
    return chunks or ["待确认"]


def _inquiry_table(payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]) -> LongTable:
    rows: list[list[object]] = [[_p("询盘内容", styles["bar"]), ""]]
    for index, chunk in enumerate(_text_chunks(payload["email_body"])):
        rows.append(
            [
                _p("原文" if index == 0 else "", styles["label"]),
                _p(chunk, styles["body_left"], preserve_newlines=True),
            ]
        )
    for index, chunk in enumerate(_text_chunks(payload["email_translation_cn"])):
        rows.append(
            [
                _p("译文" if index == 0 else "", styles["label"]),
                WatermarkedParagraph(_markup(chunk, preserve_newlines=True), styles["body_left"]),
            ]
        )
    table = LongTable(rows, colWidths=[width * 0.14, width * 0.86], repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (1, 0)),
                ("BACKGROUND", (0, 0), (1, 0), NAVY),
                ("BACKGROUND", (0, 1), (0, -1), LIGHT_BLUE),
                ("GRID", (0, 0), (-1, -1), 0.45, NAVY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return table


def _bullets(values: list[object], styles: dict[str, ParagraphStyle]) -> list[Paragraph]:
    return [Paragraph(f"- {_markup(value)}", styles["body"]) for value in values] or [_p("待确认", styles["body"])]


def _page(canvas, doc, *, title: str, mail_id: str, font: str, subject: str) -> None:
    canvas.saveState()
    canvas.setTitle(title)
    canvas.setAuthor("AGICO GROUP")
    canvas.setSubject(subject)
    canvas.setKeywords(f"mail_id={mail_id}")
    canvas.setFont(font, 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 7 * mm, "AGICO GROUP · 内部业务使用")
    canvas.drawRightString(A4[0] - doc.rightMargin, 7 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


def build_report(payload: dict[str, object], output: Path, font_path: Path | None = None) -> None:
    _validate_payload(payload)
    if output.suffix.lower() != ".pdf":
        raise ValueError("output must use .pdf")
    font, bold = _register_fonts(font_path)
    styles = _styles(font, bold)
    output.parent.mkdir(parents=True, exist_ok=True)
    supply_chain = payload.get("report_audience") == "supply_chain"
    report_purpose = "供应链版" if supply_chain else _clean(payload.get("report_purpose"), "外销员用")
    report_subject = "客户背调报告-供应链版" if supply_chain else "客户背调报告"
    title = "-".join(
        (_clean(payload.get("country")), _clean(payload.get("company_name")), _clean(payload.get("project_name")))
    )
    doc = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=11 * mm,
        bottomMargin=13 * mm,
        title=title,
        author="AGICO GROUP",
        subject=report_subject,
    )
    width = A4[0] - doc.leftMargin - doc.rightMargin
    profile = payload["company_profile"]
    story: list[object] = []

    badge = Table([[_p(payload["grade"], ParagraphStyle("Badge", parent=styles["bar"], fontName=bold, fontSize=14, leading=17))]], colWidths=[11 * mm], rowHeights=[11 * mm], hAlign="LEFT")
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), RED), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.extend([badge, Spacer(1, 4 * mm), _p(title, styles["title"])])
    purpose_and_mail = Paragraph(
        f"报告用途：{_markup(report_purpose)}"
        f"<br/>邮件ID：{_markup(payload['mail_id'])}"
        f"<br/>收件时间：{_markup(payload['received_at'])}",
        styles["body_left"],
    )
    utility = Table(
        [[purpose_and_mail, _p(f"编号：{_clean(payload.get('report_no'), payload['mail_id'])}", styles["small_bold"])]],
        colWidths=[width * 0.55, width * 0.45],
    )
    utility.setStyle(TableStyle([("ALIGN", (1, 0), (1, 0), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    card_title = "建机新客户跟进卡 | 供应链版" if supply_chain else "建机新客户跟进卡 | 外销员用"
    story.extend([utility, Spacer(1, 3 * mm), _section_bar(card_title, styles, width)])
    card_rows = (
        [
            ["项目名称", payload["project_name"], "询盘日期", payload.get("inquiry_date") or str(payload["received_at"])[:10]],
            ["客户代号", payload["company_name"], "客户国家", payload["country"]],
        ]
        if supply_chain
        else [
            ["项目名称", payload["project_name"], "客户编号", payload.get("customer_no") or "待分配"],
            ["客户名称", payload["company_name"], "客户国家", payload["country"]],
            ["联系人", payload.get("contact_name") or payload["customer_name"], "询盘日期", payload.get("inquiry_date") or str(payload["received_at"])[:10]],
        ]
    )
    story.append(_info_table(card_rows, [width * 0.14, width * 0.46, width * 0.15, width * 0.25], styles))
    story.extend([Spacer(1, 4 * mm), _section_bar("公司信息", styles, width)])
    story.append(_company_info_table(profile, payload, width, styles))
    story.extend([Spacer(1, 4 * mm), _inquiry_table(payload, width, styles)])

    score = payload.get("grade_score")
    grade_chip = Paragraph(f"<font color='#FFFFFF'>{_markup(payload['grade'])}级</font>", styles["small_header"])
    grade_summary = Table(
        [[grade_chip, _p(f"独立评分 {score}/100" if score is not None else "独立评分：待确认", styles["body_left"])]],
        colWidths=[11 * mm, width - 11 * mm],
        hAlign="LEFT",
    )
    grade_summary.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), RED), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, 0), 4), ("RIGHTPADDING", (0, 0), (0, 0), 4), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (1, 0), (1, 0), 6)]))
    story.extend([_p("一、评级结论", styles["section"]), grade_summary, _p(payload["research_summary"], styles["body"])])
    if payload.get("aa_a_gate"):
        gate = Table([[_p(f"AA/A硬门：{payload['aa_a_gate']}", styles["body_left"])]], colWidths=[width])
        gate.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE_ORANGE), ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#D97706")), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        story.append(gate)

    optional_sections = [
        ("二、客户需求", payload.get("demand_summary"), payload.get("demand_points")),
        ("三、客户主体与角色核验", payload.get("identity_summary"), payload.get("identity_points")),
    ]
    for heading, summary, points in optional_sections:
        if summary or points:
            story.append(_p(heading, styles["section"]))
            if summary:
                story.append(_p(summary, styles["body"]))
            story.extend(_bullets(list(points or []), styles))

    score_rows = payload.get("score_breakdown") or []
    if score_rows:
        story.append(_p("四、评分明细", styles["section"]))
        data = [[_p("维度", styles["small_header"]), _p("得分", styles["small_header"]), _p("依据", styles["small_header"])]]
        for item in score_rows:
            data.append([_p(item.get("dimension"), styles["small"]), _p(item.get("score"), styles["small"]), _p(item.get("basis"), styles["small"])])
        table = LongTable(data, colWidths=[width * 0.22, width * 0.12, width * 0.66], repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.35, NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(table)

    story.append(_p("五、风险与证据缺口", styles["section"]))
    story.extend(_bullets(payload["risk_notes"], styles))
    if payload.get("label_recommendations"):
        story.append(_p("六、标签建议", styles["section"]))
        story.extend(_bullets(payload["label_recommendations"], styles))
    story.append(_p("七、建议跟进与澄清问题", styles["section"]))
    for index, item in enumerate(payload["follow_up"], start=1):
        story.append(_p(f"{index}. {item}", styles["body"]))

    evidence_data = [
        [_p("八、公开证据矩阵", styles["bar"]), "", "", ""],
        [_p("编号", styles["small_header"]), _p("支持事实", styles["small_header"]), _p("来源与访问日期", styles["small_header"]), _p("可信度", styles["small_header"])],
    ]
    for index, item in enumerate(payload["evidence"], start=1):
        if supply_chain:
            link = f'{_markup(item.get("source_type"))}<br/>访问：{_markup(item.get("accessed_at"))}'
        else:
            url = _safe_url(item.get("url"))
            link = f'<a href="{html.escape(url, quote=True)}" color="#0F5A78">{_markup(item.get("title"))}</a><br/>{_markup(url)}<br/>访问：{_markup(item.get("accessed_at"))}'
        evidence_data.append([_p(f"F{index}", styles["small"]), _p(item.get("claim"), styles["small"]), Paragraph(link, styles["small"]), _p(item.get("reliability"), styles["small"])])
    evidence_table = LongTable(evidence_data, colWidths=[width * 0.07, width * 0.42, width * 0.39, width * 0.12], repeatRows=2)
    evidence_table.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, 1), NAVY), ("TEXTCOLOR", (0, 0), (-1, 1), colors.white), ("GRID", (0, 0), (-1, -1), 0.35, NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story.append(evidence_table)
    conclusion = Table([[_p(payload.get("report_disclaimer") or "本报告基于公开证据与本次邮件生成。未核验字段保留为待确认，推断不作为确定事实。", styles["body_left"])]], colWidths=[width])
    conclusion.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE_BLUE), ("LINEBEFORE", (0, 0), (0, -1), 3, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story.extend([Spacer(1, 4 * mm), conclusion])

    on_page = lambda canvas, document: _page(canvas, document, title=title, mail_id=str(payload["mail_id"]), font=font, subject=report_subject)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    reader = PdfReader(output)
    if not reader.pages:
        raise ValueError("generated PDF has no pages")
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
    if str(payload["mail_id"]) not in extracted:
        raise ValueError("generated PDF does not contain mail_id")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    build_report(payload, args.output.resolve(), args.font)
    print(args.output.resolve())


if __name__ == "__main__":
    main()
