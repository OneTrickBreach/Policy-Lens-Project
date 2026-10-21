"""Build the Interaction Walkthrough slide deck (Week 6) from the storyboards.

Run from the repository root, after make_storyboards.py --png:
    uv run --no-project --python 3.12 --with python-pptx==1.0.2 docs/storyboards/make_deck.py

The stories, tags and datasheet entries come from make_storyboards.py, so the
deck and the PNGs never drift apart. Each storyboard row is one slide: the five
panels as an image (png/rows/), and their taglines as editable text below.
Writes PolicyLens_Interaction_Walkthrough.pptx next to this file.
"""

from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_storyboards as sb  # noqa: E402

OUT = HERE / "PolicyLens_Interaction_Walkthrough.pptx"
ROWS = HERE / "png" / "rows"

# Palette, matched to the storyboards
NAVY = RGBColor(0x1F, 0x2D, 0x4D)
MUTED = RGBColor(0x5B, 0x63, 0x70)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ICE = RGBColor(0xCA, 0xDC, 0xFC)
GREY_BG = RGBColor(0xF1, 0xF3, 0xF6)
LINE = RGBColor(0xC4, 0xC9, 0xD4)
TAG_BG, TAG_LINE = RGBColor(0xFF, 0xF4, 0xC2), RGBColor(0xC9, 0xA2, 0x27)
GREEN, GREEN_BG = RGBColor(0x2E, 0x7D, 0x32), RGBColor(0xE6, 0xF4, 0xEA)
RED, RED_BG = RGBColor(0xC6, 0x28, 0x28), RGBColor(0xFD, 0xEC, 0xEA)
AMBER, AMBER_BG = RGBColor(0xA8, 0x5D, 0x00), RGBColor(0xFF, 0xF1, 0xCC)
BLUE, BLUE_BG = RGBColor(0x1A, 0x56, 0xA8), RGBColor(0xE8, 0xF0, 0xFE)
FONT = "Calibri"

SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.4
TITLE_ONLY = 5  # layout index in python-pptx's default template


# ---- Helpers -----------------------------------------------------------------
def text(slide, x, y, w, h, s, size=14, bold=False, color=NAVY, align=PP_ALIGN.LEFT, italic=False, anchor=MSO_ANCHOR.TOP, name=None):
    """A text box; s is a string, or a list of (text, bold, color) runs on one paragraph."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    runs = [(s, bold, color)] if isinstance(s, str) else s
    for part, b, c in runs:
        r = p.add_run()
        r.text = part
        r.font.name, r.font.size, r.font.bold, r.font.italic = FONT, Pt(size), b, italic
        r.font.color.rgb = c
    return box


def box(slide, x, y, w, h, fill, line=None, radius=True, name=None):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        shape.adjustments[0] = 0.12
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(1.25)
    shape.shadow.inherit = False
    if name:
        shape.name = name
    return shape


def text_width(s, size, per_pt=0.0075):
    """Rough width in inches of bold Calibri text; the default leaves room for padding in pills."""
    return len(s) * size * per_pt


def pill(slide, x, y, s, fill=TAG_BG, line=TAG_LINE, color=NAVY, size=12, w=None, h=0.34):
    w = w or (text_width(s, size) + 0.36)
    shape = box(slide, x, y, w, h, fill, line, name=f"Pill: {s}")
    shape.adjustments[0] = 0.5
    tf = shape.text_frame
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = s
    r.font.name, r.font.size, r.font.bold = FONT, Pt(size), True
    r.font.color.rgb = color
    return shape


def arrow(slide, x, y, w=0.38, h=0.3, down=False, color=MUTED):
    shape = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW if down else MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    shape.name = "Arrow"
    return shape


def new_slide(prs, title, dark=False, size=32):
    slide = prs.slides.add_slide(prs.slide_layouts[TITLE_ONLY])
    if dark:
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = NAVY
    t = slide.shapes.title
    t.left, t.top, t.width, t.height = Inches(MARGIN + 0.1), Inches(0.32), Inches(SLIDE_W - 2 * MARGIN - 0.2), Inches(0.75)
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = title
    r.font.name, r.font.size, r.font.bold = FONT, Pt(size), True
    r.font.color.rgb = WHITE if dark else NAVY
    return slide


def card(slide, x, y, w, h, title, body, tag=None, fill=GREY_BG, line=LINE, title_color=NAVY):
    box(slide, x, y, w, h, fill, line, name=f"Card: {title}")
    top = y + 0.14
    if tag:
        pill(slide, x + 0.14, top, tag, size=11, h=0.3)
        top += 0.4
    lines = max(1, math.ceil(text_width(title, 15, 0.0062) / (w - 0.4)))
    text(slide, x + 0.14, top, w - 0.28, 0.3 * lines + 0.1, title, 15, True, title_color)
    body_top = top + 0.3 * lines + 0.12
    text(slide, x + 0.14, body_top, w - 0.28, y + h - body_top - 0.1, body, 13, color=MUTED)


# ---- Slides ------------------------------------------------------------------
def first_page(prs):
    """The handout's first page: team and project, the path, each AI feature with its Yang level, and the stakeholders."""
    slide = new_slide(prs, "PolicyLens · Interaction Walkthrough", dark=True, size=38)
    text(slide, MARGIN + 0.1, 1.05, 12.3, 0.4,
         "Team Policy Lens · Project: PolicyLens · CS6170 AI Capstone, Northeastern University · October 20, 2026", 15, color=ICE)
    text(slide, MARGIN + 0.1, 1.6, 12.3, 0.45, sb.PATH, 20, True, WHITE)
    w, gap, y, h = 3.95, 0.25, 2.2, 2.8
    for i, s in enumerate(sb.STORYBOARDS):
        x = MARGIN + 0.1 + i * (w + gap)
        box(slide, x, y, w, h, WHITE, name=f"Card: {s['feature']}")
        pill(slide, x + 0.2, y + 0.22, s["feature"], size=13, w=0.55, h=0.34)
        text(slide, x + 0.88, y + 0.17, w - 1.05, 0.75, s["name"], 15, True, NAVY)
        text(slide, x + 0.2, y + 0.95, w - 0.4, 0.95, s["what"], 13, color=MUTED)
        text(slide, x + 0.2, y + 1.95, w - 0.4, 0.8, [("Yang et al. ", True, BLUE), (s["yang"], False, NAVY)], 13)
    text(slide, MARGIN + 0.1, 5.15, 12.3, 0.4, sb.YANG_NOTE, 13, color=ICE, italic=True)
    text(slide, MARGIN + 0.1, 5.7, 12.3, 1.0, [("Stakeholders who appear:  ", True, WHITE), (sb.STAKEHOLDERS, False, ICE)], 15)
    slide.notes_slide.notes_text_frame.text = (
        "Path 1: our signed specification (Appendix A, Section 2) lists three AI features, and each has a storyboard where PolicyLens is "
        "right (A) and one where it is wrong (B). Rosa, a UM nurse, carries the thread through all three."
    )


