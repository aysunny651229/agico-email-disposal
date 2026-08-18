"""Build one deterministic, A4 customer background-research PDF from JSON."""

from __future__ import annotations

import argparse
import copy
import html
import json
import os
import re
import unicodedata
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
EMAIL_RE = re.compile(
    r"(?i)(?<![A-Z0-9._%+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![A-Z0-9.-])"
)
EMAIL_MASK = "[邮箱已隐藏]"
BLANK_CELL = object()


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


def _mask_email_value(value: object) -> object:
    if isinstance(value, dict):
        return {key: _mask_email_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_email_value(item) for item in value]
    if isinstance(value, str):
        return EMAIL_RE.sub(EMAIL_MASK, value)
    return value


def _visible_payload(payload: dict[str, object]) -> dict[str, object]:
    visible = copy.deepcopy(payload)
    if visible.get("report_audience") == "supply_chain":
        return visible
    visible = _mask_email_value(visible)
    assert isinstance(visible, dict)
    profile = visible.get("company_profile")
    if isinstance(profile, dict):
        profile.pop("email", None)
    return visible


def _register_fonts(
    explicit_font: Path | None = None,
) -> tuple[str, str, str, str, str]:
    candidates = [
        explicit_font,
        Path(os.environ["WINDIR"]) / "Fonts" / "simhei.ttf" if os.environ.get("WINDIR") else None,
        Path("C:/Windows/Fonts/simhei.ttf"),
    ]
    regular = next((path for path in candidates if path and path.is_file()), None)
    if regular:
        pdfmetrics.registerFont(TTFont("OKKI-CJK", str(regular)))
        font = bold = "OKKI-CJK"
    else:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        font = bold = "STSong-Light"

    gpt_regular_path = Path("C:/Windows/Fonts/msyh.ttc")
    gpt_bold_path = Path("C:/Windows/Fonts/msyhbd.ttc")
    if gpt_regular_path.is_file() and gpt_bold_path.is_file():
        pdfmetrics.registerFont(
            TTFont("OKKI-GPT", str(gpt_regular_path), subfontIndex=0)
        )
        pdfmetrics.registerFont(
            TTFont("OKKI-GPT-BOLD", str(gpt_bold_path), subfontIndex=0)
        )
        pdfmetrics.registerFontFamily(
            "OKKI-GPT",
            normal="OKKI-GPT",
            bold="OKKI-GPT-BOLD",
            italic="OKKI-GPT",
            boldItalic="OKKI-GPT-BOLD",
        )
        gpt_font, gpt_bold = "OKKI-GPT", "OKKI-GPT-BOLD"
    else:
        gpt_font, gpt_bold = font, bold

    symbol_path = Path("C:/Windows/Fonts/seguisym.ttf")
    if symbol_path.is_file():
        pdfmetrics.registerFont(TTFont("OKKI-SYMBOL", str(symbol_path)))
        symbol_font = "OKKI-SYMBOL"
    else:
        symbol_font = gpt_bold
    return font, bold, gpt_font, gpt_bold, symbol_font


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


