"""Reusable dual-mode PPTX builder helpers (executive-monochrome & modern-polished).

Intended to be imported by slide build scripts executed via:
    uv run --with python-pptx --with pillow --with lxml python build.py
"""

from __future__ import annotations

from pathlib import Path
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"

FONT_CN = "微软雅黑"
FONT_NUM = "Bahnschrift"
FONT_LATIN = "Segoe UI"

# Mode A: Executive Monochrome (Restrained JSTI Blue Ladder + single alert red)
PALETTE_EXECUTIVE = {
    "primary": RGBColor(0x00, 0x4F, 0xA2),      # Royal Blue (#004FA2)
    "navy": RGBColor(0x1F, 0x49, 0x7D),         # Deep Navy (#1F497D)
    "navy_dark": RGBColor(0x0E, 0x28, 0x41),    # Ink Navy (#0E2841)
    "navy_cell": RGBColor(0x16, 0x3C, 0x6B),
    "navy_bar": RGBColor(0x10, 0x2E, 0x54),
    "sky": RGBColor(0x11, 0x8C, 0xCF),
    "sky_light": RGBColor(0x8F, 0xCC, 0xFF),
    "ice": RGBColor(0xE8, 0xF0, 0xF9),
    "ice_deep": RGBColor(0xDA, 0xE3, 0xF5),
    "gray_bg": RGBColor(0xF3, 0xF5, 0xF8),
    "border": RGBColor(0xC8, 0xD7, 0xEA),
    "border_gray": RGBColor(0xD6, 0xDC, 0xE5),
    "white": RGBColor(0xFF, 0xFF, 0xFF),
    "ink": RGBColor(0x24, 0x29, 0x2E),
    "muted": RGBColor(0x52, 0x4E, 0x4E),
    "foot": RGBColor(0x6B, 0x72, 0x80),
    "alert": RGBColor(0xC0, 0x00, 0x00),        # Strictly for risk/pain slide only
    "alert_bg": RGBColor(0xFD, 0xED, 0xEB),
    "alert_bd": RGBColor(0xEE, 0xB8, 0xB3),
}

# Mode B: Modern Polished (Tech Blue + semantic Red / Teal / Amber)
PALETTE_MODERN = {
    "primary": RGBColor(0x00, 0x66, 0xB3),
    "navy": RGBColor(0x00, 0x2D, 0x62),
    "ocean": RGBColor(0x0A, 0x2E, 0x5C),
    "cyan": RGBColor(0x00, 0xA0, 0xE9),
    "soft_bg": RGBColor(0xF4, 0xF8, 0xFC),
    "ice": RGBColor(0xEA, 0xF3, 0xFC),
    "border": RGBColor(0xD5, 0xE3, 0xF2),
    "border_strong": RGBColor(0xB6, 0xCE, 0xE8),
    "white": RGBColor(0xFF, 0xFF, 0xFF),
    "ink": RGBColor(0x1E, 0x29, 0x3B),
    "muted": RGBColor(0x47, 0x55, 0x69),
    "foot": RGBColor(0x64, 0x74, 0x8B),
    "red": RGBColor(0xD9, 0x48, 0x3B),
    "red_bg": RGBColor(0xFD, 0xF1, 0xF0),
    "red_bd": RGBColor(0xF4, 0xC7, 0xC3),
    "teal": RGBColor(0x0D, 0x94, 0x88),
    "teal_dark": RGBColor(0x0F, 0x76, 0x6E),
    "teal_bg": RGBColor(0xE8, 0xF8, 0xF5),
    "teal_bd": RGBColor(0xA7, 0xE3, 0xDC),
    "amber": RGBColor(0xD9, 0x77, 0x06),
    "amber_bg": RGBColor(0xFE, 0xF7, 0xE6),
    "amber_bd": RGBColor(0xF6, 0xD8, 0x9C),
}


def load_clean_template(template_path: Path | str) -> Presentation:
    """Open an official template PPTX and safely drop existing sample slides."""
    prs = Presentation(str(template_path))
    for i in range(len(prs.slides) - 1, -1, -1):
        r_id = prs.slides._sldIdLst[i].rId
        prs.part.drop_rel(r_id)
        del prs.slides._sldIdLst[i]
    return prs