def context_slide(prs):
    slide = new_slide(prs, "What PolicyLens does")
    text(slide, MARGIN + 0.1, 1.05, 12.3, 0.45,
         "It checks an MRI request against Medicare's public policy, rule by rule, and shows the chart sentence behind every answer.", 16, color=MUTED)
    rows = [("Once, before use", 1.75, 1.25), ("For every MRI request", 3.55, 2.0)]
    for label, y, h in rows:
        text(slide, MARGIN + 0.1, y, 1.6, h, label, 14, True, MUTED, anchor=MSO_ANCHOR.MIDDLE)
    # Row 1: policy -> F1 drafting -> sign-off
    card(slide, 2.2, 1.75, 2.6, 1.25, "Medicare policy", "LCD L34220, public text")
    arrow(slide, 4.9, 2.22)
    card(slide, 5.4, 1.75, 3.7, 1.25, "AI drafts a checklist of rules", "each rule quotes the policy word for word", fill=BLUE_BG, line=BLUE)
    pill(slide, 8.55, 1.6, "F1", size=12, w=0.48, h=0.3)
    arrow(slide, 9.2, 2.22)
    card(slide, 9.7, 1.75, 3.2, 1.25, "Policy analyst signs off", "every rule, before any case is checked")
    arrow(slide, 7.1, 3.06, w=0.32, h=0.42, down=True)
    text(slide, 7.5, 3.07, 2.2, 0.4, "the signed-off checklist", 12, color=MUTED, italic=True)
    # Row 2: request -> F2 citation and checks -> F3 decision
    card(slide, 2.2, 3.55, 2.6, 2.0, "MRI request", "a synthetic patient's chart and notes")
    arrow(slide, 4.9, 4.4)
    card(slide, 5.4, 3.55, 3.7, 2.0, "AI quotes the chart for each rule",
         "Check 1: the quote is word for word in this patient's chart.\nCheck 2: a separate model agrees it supports the rule.", fill=BLUE_BG, line=BLUE)
    pill(slide, 8.55, 3.4, "F2", size=12, w=0.48, h=0.3)
    arrow(slide, 9.2, 4.4)
    box(slide, 9.7, 3.55, 3.2, 2.0, BLUE_BG, BLUE, name="Card: Decision")
    pill(slide, 12.35, 3.4, "F3", size=12, w=0.48, h=0.3)
    text(slide, 9.84, 3.66, 2.9, 0.4, "Decision", 15, True)
    for i, (label, fill, color) in enumerate([("Approve", GREEN_BG, GREEN), ("Send to a nurse", AMBER_BG, AMBER), ("Ask for the missing record", BLUE_BG, BLUE)]):
        pill(slide, 9.88, 4.1 + i * 0.46, label, fill=WHITE if fill == BLUE_BG else fill, line=color, color=color, size=13, w=2.84, h=0.36)
    text(slide, MARGIN + 0.1, 5.95, 12.4, 0.9, [
        ("No denial outcome exists: only a physician can deny.  ", True, NAVY),
        ("All patients are synthetic. The reader of every storyboard is Rosa, a utilization management nurse at a Medicare Advantage plan (fictional).", False, MUTED),
    ], 15)
    slide.notes_slide.notes_text_frame.text = (
        "F1 runs once: a language model drafts the policy into rules, and a person signs off every rule. F2 and F3 run on every request: "
        "the system quotes the chart, checks each quote twice, and decides. The only outcomes are approve, send to a nurse, or ask for a record."
    )