def _styles(
    font: str, bold: str, gpt_font: str, gpt_bold: str
) -> dict[str, ParagraphStyle]:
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
            spaceBefore=6,
            spaceAfter=3,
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
        "motivation_title": ParagraphStyle(
            "MotivationTitle",
            parent=base,
            fontName=bold,
            fontSize=9.2,
            leading=11.5,
            textColor=colors.HexColor("#C2410C"),
            alignment=TA_LEFT,
            wordWrap="CJK",
        ),
        "motivation_body": ParagraphStyle(
            "MotivationBody",
            parent=base,
            fontName=bold,
            fontSize=11.8,
            leading=16,
            textColor=NAVY_DEEP,
            alignment=TA_LEFT,
            wordWrap="CJK",
        ),
        "gpt_title": ParagraphStyle(
            "GPTTitle",
            parent=base,
            fontName=gpt_bold,
            fontSize=19,
            leading=25,
            textColor=colors.HexColor("#202124"),
            spaceAfter=12,
            wordWrap="CJK",
        ),
        "gpt_section": ParagraphStyle(
            "GPTSection",
            parent=base,
            fontName=gpt_bold,
            fontSize=15.2,
            leading=20,
            textColor=colors.HexColor("#202124"),
            spaceBefore=12,
            spaceAfter=7,
            keepWithNext=True,
            wordWrap="CJK",
        ),
        "gpt_subsection": ParagraphStyle(
            "GPTSubsection",
            parent=base,
            fontName=gpt_bold,
            fontSize=11.8,
            leading=16,
            textColor=colors.HexColor("#202124"),
            spaceBefore=6,
            spaceAfter=3,
            keepWithNext=True,
            wordWrap="CJK",
        ),
        "gpt_quote": ParagraphStyle(
            "GPTQuote",
            parent=base,
            fontName=gpt_bold,
            fontSize=10.7,
            leading=15.5,
            textColor=colors.HexColor("#202124"),
            alignment=TA_LEFT,
            wordWrap="CJK",
        ),
        "gpt_source_title": ParagraphStyle(
            "GPTSourceTitle",
            parent=base,
            fontName=gpt_bold,
            fontSize=8.2,
            leading=10.2,
            textColor=colors.HexColor("#0F5A78"),
            wordWrap="CJK",
        ),
        "gpt_body": ParagraphStyle(
            "GPTBody",
            parent=base,
            fontName=gpt_font,
            fontSize=10.2,
            leading=16,
            textColor=colors.HexColor("#202124"),
            alignment=TA_LEFT,
            spaceAfter=4,
            wordWrap="CJK",
        ),
        "gpt_body_bold": ParagraphStyle(
            "GPTBodyBold",
            parent=base,
            fontName=gpt_bold,
            fontSize=10.4,
            leading=16,
            textColor=colors.HexColor("#202124"),
            alignment=TA_LEFT,
            spaceAfter=4,
            wordWrap="CJK",
        ),
        "gpt_small": ParagraphStyle(
            "GPTSmall",
            parent=base,
            fontName=gpt_font,
            fontSize=7.8,
            leading=9.8,
            textColor=colors.HexColor("#40464F"),
            alignment=TA_LEFT,
            wordWrap="CJK",
        ),
        "gpt_table_header": ParagraphStyle(
            "GPTTableHeader",
            parent=base,
            fontName=gpt_bold,
            fontSize=9.2,
            leading=12,
            textColor=colors.HexColor("#202124"),
            alignment=TA_LEFT,
            wordWrap="CJK",
        ),
        "gpt_table_label": ParagraphStyle(
            "GPTTableLabel",
            parent=base,
            fontName=gpt_font,
            fontSize=9.2,
            leading=12.8,
            textColor=colors.HexColor("#30343B"),
            alignment=TA_LEFT,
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


def _part_banner(part: str, title: str, styles: dict[str, ParagraphStyle], width: float) -> Table:
    table = Table(
        [[_p(part, styles["small_header"]), _p(title, styles["bar"])]],
        colWidths=[width * 0.16, width * 0.84],
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), RED),
                ("BACKGROUND", (1, 0), (1, 0), NAVY),
                ("BOX", (0, 0), (-1, -1), 0.6, NAVY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def _info_table(rows: list[list[object]], widths: list[float], styles: dict[str, ParagraphStyle]) -> Table:
    rendered: list[list[Paragraph]] = []
    for row in rows:
        rendered_row: list[Paragraph] = []
        for index, value in enumerate(row):
            if value is BLANK_CELL:
                rendered_row.append(Paragraph("", styles["body_left"]))
            elif isinstance(value, Paragraph):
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
    website_row = len(rows)
    rows.append(["网站", Paragraph(website_markup, styles["body_left"]), "", ""])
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
    commands.extend(
        [
            ("SPAN", (1, website_row), (3, website_row)),
            ("BACKGROUND", (2, website_row), (3, website_row), colors.white),
        ]
    )
    table.setStyle(TableStyle(commands))
    return table


MESSAGE_MARKER_RE = re.compile(r"(?i)^\s*(?:message|留言|留言内容)\s*[:：]\s*(.*)$")
MAIL_METADATA_RE = re.compile(
    r"(?i)^\s*(?:name|e-?mail|email|phone|country|from|姓名|电子邮箱|电子邮件|邮箱|电话|国家|来源|来源页面)\s*[:：]"
)


def _message_only(value: object) -> str:
    lines = str(value or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    message_lines: list[str] = []
    marker_found = False
    for line in lines:
        marker = MESSAGE_MARKER_RE.match(line)
        if marker:
            marker_found = True
            inline_message = marker.group(1).strip()
            if inline_message:
                message_lines.append(inline_message)
            continue
        if marker_found:
            if MAIL_METADATA_RE.match(line):
                break
            message_lines.append(line)
    if not marker_found:
        message_lines = [line for line in lines if not MAIL_METADATA_RE.match(line)]
    cleaned = "\n".join(message_lines).strip()
    return cleaned or "待确认"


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
    rows: list[list[object]] = [[_p("一、客户邮件原文与中文译文", styles["bar"]), ""]]
    for index, chunk in enumerate(_text_chunks(_message_only(payload["email_body"]))):
        rows.append(
            [
                _p("原文" if index == 0 else "", styles["label"]),
                _p(chunk, styles["body_left"], preserve_newlines=True),
            ]
        )
    for index, chunk in enumerate(_text_chunks(_message_only(payload["email_translation_cn"]))):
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
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _bullets(values: list[object], styles: dict[str, ParagraphStyle]) -> list[Paragraph]:
    return [Paragraph(f"- {_markup(value)}", styles["body"]) for value in values] or [_p("待确认", styles["body"])]


def _compact_sentences(value: object, limit: int = 220) -> str:
    text = _clean(value)
    sentences = [item.strip() for item in re.split(r"(?<=[。！？.!?])\s*", text) if item.strip()]
    selected: list[str] = []
    for sentence in sentences:
        candidate = " ".join([*selected, sentence])
        if len(candidate) > limit:
            break
        selected.append(sentence)
        if len(selected) == 2:
            break
    if selected:
        return " ".join(selected)
    return text[: limit - 3].rstrip() + "..." if len(text) > limit else text


def _reply_suggestion(payload: dict[str, object]) -> str:
    explicit = payload.get("ai_reply_suggestion")
    if explicit:
        if isinstance(explicit, list):
            return _compact_sentences("；".join(_clean(item) for item in explicit), 120)
        return _compact_sentences(explicit, 120)
    products = "、".join(_clean(item) for item in list(payload.get("products") or []))
    subject = products or "所需设备"
    return f"24小时内确认收到客户关于{subject}的询盘，并说明可提供针对性方案。"


def _demand_keywords(payload: dict[str, object]) -> str:
    values = list(payload.get("demand_keywords") or [])
    if not values:
        values = [*list(payload.get("products") or []), *list(payload.get("demand_points") or [])]
    keywords: list[str] = []
    for value in values:
        keyword = _clean(value)
        if len(keyword) > 24:
            keyword = keyword[:21].rstrip() + "..."
        if keyword not in keywords:
            keywords.append(keyword)
        if len(keywords) == 5:
            break
    return " · ".join(keywords) if keywords else "待确认"


def _demand_overview(payload: dict[str, object]) -> str:
    source = payload.get("demand_summary")
    if not source:
        source = "；".join(_clean(item) for item in list(payload.get("demand_points") or [])[:2])
    summary = _compact_sentences(source or "待确认", 150)
    return f"需求概述：{summary}\n要点：{_demand_keywords(payload)}"


def _customer_questions(payload: dict[str, object]) -> list[str]:
    explicit = payload.get("customer_questions")
    if isinstance(explicit, list):
        candidates = [_clean(item) for item in explicit if str(item or "").strip()]
    elif str(explicit or "").strip():
        candidates = [
            item.strip()
            for item in re.split(r"\n+|(?<=[？?])\s*", str(explicit))
            if item.strip()
        ]
    else:
        context = " ".join(
            [
                *[_clean(item) for item in list(payload.get("products") or [])],
                _clean(payload.get("demand_summary"), ""),
                *[_clean(item) for item in list(payload.get("demand_points") or [])],
            ]
        ).casefold()
        if any(
            token in context
            for token in (
                "spare",
                "part",
                "bearing",
                "gear",
                "roller",
                "备件",
                "配件",
                "零件",
                "轴承",
                "齿轮",
                "托轮",
            )
        ):
            candidates = [
                "原设备制造商、型号、零件号或可核对的图纸是什么？",
                "所需数量、材质、尺寸及当前损坏情况分别是什么？",
                "期望交货时间、收货地点及是否需要加急供货？",
            ]
        elif any(
            token in context
            for token in (
                "plant",
                "line",
                "kiln",
                "grinding",
                "cement",
                "lime",
                "生产线",
                "工厂",
                "回转窑",
                "粉磨",
                "水泥",
                "石灰",
            )
        ):
            candidates = [
                "原料种类、主要成分、含水率和进料粒度分别是多少？",
                "目标产能、成品规格及质量指标是什么？",
                "项目地点、电源燃料条件、供货范围和计划投产时间是什么？",
            ]
        else:
            candidates = [
                "最终业主、项目地点和当前采购阶段分别是什么？",
                "所需设备的处理能力、物料条件和目标产品规格是什么？",
                "期望供货范围、预算节点和计划交付时间是什么？",
            ]
    questions: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        question = re.sub(r"^\s*(?:[-•]|\d+[.、])\s*", "", _clean(candidate)).strip()
        if not question.endswith(("？", "?")):
            question += "？"
        key = re.sub(r"\s+", "", question).casefold()
        if key in seen:
            continue
        seen.add(key)
        questions.append(question)
        if len(questions) == 4:
            break
    return questions


def _follow_up_reply(payload: dict[str, object]) -> str:
    suggestion = _reply_suggestion(payload)
    questions = "\n".join(
        f"{index}. {question}"
        for index, question in enumerate(_customer_questions(payload), start=1)
    )
    return (
        f"跟进动作：{suggestion}\n"
        "回复重点：围绕技术边界、现场条件和采购计划确认关键信息。\n"
        f"需询问客户的问题：\n{questions}"
    )


def _demand_follow_up_table(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> Table:
    rows = [
        [_p("客户需求与跟进建议", styles["bar"]), ""],
        [
            _p("需求分析与要点速览", styles["label"]),
            _p(_demand_overview(payload), styles["body_left"], preserve_newlines=True),
        ],
        [
            _p("跟进与回复建议", styles["label"]),
            _p(_follow_up_reply(payload), styles["body_left"], preserve_newlines=True),
        ],
    ]
    table = Table(rows, colWidths=[width * 0.22, width * 0.78], hAlign="LEFT")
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


def _score_stars(score: object, total_score: object) -> int:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*", str(score or ""))
    if match and float(match.group(2)) > 0:
        ratio = float(match.group(1)) / float(match.group(2))
    else:
        try:
            ratio = float(total_score) / 100
        except (TypeError, ValueError):
            ratio = 0.6
    return max(1, min(5, int(ratio * 5 + 0.5)))


def _score_dashboard(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> Table:
    grade = _clean(payload.get("grade"))
    score = payload.get("grade_score")
    score_text = f"{score}/100" if score is not None else "待确认"
    rows: list[list[Paragraph]] = [
        [
            _p(grade, styles["small_header"]),
            _p(f"{grade} 综合独立评分 {score_text}", styles["small_bold"]),
        ]
    ]
    score_rows = list(payload.get("score_breakdown") or [])
    if not score_rows:
        score_rows = [
            {"dimension": dimension, "score": None}
            for dimension in ("需求清晰度", "项目匹配度", "跟进优先度", "背景可信度")
        ]
    for item in score_rows:
        stars = _score_stars(item.get("score"), score)
        icons = "★" * stars + "☆" * (5 - stars)
        dimension = _clean(item.get("dimension"))
        rows.append(
            [
                _p(dimension, styles["label"]),
                _p(f"{dimension}：{stars}星　{icons}", styles["body_left"]),
            ]
        )
    table = Table(rows, colWidths=[width * 0.22, width * 0.78], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), RED),
                ("BACKGROUND", (1, 0), (1, 0), PALE_ORANGE),
                ("BACKGROUND", (0, 1), (0, -1), LIGHT_BLUE),
                ("GRID", (0, 0), (-1, -1), 0.45, NAVY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _motivation_message(payload: dict[str, object]) -> str:
    if payload.get("motivation_message"):
        return _clean(payload["motivation_message"])
    return {
        "AA": "优质机会更需要快速而专业的响应，把握首次沟通窗口，推动项目尽快进入技术澄清。",
        "A": "客户基础与需求匹配度较好，及时回应并补齐关键参数，就能让机会向前一步。",
        "B": "现有信息已经形成明确的跟进抓手，持续专业沟通会让项目轮廓越来越清晰。",
        "C": "每一次高质量澄清都在增加有效信息，稳步跟进也可能发现新的合作机会。",
    }[_clean(payload.get("grade"))]


def _footer_motivation(payload: dict[str, object]) -> str:
    if payload.get("footer_motivation"):
        return _compact_sentences(payload["footer_motivation"], 52)
    return {
        "AA": "优质机会，贵在快速响应与专业推进。",
        "A": "把专业做到前面，让信任在每次沟通中累积。",
        "B": "抓住关键信息，稳步推进每一次有效沟通。",
        "C": "认真回应每项需求，也是在积累下一次机会。",
    }[_clean(payload.get("grade"))]


def _motivation_card(message: str, styles: dict[str, ParagraphStyle], width: float) -> Table:
    card_content = [
        _p("销售寄语", styles["motivation_title"]),
        Spacer(1, 1.2 * mm),
        _p(message, styles["motivation_body"]),
    ]
    table = Table(
        [["", card_content]],
        colWidths=[3.2 * mm, width * 0.81],
        hAlign="CENTER",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#EA580C")),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#F7FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#D8E2EC")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 11),
                ("RIGHTPADDING", (1, 0), (1, 0), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return table


CHINESE_SECTION_NUMBERS = (
    "一",
    "二",
    "三",
    "四",
    "五",
    "六",
    "七",
    "八",
    "九",
    "十",
    "十一",
)


def _symbol_markup(symbol: str, symbol_font: str) -> str:
    return (
        f'<font name="{html.escape(symbol_font, quote=True)}" color="#D97706">'
        f"{html.escape(symbol)}</font>"
    )


def _gpt_section(
    number: int,
    title: str,
    styles: dict[str, ParagraphStyle],
    *,
    symbol: str = "",
    symbol_font: str = "OKKI-SYMBOL",
) -> Paragraph:
    prefix = f"{_symbol_markup(symbol, symbol_font)}　" if symbol else ""
    return Paragraph(
        f"{prefix}{CHINESE_SECTION_NUMBERS[number - 1]}、{html.escape(title)}",
        styles["gpt_section"],
    )


def _value_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [_clean(item) for item in value if str(item or "").strip()]
    if str(value or "").strip():
        return [_clean(value)]
    return []


def _sentence_list(value: object) -> list[str]:
    return [
        item.strip()
        for item in re.split(r"(?<=[。！？.!?])\s*", _clean(value))
        if item.strip()
    ]


def _display_width(value: str) -> int:
    return sum(
        2 if unicodedata.east_asian_width(char) in "WFA" else 1
        for char in value
    )


def _wrap_display_width(value: str, max_width: int) -> list[str]:
    """Wrap only after semantic punctuation; never cut a phrase by character count."""
    lines: list[str] = []
    current = ""
    normalized = re.sub(r"\s+", " ", value.strip())
    units = [
        item.strip()
        for item in re.split(r"(?<=[、，,；;：:。！？!?])", normalized)
        if item.strip()
    ]
    for unit in units:
        separator = " " if current and current[-1].isascii() and unit[0].isascii() else ""
        candidate = f"{current}{separator}{unit}" if current else unit
        if current and _display_width(candidate) > max_width:
            lines.append(current)
            current = unit
        else:
            current = candidate
    if current:
        lines.append(current)
    return [line for line in lines if line]


def _core_lines(
    value: object,
    *,
    max_lines: int = 2,
    max_width: int = 56,
) -> list[str]:
    lines: list[str] = []
    values = _value_list(value)
    for text in values:
        paragraphs = [item.strip() for item in re.split(r"\n+", text) if item.strip()]
        for paragraph in paragraphs:
            lines.extend(_wrap_display_width(paragraph, max_width))
            if len(lines) >= max_lines:
                break
        if len(lines) >= max_lines:
            break
    return lines[:max_lines] or ["待确认"]


def _short_text(value: object, *, max_sentences: int = 2, max_chars: int = 56) -> str:
    return "\n".join(
        _core_lines(value, max_lines=max_sentences, max_width=max_chars)
    )


def _compact_items(
    values: list[object],
    *,
    limit: int = 5,
    max_chars: int = 100,
    max_lines: int = 2,
) -> list[str]:
    selected: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = "\n".join(
            _core_lines(value, max_lines=max_lines, max_width=max_chars)
        )
        key = re.sub(r"\s+", "", text).casefold()
        if not key or key in seen or text == "待确认":
            continue
        seen.add(key)
        selected.append(text)
        if len(selected) >= limit:
            break
    return selected


def _gpt_bullet(
    value: object,
    styles: dict[str, ParagraphStyle],
    *,
    label: str = "",
) -> Paragraph:
    label_markup = f"<b>{html.escape(label)}：</b>" if label else ""
    value_markup = html.escape(_clean(value)).replace("\n", "<br/>")
    return Paragraph(
        f"•　{label_markup}{value_markup}",
        styles["gpt_body"],
    )


def _gpt_key_line(
    symbol: str,
    label: str,
    value: object,
    styles: dict[str, ParagraphStyle],
    symbol_font: str,
) -> Paragraph:
    value_markup = html.escape(_clean(value)).replace("\n", "<br/>")
    return Paragraph(
        f"{_symbol_markup(symbol, symbol_font)}　<b>{html.escape(label)}：</b>"
        f"{value_markup}",
        styles["gpt_body"],
    )


def _gpt_bullets(values: list[object], styles: dict[str, ParagraphStyle]) -> list[Paragraph]:
    return [_gpt_bullet(item, styles) for item in values] or [
        _p("公开信息有限，建议后续核验。", styles["gpt_body"])
    ]


def _gpt_company_table(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> Table:
    profile = payload["company_profile"]
    supply_chain = payload.get("report_audience") == "supply_chain"
    rows: list[list[object]] = [["项目", "信息"]]
    if supply_chain:
        rows.extend(
            [
                ["客户代号", payload.get("company_name")],
                ["注册地/国家", profile.get("country") or payload.get("country")],
                ["公司形式", profile.get("legal_form")],
                ["登记行业", profile.get("registered_industry")],
            ]
        )
    else:
        registration_label = profile.get("registration_label") or "工商注册号"
        website_url = _safe_url(profile.get("website_url"))
        website_label = _clean(profile.get("website_label"))
        website: object = website_label
        if website_url:
            website = Paragraph(
                f'<a href="{html.escape(website_url, quote=True)}" color="#0F5A78">'
                f"{html.escape(website_label)}</a>",
                styles["gpt_body"],
            )
        main_business = Paragraph(
            "<br/>".join(
                html.escape(item)
                for item in _core_lines(
                    profile.get("main_business") or profile.get("registered_industry"),
                    max_lines=2,
                    max_width=54,
                )
            ),
            styles["gpt_table_label"],
        )
        candidate_rows: list[list[object]] = [
            ["公司名称", profile.get("full_name") or payload.get("company_name")],
            ["简称", profile.get("short_name")],
            ["注册地/国家", profile.get("country") or payload.get("country")],
            ["所在地", profile.get("location")],
            ["公司类型", profile.get("legal_form")],
            ["注册区域", profile.get("registration_area")],
            ["成立时间", profile.get("established_at")],
            ["公司性质", profile.get("company_nature")],
            [registration_label, profile.get("registration_no")],
            ["主营业务", main_business],
            ["员工规模", profile.get("employee_scale")],
            ["官网", website],
        ]
        rows.extend(
            row
            for row in candidate_rows
            if isinstance(row[1], Paragraph) or _clean(row[1])
        )
    rendered: list[list[Paragraph]] = []
    for row_index, row in enumerate(rows):
        rendered_row: list[Paragraph] = []
        for col_index, value in enumerate(row):
            if isinstance(value, Paragraph):
                rendered_row.append(value)
            elif row_index == 0:
                rendered_row.append(_p(value, styles["gpt_table_header"]))
            else:
                rendered_row.append(
                    _p(
                        value,
                        styles["gpt_table_header"]
                        if col_index == 0
                        else styles["gpt_table_label"],
                    )
                )
        rendered.append(rendered_row)
    table = Table(rendered, colWidths=[width * 0.24, width * 0.76], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F5F6F7")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E1E3E6")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return table


def _gpt_positioning(payload: dict[str, object]) -> list[str]:
    explicit = _value_list(payload.get("company_positioning"))
    if explicit:
        return explicit
    profile = payload["company_profile"]
    company = _clean(profile.get("full_name") or payload.get("company_name"))
    statements = [
        f"{company}的公开登记行业为{_clean(profile.get('registered_industry'))}。"
        f"公司形式为{_clean(profile.get('legal_form'))}，所在地为{_clean(profile.get('location') or profile.get('country') or payload.get('country'))}。"
    ]
    role_sentence = next(
        (
            sentence
            for sentence in _sentence_list(payload.get("research_summary"))
            if any(word in sentence for word in ("制造", "运营", "贸易", "EPC", "代理", "服务商", "中间商"))
        ),
        "",
    )
    if role_sentence:
        statements.append(role_sentence)
    return statements


def _gpt_operating_evidence(payload: dict[str, object]) -> list[str]:
    explicit = _value_list(payload.get("business_scope"))
    if explicit:
        return explicit
    return [_clean(item.get("claim")) for item in list(payload.get("evidence") or [])[:5]]


def _score_basis(payload: dict[str, object], dimensions: tuple[str, ...]) -> list[str]:
    values: list[str] = []
    for item in list(payload.get("score_breakdown") or []):
        dimension = _clean(item.get("dimension"))
        if any(expected in dimension for expected in dimensions):
            values.append(f"{dimension}：{_clean(item.get('basis'))}")
    return values


def _gpt_risk_cards(
    risks: list[object], width: float, styles: dict[str, ParagraphStyle]
) -> list[Table]:
    cards: list[Table] = []
    for index, risk in enumerate(risks, start=1):
        text = _clean(risk)
        parts = re.split(r"[:：]", text, maxsplit=1)
        title = parts[0].strip() if len(parts) == 2 else f"风险事项 {index}"
        body = parts[1].strip() if len(parts) == 2 else text
        content = [_p(title, styles["gpt_subsection"]), _p(body, styles["body_left"])]
        table = Table([[content]], colWidths=[width], hAlign="LEFT")
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), PALE_ORANGE),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.2, colors.HexColor("#D97706")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        cards.extend([table, Spacer(1, 2 * mm)])
    return cards or [Table([[_p("公开风险信息有限，建议继续核验。", styles["body_left"])]], colWidths=[width])]


def _gpt_score_table(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> Table:
    rows: list[list[Paragraph]] = [
        [_p("项目", styles["small_header"]), _p("评分", styles["small_header"])]
    ]
    for item in list(payload.get("score_breakdown") or []):
        stars = _score_stars(item.get("score"), payload.get("grade_score"))
        icons = "★" * stars + "☆" * (5 - stars)
        rows.append(
            [
                _p(item.get("dimension"), styles["label"]),
                _p(f"{stars}星　{icons}", styles["body_left"]),
            ]
        )
    rows.append(
        [
            _p("综合独立评分", styles["label"]),
            _p(
                f"{_clean(payload.get('grade'))} · {_clean(payload.get('grade_score'), '待确认')}/100",
                styles["body_left"],
            ),
        ]
    )
    table = Table(rows, colWidths=[width * 0.38, width * 0.62], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("BACKGROUND", (0, 1), (0, -1), LIGHT_BLUE),
                ("GRID", (0, 0), (-1, -1), 0.4, NAVY),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _gpt_source_cards(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> list[object]:
    supply_chain = payload.get("report_audience") == "supply_chain"
    cards: list[object] = []
    for index, item in enumerate(list(payload.get("evidence") or []), start=1):
        if supply_chain:
            title_markup = f"F{index}. {_markup(item.get('source_type'))}"
        else:
            url = _safe_url(item.get("url"))
            title = _clean(item.get("title"))
            title_markup = f"F{index}. {_markup(title)}"
            if url:
                title_markup = (
                    f'F{index}. <a href="{html.escape(url, quote=True)}" color="#0F5A78">'
                    f"{html.escape(title)}</a>"
                )
        content: list[object] = [
            Paragraph(title_markup, styles["gpt_source_title"]),
            Spacer(1, 1 * mm),
            _p(f"支持事实：{_clean(item.get('claim'))}", styles["body_left"]),
            _p(
                f"访问日期：{_clean(item.get('accessed_at'))}　|　可信度：{_clean(item.get('reliability'))}",
                styles["small"],
            ),
        ]
        if not supply_chain and _safe_url(item.get("url")):
            content.append(_p(item.get("url"), styles["small"]))
        card = Table([[content]], colWidths=[width], hAlign="LEFT")
        card.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), PALE_BLUE),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.2, NAVY),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        cards.extend([card, Spacer(1, 2 * mm)])
    return cards


def _gpt_cooperation_recommendation(payload: dict[str, object]) -> list[str]:
    explicit = _value_list(payload.get("cooperation_recommendation"))
    if explicit:
        return explicit
    suggestions = [
        sentence
        for sentence in _sentence_list(payload.get("research_summary"))
        if "建议" in sentence
    ]
    if suggestions:
        return suggestions[:2]
    products = "、".join(_clean(item) for item in list(payload.get("products") or []))
    return [f"建议以{products or '本次询盘产品'}的技术澄清和预算级方案切入，在确认交易主体与供货边界后再推进正式报价。"]


def _gpt_final_judgment(payload: dict[str, object]) -> str:
    explicit = _value_list(payload.get("final_judgment"))
    if explicit:
        return " ".join(explicit)
    sentences = _sentence_list(payload.get("research_summary"))
    selected: list[str] = []
    if sentences:
        selected.append(sentences[0])
    limitation = next(
        (sentence for sentence in sentences[1:] if any(word in sentence for word in ("但", "仍", "尚未", "不得"))),
        "",
    )
    recommendation = next((sentence for sentence in sentences if "建议" in sentence), "")
    for sentence in (limitation, recommendation):
        if sentence and sentence not in selected:
            selected.append(sentence)
    return " ".join(selected) or _clean(payload.get("research_summary"))


def _gpt_business_items(payload: dict[str, object]) -> list[str]:
    explicit = _value_list(payload.get("business_scope"))
    if explicit:
        return _compact_items(explicit, limit=5, max_chars=52)
    profile = payload["company_profile"]
    registered = [
        item.strip()
        for item in re.split(
            r"[；;\n]+",
            _clean(profile.get("main_business") or profile.get("registered_industry")),
        )
        if item.strip()
    ]
    return _compact_items(
        registered or ["公开主营业务信息有限，建议后续核验。"],
        limit=5,
        max_chars=52,
    )


def _industry_match_stars(payload: dict[str, object]) -> int:
    item = next(
        (
            row
            for row in list(payload.get("score_breakdown") or [])
            if any(
                label in _clean(row.get("dimension"))
                for label in ("业务匹配", "行业匹配", "行业相关")
            )
        ),
        None,
    )
    if item:
        return _score_stars(item.get("score"), payload.get("grade_score"))
    return _score_stars(None, payload.get("grade_score"))


def _gpt_source_list(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> LongTable:
    supply_chain = payload.get("report_audience") == "supply_chain"
    rows: list[list[Paragraph]] = [
        [
            _p("来源", styles["gpt_table_header"]),
            _p("访问日期", styles["gpt_table_header"]),
            _p("可信度", styles["gpt_table_header"]),
        ]
    ]
    for index, item in enumerate(list(payload.get("evidence") or []), start=1):
        if supply_chain:
            title_markup = f"F{index}. {_markup(item.get('source_type'))}"
        else:
            title = _clean(item.get("title"))
            url = _safe_url(item.get("url"))
            title_markup = f"F{index}. {html.escape(title)}"
            if url:
                title_markup = (
                    f'F{index}. <a href="{html.escape(url, quote=True)}" color="#0F5A78">'
                    f"{html.escape(title)}</a>"
                )
        rows.append(
            [
                Paragraph(title_markup, styles["gpt_source_title"]),
                _p(item.get("accessed_at"), styles["gpt_small"]),
                _p(item.get("reliability"), styles["gpt_small"]),
            ]
        )
    table = LongTable(
        rows,
        colWidths=[width * 0.66, width * 0.15, width * 0.19],
        repeatRows=1,
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F5F6F7")),
                ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#D7DADF")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _gpt_value_score_table(
    payload: dict[str, object], width: float, styles: dict[str, ParagraphStyle]
) -> Table:
    rows: list[list[Paragraph]] = [
        [
            _p("评估项目", styles["gpt_table_header"]),
            _p("星级", styles["gpt_table_header"]),
        ]
    ]
    for item in list(payload.get("score_breakdown") or [])[:6]:
        stars = _score_stars(item.get("score"), payload.get("grade_score"))
        rows.append(
            [
                _p(item.get("dimension"), styles["gpt_table_label"]),
                _p("★" * stars + "☆" * (5 - stars), styles["gpt_table_label"]),
            ]
        )
    if len(rows) == 1:
        stars = _score_stars(None, payload.get("grade_score"))
        rows.append(
            [
                _p("综合评价", styles["gpt_table_label"]),
                _p("★" * stars + "☆" * (5 - stars), styles["gpt_table_label"]),
            ]
        )
    table = Table(rows, colWidths=[width * 0.68, width * 0.32], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F5F6F7")),
                ("BOX", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7DADF")),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D7DADF")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _gpt_part2_story(
    payload: dict[str, object],
    width: float,
    styles: dict[str, ParagraphStyle],
    symbol_font: str,
) -> list[object]:
    profile = payload["company_profile"]
    company = _clean(profile.get("full_name") or payload.get("company_name"))
    country = _clean(profile.get("country") or payload.get("country"))
    story: list[object] = [
        _p(f"{company} 公司背景调查（{country}）", styles["gpt_title"]),
        _gpt_section(1, "公司基本信息", styles),
        _gpt_company_table(payload, width, styles),
        _gpt_section(2, "公司定位", styles),
    ]
    positioning_source = payload.get("company_positioning") or profile.get(
        "registered_industry"
    )
    story.extend(
        _p(line, styles["gpt_body"])
        for line in _core_lines(positioning_source, max_lines=3, max_width=52)
    )

    story.append(_gpt_section(3, "主要产品及范围", styles))
    story.extend(_gpt_bullets(_gpt_business_items(payload), styles))

    stars = _industry_match_stars(payload)
    star_text = "★" * stars + "☆" * (5 - stars)
    fit_summary = payload.get("industry_relevance") or payload.get("demand_summary")
    story.extend(
        [
            _gpt_section(4, "行业能力分析", styles),
            _gpt_key_line(
                "★",
                "行业相关性",
                star_text,
                styles,
                symbol_font,
            ),
        ]
    )
    story.extend(
        _p(line, styles["gpt_body"])
        for line in _core_lines(fit_summary, max_lines=3, max_width=52)
    )
    products = _compact_items(
        [f"本次需求：{_clean(item)}" for item in list(payload.get("products") or [])],
        limit=4,
        max_chars=48,
    )
    story.extend(_gpt_bullets(products, styles))

    story.append(
        _gpt_section(
            5,
            "股东及管理团队信息",
            styles,
            symbol="✅",
            symbol_font=symbol_font,
        )
    )
    shareholders = _value_list(payload.get("shareholders"))
    story.append(_p("股东信息", styles["gpt_subsection"]))
    story.extend(
        _gpt_bullets(
            _compact_items(shareholders, limit=3, max_chars=52)
            if shareholders
            else ["公开信息有限，建议后续核验。"],
            styles,
        )
    )
    story.append(_p("管理团队与主体核验", styles["gpt_subsection"]))
    if payload.get("identity_summary"):
        story.extend(
            _p(line, styles["gpt_body"])
            for line in _core_lines(
                payload.get("identity_summary"), max_lines=2, max_width=52
            )
        )
    verified = _compact_items(
        [
            *_value_list(payload.get("management_team")),
            *list(payload.get("identity_points") or []),
        ],
        limit=4,
        max_chars=52,
    )
    story.extend(_gpt_bullets(verified, styles))

    story.append(_gpt_section(6, "区域市场价值分析", styles))
    regional = _value_list(payload.get("regional_value"))
    regional_items = regional or [
        f"本次机会所在市场：{country}",
        "公开区域市场价值信息有限，建议后续继续核验。",
    ]
    story.extend(
        _gpt_bullets(
            _compact_items(regional_items, limit=4, max_chars=52), styles
        )
    )

    story.append(
        _gpt_section(
            7,
            "风险分析",
            styles,
            symbol="⚠",
            symbol_font=symbol_font,
        )
    )
    risks = list(payload.get("risk_notes") or [])[:4]
    for risk in risks or ["公开风险信息有限：建议继续核验。"]:
        parts = re.split(r"[:：]", _clean(risk), maxsplit=1)
        if len(parts) == 2:
            story.append(_p(parts[0], styles["gpt_subsection"]))
            story.append(
                _gpt_bullet(
                    "\n".join(_core_lines(parts[1], max_lines=2, max_width=48)),
                    styles,
                )
            )
        else:
            story.append(
                _gpt_bullet(
                    "\n".join(_core_lines(risk, max_lines=2, max_width=48)),
                    styles,
                )
            )

    story.append(
        _gpt_section(
            8,
            "合作价值评估分析",
            styles,
            symbol="★",
            symbol_font=symbol_font,
        )
    )
    story.extend(
        [
            _gpt_key_line(
                "★",
                "综合独立评分",
                f"{_clean(payload.get('grade'))} {_clean(payload.get('grade_score'))}/100",
                styles,
                symbol_font,
            ),
            _gpt_value_score_table(payload, width, styles),
        ]
    )

    story.append(
        _gpt_section(
            9,
            "建议下一步动作",
            styles,
            symbol="◎",
            symbol_font=symbol_font,
        )
    )
    cooperation = " ".join(_gpt_cooperation_recommendation(payload))
    story.extend(
        _p(line, styles["gpt_body"])
        for line in _core_lines(cooperation, max_lines=2, max_width=52)
    )
    next_actions = _value_list(payload.get("next_actions")) or _value_list(payload.get("follow_up"))
    for index, item in enumerate(
        _compact_items(next_actions, limit=4, max_chars=48), start=1
    ):
        story.append(
            _p(f"{index}. {item}", styles["gpt_body"], preserve_newlines=True)
        )

    story.extend(
        [
            Spacer(1, 2 * mm),
            _p(
                "本报告基于公开证据与本次邮件生成；未核验字段仍需业务跟进确认。",
                styles["gpt_small"],
            ),
            _gpt_section(10, "公开信息来源", styles),
            _p(
                "详细支持事实保留在研究记录中；以下为本报告使用的公开来源。",
                styles["gpt_small"],
            ),
            Spacer(1, 1.5 * mm),
            _gpt_source_list(payload, width, styles),
        ]
    )
    return story


def _page(
    canvas,
    doc,
    *,
    title: str,
    mail_id: str,
    font: str,
    subject: str,
    footer_motivation: str,
) -> None:
    canvas.saveState()
    canvas.setTitle(title)
    canvas.setAuthor("AGICO GROUP")
    canvas.setSubject(subject)
    canvas.setKeywords(f"mail_id={mail_id}")
    canvas.setFont(font, 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawCentredString(A4[0] / 2, 9.5 * mm, footer_motivation)
    canvas.drawString(doc.leftMargin, 5.5 * mm, "AGICO GROUP · 内部业务使用")
    canvas.drawRightString(A4[0] - doc.rightMargin, 5.5 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


def build_report(payload: dict[str, object], output: Path, font_path: Path | None = None) -> None:
    _validate_payload(payload)
    if output.suffix.lower() != ".pdf":
        raise ValueError("output must use .pdf")
    payload = _visible_payload(payload)
    font, bold, gpt_font, gpt_bold, symbol_font = _register_fonts(font_path)
    styles = _styles(font, bold, gpt_font, gpt_bold)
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
        bottomMargin=16 * mm,
        title=title,
        author="AGICO GROUP",
        subject=report_subject,
    )
    width = A4[0] - doc.leftMargin - doc.rightMargin
    profile = payload["company_profile"]
    story: list[object] = []

    badge = Table([[_p(payload["grade"], ParagraphStyle("Badge", parent=styles["bar"], fontName=bold, fontSize=14, leading=17))]], colWidths=[11 * mm], rowHeights=[11 * mm], hAlign="LEFT")
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), RED), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.extend([badge, Spacer(1, 2 * mm), _p(title, styles["title"])])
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
    story.extend([utility, Spacer(1, 2 * mm), _section_bar(card_title, styles, width)])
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
            ["业务员签字", BLANK_CELL, "财务审核", BLANK_CELL],
            ["审批结果", BLANK_CELL, "领导签字", BLANK_CELL],
        ]
    )
    card_table = _info_table(
        card_rows,
        [width * 0.14, width * 0.46, width * 0.15, width * 0.25],
        styles,
    )
    if not supply_chain:
        card_table.setStyle(
            TableStyle(
                [
                    ("TOPPADDING", (0, 3), (-1, 4), 6),
                    ("BOTTOMPADDING", (0, 3), (-1, 4), 6),
                ]
            )
        )
    story.append(card_table)
    story.extend(
        [
            Spacer(1, 1 * mm),
            _inquiry_table(payload, width, styles),
            Spacer(1, 2 * mm),
            _demand_follow_up_table(payload, width, styles),
            _p("客户整体评分", styles["section"]),
            _score_dashboard(payload, width, styles),
            Spacer(1, 1 * mm),
            _motivation_card(_motivation_message(payload), styles, width),
        ]
    )
    story.extend(
        [PageBreak(), *_gpt_part2_story(payload, width, styles, symbol_font)]
    )

    footer_motivation = _footer_motivation(payload)
    on_page = lambda canvas, document: _page(
        canvas,
        document,
        title=title,
        mail_id=str(payload["mail_id"]),
        font=font,
        subject=report_subject,
        footer_motivation=footer_motivation,
    )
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