def set_shadow(shape, blur: int = 50800, dist: int = 19050, alpha: int = 7500, color: str = "0E2841") -> None:
    """Attach subtle OOXML outer shadow to a shape."""
    sp_pr = shape._element.spPr
    for old in sp_pr.findall(f"{{{NS_A}}}effectLst"):
        sp_pr.remove(old)
    effect_lst = etree.SubElement(sp_pr, f"{{{NS_A}}}effectLst")
    outer = etree.SubElement(
        effect_lst,
        f"{{{NS_A}}}outerShdw",
        blurRad=str(blur),
        dist=str(dist),
        dir="5400000",
        algn="tl",
        rotWithShape="0",
    )
    srgb = etree.SubElement(outer, f"{{{NS_A}}}srgbClr", val=color)
    etree.SubElement(srgb, f"{{{NS_A}}}alpha", val=str(alpha))


def set_gradient(shape, c1_hex: str, c2_hex: str, angle_deg: int = 0) -> None:
    """Apply a clean two-stop linear gradient fill to a shape."""
    sp_pr = shape._element.spPr
    for tag in ("noFill", "solidFill", "gradFill"):
        for old in sp_pr.findall(f"{{{NS_A}}}{tag}"):
            sp_pr.remove(old)
    grad = etree.SubElement(sp_pr, f"{{{NS_A}}}gradFill", rotWithShape="1")
    gs_lst = etree.SubElement(grad, f"{{{NS_A}}}gsLst")
    gs1 = etree.SubElement(gs_lst, f"{{{NS_A}}}gs", pos="0")
    etree.SubElement(gs1, f"{{{NS_A}}}srgbClr", val=c1_hex)
    gs2 = etree.SubElement(gs_lst, f"{{{NS_A}}}gs", pos="100000")
    etree.SubElement(gs2, f"{{{NS_A}}}srgbClr", val=c2_hex)
    etree.SubElement(grad, f"{{{NS_A}}}lin", ang=str(int(angle_deg * 60000)), scaled="1")


def set_dash(shape, style: str = "dash") -> None:
    """Set dashed outline preset on a shape."""
    ln = shape._element.spPr.find(f"{{{NS_A}}}ln")
    if ln is not None:
        for old in ln.findall(f"{{{NS_A}}}prstDash"):
            ln.remove(old)
        etree.SubElement(ln, f"{{{NS_A}}}prstDash", val=style)


def set_radius(shape, val: float = 0.025) -> None:
    """Adjust rounded-rectangle corner radius."""
    if shape.adjustments and len(shape.adjustments) > 0:
        shape.adjustments[0] = val