def row_slide(prs, s, row):
    right = row == "A"
    slide = new_slide(prs, f"{s['feature']} · {s['name']}")
    label = "A · PolicyLens is right" if right else "B · PolicyLens is wrong"
    pill(slide, SLIDE_W - MARGIN - 2.9, 0.52, label, GREEN_BG if right else RED_BG, GREEN if right else RED, GREEN if right else RED, 14, w=2.8, h=0.4)
    story = sb.story(s, row)
    text(slide, MARGIN + 0.1, 1.05, 12.3, 0.35, [("Reader: ", True, NAVY), (sb.READER, False, NAVY)], 15)
    text(slide, MARGIN + 0.1, 1.42, 12.3, 0.95, [("Story: ", True, MUTED), (story, False, MUTED)], 13)
    img_w = SLIDE_W - 2 * MARGIN
    scale = img_w / sb.ROW_W  # inches per pixel of the row image
    top = 2.45
    slide.shapes.add_picture(str(ROWS / f"{s['file']}-{row}.png"), Inches(MARGIN), Inches(top), width=Inches(img_w))
    cap_top = top + (12 + sb.PH) * scale + 0.1
    for i, (_, _, tagline, _, _) in enumerate(s[row]):
        x = MARGIN + (4 + i * (sb.PW + sb.GAP)) * scale
        text(slide, x, cap_top, sb.PW * scale, 0.85, tagline, 16, align=PP_ALIGN.CENTER, name=f"Tagline {row}{i + 1}")
    acts = s["acts_A"] if right else s["acts_B"]
    if right:
        text(slide, MARGIN + 0.1, 5.4, 12.3, 0.45, f"A person acts on the output: {acts}.", 15, True)
        text(slide, MARGIN + 0.1, 5.9, 12.3, 0.45,
             "Calibration panel: where the person decides whether to rely on the output.", 13, color=MUTED, italic=True)
    else:
        text(slide, MARGIN + 0.1, 5.35, 12.3, 0.4, f"A person acts on the output: {acts}.", 14, True)
        text(slide, MARGIN + 0.1, 5.73, 12.3, 0.7, s["stages"].replace("   ", "  "), 14, True)
        text(slide, MARGIN + 0.1, 6.43, 12.3, 0.75, s["datasheet"], 13, color=MUTED)
    notes = f"Story {row}: {story}"
    if not right:
        notes += f"\n\n{s['datasheet']}"
    slide.notes_slide.notes_text_frame.text = notes


def bridge_slide(prs, br):
    slide = new_slide(prs, br["title"].replace("Between storyboards", "Between"))
    text(slide, MARGIN + 0.1, 1.05, 12.3, 0.5, br.get("note", sb.BRIDGE_NOTE), 15, color=MUTED)
    img_w = 10.0
    x = (SLIDE_W - img_w) / 2
    slide.shapes.add_picture(str(ROWS / f"{br['file']}.png"), Inches(x), Inches(1.85), width=Inches(img_w))
    img_h = img_w * sb.ROW_H / (sb.BRIDGE_W + 8)
    text(slide, x, 1.85 + img_h + 0.2, img_w, 1.0, br["tagline"], 20, align=PP_ALIGN.CENTER)
    slide.notes_slide.notes_text_frame.text = br["tagline"]


def tradeoffs_slide(prs):
    slide = new_slide(prs, "Guideline trade-offs we made")
    text(slide, MARGIN + 0.1, 1.05, 12.3, 0.45, "Where two Amershi et al. guidelines pull apart, and how the storyboards settle it.", 16, color=MUTED)
    w, h, gap = 6.05, 2.25, 0.25
    for i, (tag, question, answer) in enumerate(sb.TRADEOFFS):
        x = MARGIN + 0.1 + (i % 2) * (w + gap)
        y = 1.7 + (i // 2) * (h + gap)
        box(slide, x, y, w, h, GREY_BG, LINE, name=f"Card: {tag}")
        pill(slide, x + 0.2, y + 0.2, tag, size=13, h=0.34)
        text(slide, x + 0.2, y + 0.65, w - 0.4, 0.4, question, 16, True)
        text(slide, x + 0.2, y + 1.1, w - 0.4, h - 1.2, answer, 14, color=MUTED)
    slide.notes_slide.notes_text_frame.text = " ".join(f"{tag}: {answer}" for tag, _, answer in sb.TRADEOFFS)


def stranger_test_slide(prs):
    slide = new_slide(prs, "What we changed after the Week 5 stranger test")
    box(slide, MARGIN + 0.1, 1.35, 4.0, 4.6, NAVY, name="Card: feedback")
    text(slide, MARGIN + 0.4, 1.65, 3.4, 0.4, "The other team's feedback", 15, True, ICE)
    text(slide, MARGIN + 0.4, 2.2, 3.4, 2.0, f"“{sb.STRANGER_TEST['feedback']}”", 30, True, WHITE)
    text(slide, MARGIN + 0.4, 4.6, 3.4, 1.2, "Applied to all six storyboards, which are new since Week 5.", 14, color=ICE)
    x, w = MARGIN + 4.45, SLIDE_W - MARGIN - 0.1 - (MARGIN + 4.45)
    for i, change in enumerate(sb.STRANGER_TEST["changes"]):
        y = 1.35 + i * 1.18
        pill(slide, x, y + 0.05, str(i + 1), size=14, w=0.46, h=0.4)
        text(slide, x + 0.65, y, w - 0.65, 1.1, change, 16)
    slide.notes_slide.notes_text_frame.text = f"Feedback: {sb.STRANGER_TEST['feedback']} " + " ".join(sb.STRANGER_TEST["changes"])


def closing_slide(prs):
    slide = new_slide(prs, "Where each feature fails, and who catches it", dark=True, size=34)
    cards = [
        ("F1 · Criteria-tree drafting", "The AI drafts the therapy rule narrower than the policy.",
         "The policy's own words sit beside the rule.", "Rosa marks it met; the analyst ships checklist version 2."),
        ("F2 · Evidence citation", "The verifier leans toward “proves” on “started PT last week.”",
         "A low support score, with “found” and “proves” apart.", "Rosa marks it not met; the physician decides."),
        ("F3 · Case decision", "The “no” in “no numbness” is read as covering the weakness.",
         "The readings disagree, so it never becomes a records request.", "Rosa approves the urgent MRI."),
    ]
    w, gap, y, h = 3.95, 0.25, 1.55, 4.15
    for i, (tag, fails, shows, acts) in enumerate(cards):
        x = MARGIN + 0.1 + i * (w + gap)
        box(slide, x, y, w, h, WHITE, name=f"Card: {tag}")
        pill(slide, x + 0.2, y + 0.2, tag, size=13, h=0.36)
        for j, (head, body, color) in enumerate([("It fails", fails, RED), ("It shows", shows, AMBER), ("Rosa acts", acts, GREEN)]):
            yy = y + 0.8 + j * 1.1
            text(slide, x + 0.2, yy, w - 0.4, 0.3, head, 13, True, color)
            text(slide, x + 0.2, yy + 0.3, w - 0.4, 0.75, body, 15, color=NAVY)
    text(slide, MARGIN + 0.1, 6.0, 12.4, 0.9, [
        ("Every B shows Stage 4 and Stage 5:  ", True, WHITE),
        ("Rosa corrects the output (G9), and the system holds back and explains itself (G10, G11). No path leads to a denial.", False, ICE),
    ], 16)
    slide.notes_slide.notes_text_frame.text = "Each failure comes from a datasheet entry, and each one ends with a person deciding, never with a denial."


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    props = prs.core_properties  # python-pptx's template carries its own author's name; overwrite every person field
    props.title = "PolicyLens Interaction Walkthrough"
    props.author = props.last_modified_by = "Team Policy Lens"
    props.subject, props.keywords, props.comments, props.category = "CS6170 AI Capstone, Week 6", "", "", ""
    props.revision = 1
    props.created = props.modified = datetime.now()  # the template's own dates are from 2013
    first_page(prs)
    context_slide(prs)
    for i, s in enumerate(sb.STORYBOARDS):
        row_slide(prs, s, "A")
        row_slide(prs, s, "B")
        if i < len(sb.BRIDGES):
            bridge_slide(prs, sb.BRIDGES[i])
    tradeoffs_slide(prs)
    stranger_test_slide(prs)
    closing_slide(prs)
    prs.save(OUT)
    print(f"wrote {len(prs.slides)} slides to {OUT}")


if __name__ == "__main__":
    main()