def add_rect(
    slide, x: float, y: float, w: float, h: float,
    fill: RGBColor | None = RGBColor(0xFF, 0xFF, 0xFF),
    line: RGBColor | None = None, lw: float = 1.0,
    radius: float | None = None, shadow: bool = False, name: str | None = None,
):
    """Add a rectangle or rounded rectangle with optional border and soft shadow."""
    stype = MSO_SHAPE.ROUNDED_RECTANGLE if radius is not None else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(stype, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        sh.name = name
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(lw)
    if radius is not None:
        set_radius(sh, radius)
    if shadow:
        set_shadow(sh)
    sh.text_frame.word_wrap = False
    return sh


def add_tag(
    slide, x: float, y: float, w: float, h: float, text: str,
    fill: RGBColor, text_color: RGBColor, line: RGBColor | None = None,
    pt: float = 10.5, bold: bool = True, font: str = FONT_CN, radius: float = 0.08,
):
    """Add a crisp label/badge tag (square-ish in Mode A, pill radius=0.5 in Mode B)."""
    sh = add_rect(slide, x, y, w, h, fill=fill, line=line, lw=0.9 if line else 0, radius=radius)
    tf = sh.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = Pt(4)
    tf.margin_top = tf.margin_bottom = Pt(0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(pt)
    r.font.bold = bold
    r.font.color.rgb = text_color
    return sh


def add_text(
    slide, x: float, y: float, w: float, h: float, text: str,
    pt: float = 12, color: RGBColor = RGBColor(0x24, 0x29, 0x2E),
    bold: bool = False, font: str = FONT_CN, align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP, wrap: bool = True, line_spacing: float = 1.22, name: str | None = None,
):
    """Add a zero-margin multi-line textbox with consistent typography."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Pt(0)
    tf.vertical_anchor = anchor
    for idx, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        if line_spacing:
            p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.name = font
        r.font.size = Pt(pt)
        r.font.bold = bold
        r.font.color.rgb = color
    return tb


def add_arrow(slide, x: float, y: float, w: float, h: float, fill: RGBColor, direction: str = "right"):
    """Add a clean directional block arrow."""
    stype = MSO_SHAPE.RIGHT_ARROW if direction == "right" else MSO_SHAPE.LEFT_ARROW
    sh = slide.shapes.add_shape(stype, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    sh.line.fill.background()
    if sh.adjustments and len(sh.adjustments) >= 2:
        sh.adjustments[0] = 0.55
        sh.adjustments[1] = 0.42
    return sh


def add_header_bar(
    slide, badge: str, title: str, subtitle: str, page_idx: int, total: int,
    palette: dict, project_label: str = "", mode: str = "executive",
) -> None:
    """Render standard slide header safe below an official top banner (y >= 0.86 in)."""
    is_exec = mode == "executive"
    tag_radius = 0.06 if is_exec else 0.5
    title_color = palette.get("navy_dark", palette["navy"])
    add_tag(
        slide, 0.55, 0.88, 1.32, 0.27, badge,
        palette["ice"], palette["primary"], line=palette["border"],
        pt=10.5, bold=True, radius=tag_radius,
    )
    if project_label:
        add_text(slide, 2.00, 0.86, 10.75, 0.30, project_label, pt=10.5, color=palette["foot"], anchor=MSO_ANCHOR.MIDDLE)
    add_text(slide, 0.55, 1.18, 12.23, 0.44, title, pt=25.5, color=title_color, bold=True, anchor=MSO_ANCHOR.MIDDLE, wrap=False)
    add_text(slide, 0.55, 1.62, 12.23, 0.26, subtitle, pt=12.5, color=palette["muted"], anchor=MSO_ANCHOR.MIDDLE, wrap=False)
    add_text(
        slide, 11.75, 7.02, 1.03, 0.24,
        f"{page_idx:02d} / {total:02d}", pt=9.5, color=palette["foot"], bold=True,
        font=FONT_NUM, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE,
    )


def add_numbered_card(
    slide, x: float, y: float, w: float, h: float,
    num: str, title: str, desc: str, palette: dict,
) -> None:
    """Mode A signature component: ice-blue card + royal blue square badge + white inner text box."""
    add_rect(slide, x, y, w, h, fill=palette["ice"], line=palette["border"], lw=0.9, radius=0.02, shadow=True)
    add_tag(slide, x + 0.18, y + 0.18, 0.42, 0.42, num, palette["primary"], palette["white"], pt=13.5, bold=True, font=FONT_NUM, radius=0.04)
    add_text(slide, x + 0.70, y + 0.17, w - 0.84, 0.44, title, pt=13.5, color=palette["primary"], bold=True, anchor=MSO_ANCHOR.MIDDLE, wrap=False)
    add_rect(slide, x + 0.18, y + 0.74, w - 0.36, h - 0.92, fill=palette["white"], line=palette["border"], lw=0.7, radius=0.02)
    add_text(slide, x + 0.30, y + 0.82, w - 0.60, h - 1.08, desc, pt=11.2, color=palette["ink"], anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.32)


def set_notes_and_record(slide, records: list[str], title: str, timing: str, body: str, cues: str = "", sources: list[str] | None = None) -> None:
    """Write structured speaker notes onto slide and append matching Markdown block to records."""
    parts = [f"【{title}】{timing}", "", body.strip()]
    if cues:
        parts += ["", "现场提示：" + cues]
    if sources:
        parts += ["", "备查依据：" + "；".join(sources)]
    slide.notes_slide.notes_text_frame.text = "\n".join(parts).strip()

    md = [f"## {title}", "", f"**时间控制**：{timing}", "", body.strip()]
    if cues:
        md += ["", f"> **现场提示**：{cues}"]
    if sources:
        md += ["", "**备查依据**："] + [f"- {s}" for s in sources]
    records.append("\n".join(md))


def export_markdown_script(out_path: Path | str, doc_title: str, subtitle_meta: list[str], records: list[str]) -> None:
    """Write synchronized Markdown speaker script alongside PPTX."""
    header = [f"# {doc_title}", ""] + [f"> {line}" for line in subtitle_meta] + ["", "---", ""]
    Path(out_path).write_text("\n".join(header) + "\n\n---\n\n".join(records), encoding="utf-8")
