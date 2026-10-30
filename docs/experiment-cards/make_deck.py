"""Build the Architecture and Tooling Seminar deck: card F2, presented in depth.

Run from the repository root:
    uv run --no-project --python 3.12 --with python-pptx==1.0.2 docs/experiment-cards/make_deck.py

The handout's talk is 12 minutes plus 3 of questions, in six parts: the feature and its
Storyboard B, the candidates, the split design, the metric and slice, the decision rule and
fallback, and the technical debt. The content follows the cards (main.tex and card-f2.tex);
change the cards first, then this script. Writes PolicyLens_Architecture_Seminar.pptx next to
this file.

Speaker notes: the team edits them in PowerPoint. If the output deck already exists, its notes
are copied into the rebuilt deck unchanged, so a rebuild only changes the slides. Pass
--fresh-notes to use the short scripts written below instead.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
OUT = HERE / "PolicyLens_Architecture_Seminar.pptx"
STORYBOARD_B = HERE / "img" / "storyboard-2-B.png"  # the submitted Week 6 F2 B panels

# Palette: deep teal and mint, with violet for what this card compares
INK = RGBColor(0x13, 0x26, 0x2B)        # body text
TEAL = RGBColor(0x0B, 0x6E, 0x69)       # headings, badges, primary accents
DEEP = RGBColor(0x0A, 0x3A, 0x40)       # dark slides, hub, table header
DEEP_2 = RGBColor(0x11, 0x50, 0x57)     # panels on dark slides
MINT = RGBColor(0xE4, 0xF3, 0xF0)       # highlight fill
MINT_LINE = RGBColor(0x9F, 0xD0, 0xC8)  # card outlines
MINT_TEXT = RGBColor(0xBE, 0xE5, 0xDE)  # secondary text on dark
SOFT = RGBColor(0xF4, 0xF8, 0xF8)       # alternate table rows, quiet panels
MUTED = RGBColor(0x5E, 0x6B, 0x6E)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
VIOLET, VIOLET_BG = RGBColor(0x69, 0x41, 0xC6), RGBColor(0xEF, 0xEA, 0xFB)
GREEN, GREEN_BG = RGBColor(0x1E, 0x7B, 0x3A), RGBColor(0xE6, 0xF4, 0xEA)
RED, RED_BG = RGBColor(0xB3, 0x26, 0x1E), RGBColor(0xFC, 0xEB, 0xE9)
AMBER, AMBER_BG = RGBColor(0x8A, 0x5A, 0x00), RGBColor(0xFF, 0xF3, 0xD1)
HEAD_FONT, FONT = "Arial", "Calibri"

SLIDE_W, SLIDE_H = 13.333, 7.5
X0, W_FULL = 0.6, 12.133  # left margin and usable width
TITLE_ONLY = 5  # layout index in python-pptx's default template


# ---- Helpers -----------------------------------------------------------------
def runs_into(paragraph, parts, size, color, bold=False, italic=False, font=FONT):
    """Add runs to a paragraph. parts is a string, or a list of (text, bold) or (text, bold, color)."""
    if isinstance(parts, str):
        parts = [(parts, bold)]
    for part in parts:
        t, b = part[0], part[1]
        c = part[2] if len(part) > 2 else color
        r = paragraph.add_run()
        r.text = t
        r.font.name, r.font.size, r.font.bold, r.font.italic = font, Pt(size), b, italic
        r.font.color.rgb = c


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, space_after=4, bullets=False, name=None, font=FONT):
    """A text box. paras is one paragraph (str or run list) or a list of paragraphs."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    if isinstance(paras, str) or (isinstance(paras, list) and paras and isinstance(paras[0], tuple)):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        if bullets:
            bullet(p)
        runs_into(p, para, size, color, bold, italic, font)
    return box


def bullet(paragraph, char="▪"):
    """A real bullet (buChar, a small square) with a hanging indent, never a literal character."""
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", str(Emu(Inches(0.22))))
    pPr.set("indent", str(-Emu(Inches(0.2))))
    for tag in ("a:buClr", "a:buNone", "a:buChar", "a:buAutoNum"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    clr = pPr.makeelement(qn("a:buClr"), {})
    clr.append(clr.makeelement(qn("a:srgbClr"), {"val": str(TEAL)}))
    pPr.append(clr)
    pPr.append(pPr.makeelement(qn("a:buChar"), {"char": char}))


def box(slide, x, y, w, h, fill, line=None, radius=0.04, name=None, line_w=1.25):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        shape.adjustments[0] = radius
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(line_w)
    shape.shadow.inherit = False
    if name:
        shape.name = name
    shape.text_frame.text = ""
    return shape


def card(slide, x, y, w, h, heading, body, fill=WHITE, line=MINT_LINE, head_color=TEAL, body_size=14,
         head_size=18, name=None, bullets=True):
    """An outlined card: a heading, then body paragraphs (bulleted by default).

    A heading too long for one line (bold Arial is about 0.0073 in per character per point)
    pushes the body down by a line.
    """
    box(slide, x, y, w, h, fill, line, name=name)
    lines = 1 + int(len(heading) * 0.0073 * head_size // (w - 0.45))
    head_h = 0.5 + (lines - 1) * head_size * 1.2 / 72
    text(slide, x + 0.2, y + 0.15, w - 0.4, head_h, heading, size=head_size, bold=True, color=head_color, font=HEAD_FONT)
    body_y = 0.68 + (lines - 1) * head_size * 1.2 / 72
    text(slide, x + 0.2, y + body_y, w - 0.4, h - body_y - 0.12, body, size=body_size, bullets=bullets, space_after=6)


def pill(slide, x, y, w, h, s, fill, color, size=13, bold=True, line=None):
    shape = box(slide, x, y, w, h, fill, line, radius=0.5, name=f"Pill: {s[:30]}")
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.1)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    runs_into(p, s, size, color, bold)
    return shape


def arrow(slide, x, y, w=0.36, h=0.32, color=TEAL, down=False):
    shape = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW if down else MSO_SHAPE.RIGHT_ARROW,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    shape.name = "Arrow"
    return shape


def connector(slide, x1, y1, x2, y2, color=TEAL, width=1.75):
    """A straight line with an arrowhead at its end."""
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    c.name = "Connector"
    return c


def new_slide(prs, title, number=None, dark=False, notes=""):
    """A title-only slide. Content slides get a numbered badge beside the title."""
    slide = prs.slides.add_slide(prs.slide_layouts[TITLE_ONLY])
    if dark:
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = DEEP
    x_title = X0
    if number is not None:
        badge = box(slide, X0, 0.52, 0.62, 0.62, TEAL, radius=0.18, name="Slide number")
        tf = badge.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = Inches(0)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        runs_into(p, f"{number:02d}", 18, WHITE, bold=True, font=HEAD_FONT)
        x_title = X0 + 0.85
    t = slide.shapes.title
    t.left, t.top, t.width, t.height = Inches(x_title), Inches(0.35), Inches(X0 + W_FULL - x_title), Inches(0.95)
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.04)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    runs_into(p, title, 26, WHITE if dark else DEEP, bold=True, font=HEAD_FONT)  # one size on every content slide
    if notes:
        slide.notes_slide.notes_text_frame.text = notes
    return slide


def footer(slide, s="PolicyLens  ·  Card F2  ·  Architecture and Tooling Seminar, Oct 27, 2026", dark=False):
    text(slide, SLIDE_W - X0 - 7.0, 7.02, 7.0, 0.3, s, size=10, color=MINT_TEXT if dark else MUTED, align=PP_ALIGN.RIGHT)


# ---- Slides ------------------------------------------------------------------
def slide_title(prs):
    s = new_slide(prs, "Can a second check catch a citation that is real but wrong?", dark=True, notes=(
        "Presenter: Teja. Good afternoon. We are Team Policy Lens. PolicyLens reads Medicare's lumbar MRI "
        "policy against a synthetic patient chart, cites the chart sentence behind every criterion, and "
        "checks each citation twice. It approves, escalates to a nurse, or asks for records; it never denies. "
        "We submitted cards for all three AI features. Today we present F2, the citation check, because it is "
        "our main contribution and the only model we train. Three scoping conditions apply to every card; "
        "they are on this slide and on each card."))
    t = s.shapes.title
    t.top, t.width, t.height = Inches(1.3), Inches(7.5), Inches(2.4)
    runs = t.text_frame.paragraphs[0].runs
    for r in runs:
        r.font.size = Pt(40)
    text(s, X0, 0.7, 7.5, 0.4, "Architecture and Tooling Seminar  ·  October 27, 2026", size=16, bold=True, color=MINT_TEXT)
    text(s, X0, 3.85, 7.5, 0.8, "Experiment card F2: evidence citation with two-stage verification", size=20, color=MINT_TEXT)
    text(s, X0, 4.75, 7.5, 0.8, [[("PolicyLens  ·  Team Policy Lens", True, WHITE)],
                                 [("Devadarshini Pazhanivel Thenmozhi, Ishan Biswas, Sri Sai Teja Mettu Srinivas", False, MINT_TEXT)]], size=15)
    # The two checks, as the slide's visual
    xr, wr = 8.75, 3.98
    checks = [("Check 1", "Found word for word in this patient's chart", GREEN, "✓"),
              ("Check 2", "Actually supports the criterion?", VIOLET, "?")]
    for i, (label, body, color, mark) in enumerate(checks):
        y = 1.35 + i * 2.05
        box(s, xr, y, wr, 1.55, DEEP_2, MINT_LINE, name=f"Title check {i + 1}")
        disc = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(xr + 0.25), Inches(y + 0.4), Inches(0.75), Inches(0.75))
        disc.fill.solid()
        disc.fill.fore_color.rgb = color
        disc.line.fill.background()
        disc.shadow.inherit = False
        disc.name = f"Check mark {i + 1}"
        dtf = disc.text_frame
        dtf.vertical_anchor = MSO_ANCHOR.MIDDLE
        dtf.margin_left = dtf.margin_right = Inches(0)
        dp = dtf.paragraphs[0]
        dp.alignment = PP_ALIGN.CENTER
        runs_into(dp, mark, 24, WHITE, bold=True, font=HEAD_FONT)
        text(s, xr + 1.2, y + 0.22, wr - 1.4, 0.35, label, size=13, bold=True, color=MINT_TEXT)
        text(s, xr + 1.2, y + 0.58, wr - 1.4, 0.9, body, size=17, bold=True, color=WHITE, font=HEAD_FONT)
        if i == 0:
            arrow(s, xr + wr / 2 - 0.18, y + 1.6, w=0.36, h=0.42, color=MINT_LINE, down=True)
    chips = [("Decision support only, never determinations", 4.3), ("Synthetic data only", 2.6), ("No clinical reviewer: a rubric per criterion", 4.3)]
    x = X0
    for label, w in chips:
        pill(s, x, 5.9, w, 0.5, label, DEEP, WHITE, size=14, line=MINT_TEXT)
        x += w + 0.25
    text(s, X0, 6.6, W_FULL, 0.4, "Cards for F1, F2 and F3 are in the submission; this talk presents F2.", size=14, color=MINT_TEXT)


def slide_feature(prs):
    s = new_slide(prs, "F2 checks every quote twice, and Storyboard B shows why", number=2, notes=(
        "Presenter: Teja. The input is one prior-authorization request: a synthetic record and one to three "
        "notes, plus the frozen criteria tree. The output, for every criterion, is a verbatim quote with its "
        "offsets, checked twice: stage 1 proves the quote is word for word in this patient's chart, and "
        "stage 2 judges whether it actually supports the criterion, with a score. Rosa, the UM nurse, acts on "
        "it for escalated cases. Storyboard B: Mr. Park's note says 'started physical therapy last week'. The "
        "quote is real, so stage 1 passes. The verifier leaned 'proves'; only its low score sent the case to "
        "Rosa, who saw one week is not four. So this card compares the stage-2 verifier: the part that failed, "
        "and the only model we train."))
    cols = [
        ("Input", "One PA request: a Synthea record as text plus 1–3 generated notes, and the frozen criteria tree", TEAL),
        ("Output", "Per criterion, verbatim quotes with offsets, checked twice: found word for word (stage 1), and supports the criterion (stage 2), with a score", DEEP),
        ("Who acts", "Rosa, the UM nurse, on an escalated case: clause beside quote, both checks and the score, and an override on every criterion", GREEN),
    ]
    w, gap = 3.75, 0.44
    for i, (head, body, hc) in enumerate(cols):
        x = X0 + i * (w + gap)
        card(s, x, 1.45, w, 1.75, head, body, head_color=hc, body_size=14, bullets=False)
        if i < 2:
            arrow(s, x + w + 0.04, 2.15)
    s.shapes.add_picture(str(STORYBOARD_B), Inches(X0), Inches(3.45), width=Inches(W_FULL))
    text(s, X0, 5.72, W_FULL, 0.7, [
        ("Storyboard B · Mr. Park: ", True, TEAL),
        ("“started physical therapy last week.” The quote is real, so stage 1 passes. The verifier leaned “proves”; only its low score sent the case to Rosa.", False),
    ], size=15)
    pill(s, X0, 6.45, 8.6, 0.46, "This card compares the stage-2 verifier: the part that failed, and the only model we train", VIOLET_BG, VIOLET, size=14, line=VIOLET)
    footer(s)


def slide_candidates(prs):
    s = new_slide(prs, "Four candidates for stage 2, simplest first", number=3, notes=(
        "Presenter: Ishan. Retrieval, extraction and stage 1 are held fixed, so every candidate judges the same "
        "claim and span pairs. Each one has a reason tied to our data, cost or inspectability, not popularity. "
        "The baseline is zero-shot NLI: off-the-shelf NLI is how citation work such as ALCE checks support, its "
        "three classes map onto our verdicts, and it runs locally. The classical model is a logistic regression "
        "on features for exactly what our datasheet plants: negation, durations in weeks, onset words. The deep "
        "model is DeBERTa-v3-base fine-tuned on our silver pairs: MiniCheck showed small checkers can match LLM "
        "judges. The foundation model is the Inkling Small judge, a third model family; its score is agreement "
        "across three samples, never self-reported confidence. Each row has one owner."))
    stages = [("Retrieval", WHITE, INK, MINT_LINE), ("Extraction (Nemotron)", WHITE, INK, MINT_LINE),
              ("Stage 1: verbatim?", WHITE, INK, MINT_LINE), ("Stage 2: supports?", VIOLET_BG, VIOLET, VIOLET)]
    w, gap = 2.5, 0.55
    x_strip = X0 + (W_FULL - (4 * w + 3 * gap)) / 2
    for i, (label, fill, color, line) in enumerate(stages):
        x = x_strip + i * (w + gap)
        pill(s, x, 1.42, w, 0.46, label, fill, color, size=14, line=line)
        if i < 3:
            arrow(s, x + w + 0.1, 1.5, w=0.36, h=0.3, color=MUTED)
    text(s, x_strip, 1.92, 3 * w + 2 * gap, 0.3, "held fixed: every candidate sees the same pairs", size=12, color=MUTED, align=PP_ALIGN.CENTER)
    text(s, x_strip + 3 * (w + gap), 1.92, w, 0.3, "compared on this card", size=12, color=VIOLET, bold=True, align=PP_ALIGN.CENTER)
    cands = [
        ("BASELINE", "Zero-shot NLI", "DeBERTa-v3-large-mnli-fever-anli-ling-wanli, off the shelf",
         ["How citation work checks support (ALCE)", "Three classes map 1:1 to our verdicts", "Local GPU: no chart text leaves the laptop"], "Teja", "2"),
        ("CLASSICAL", "Logistic regression", "Overlap, NegEx negation, weeks vs. required, onset words",
         ["Our planted errors are surface patterns", "Every verdict traces to readable weights", "CPU; trains in minutes"], "Devadarshini", "3"),
        ("DEEP", "DeBERTa-v3-base, fine-tuned", "From the MNLI checkpoint, on silver-train pairs and hard negatives",
         ["Small checkers can match LLM judges (MiniCheck)", "Learns our near-miss distribution", "Fits our 12 GB GPU in bf16"], "Ishan", "2"),
        ("FOUNDATION", "Inkling Small judge", "Zero-shot via OpenRouter; score = share of 3 samples saying “proves”",
         ["A third model family: not the generator, not the extractor", "Tests whether a general LLM reads durations better", "Free but rate-capped; must beat both smaller models"], "Ishan", "1"),
    ]
    w, gap = 2.87, 0.22
    for i, (kind, name, model, why, owner, insp) in enumerate(cands):
        x, y, h = X0 + i * (w + gap), 2.4, 4.45
        box(s, x, y, w, h, WHITE, MINT_LINE, name=f"Candidate: {name}")
        pill(s, x + 0.18, y + 0.16, 1.45, 0.32, kind.title(), MINT, TEAL, size=11)
        text(s, x + 0.18, y + 0.56, w - 0.36, 0.75, name, size=17, bold=True, color=DEEP, font=HEAD_FONT)
        text(s, x + 0.18, y + 1.2, w - 0.36, 0.8, model, size=12, color=MUTED, italic=True)
        text(s, x + 0.18, y + 1.98, w - 0.36, 1.9, why, size=13, bullets=True, space_after=5)
        text(s, x + 0.18, y + h - 0.68, w - 0.36, 0.6, [[("Owner: ", True), (owner, False)], [("Inspectability: ", True), (f"{insp} of 3", False)]], size=12, color=INK, space_after=1)
    footer(s)


def slide_splits(prs):
    s = new_slide(prs, "Split by patient, by template and by model family", number=4, notes=(
        "Presenter: Devadarshini. Every case is assigned at generation, by patient, before anyone reads it. "
        "Gold has hand labels: 40 validation, 40 dev-test and the 40-case holdout. Silver has labels from the "
        "generator's manifests: 120 train, 40 validation, 40 dev-test and 200 holdout. Learned candidates train "
        "on silver only. Every tuning trial runs on validation. Dev-test fills the Week 9 table and is opened "
        "once; the holdouts only confirm the winner, so we never choose on them. On the right, the leakage each "
        "choice prevents. Notes copy text forward, so a random split would put the same sentence in train and "
        "test. Each near-miss phrasing lives in one partition only. No candidate shares the note generator's "
        "model family. And training on silver while testing on hand labels measures the very gap behind "
        "Storyboard B."))
    bar_w = 6.7
    seg = {"Train": (MINT, TEAL), "Validation": (GREEN_BG, GREEN), "Dev-test": (VIOLET_BG, VIOLET), "Holdout": (DEEP, WHITE)}
    pools = [("Gold: hand labels, 120 cases", [("Validation", 40), ("Dev-test", 40), ("Holdout", 40)], 120, 1.5),
             ("Silver: labels from manifests, 400 cases", [("Train", 120), ("Validation", 40), ("Dev-test", 40), ("Holdout", 200)], 400, 2.85)]
    for label, parts, total, y in pools:
        text(s, X0, y, bar_w, 0.36, label, size=15, bold=True, color=DEEP)
        x = X0
        for name, n in parts:
            w = bar_w * n / total
            shape = box(s, x, y + 0.42, w - 0.04, 0.62, seg[name][0], radius=0.0, name=f"Bar: {name}")
            tf = shape.text_frame
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = Inches(0.03)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            runs_into(p, f"{name} {n}" if w > 1.3 else str(n), 13, seg[name][1], bold=True)
            x += w
    legend = [("Train", "fit learned candidates (silver only)"), ("Validation", "every tuning trial, thresholds"),
              ("Dev-test", "the Week 9 table, opened once"), ("Holdout", "reads #1 and #2 confirm the winner")]
    for i, (name, desc) in enumerate(legend):
        y = 4.35 + i * 0.48
        pill(s, X0, y, 1.35, 0.38, name, seg[name][0], seg[name][1], size=12)
        text(s, X0 + 1.5, y + 0.02, 5.2, 0.4, desc, size=14)
    xr, wr = 7.75, 4.98
    box(s, xr, 1.5, wr, 4.8, WHITE, MINT_LINE, name="Leakage panel")
    text(s, xr + 0.25, 1.62, wr - 0.5, 0.45, "Leakage each choice prevents", size=18, bold=True, color=TEAL, font=HEAD_FONT)
    leaks = [("By person", "a patient's notes copy text forward, so a random split puts one sentence in train and test"),
             ("By template", "each near-miss phrasing lives in one partition only"),
             ("By model family", "Gemma writes the notes; no candidate is a Google model"),
             ("By label", "train on silver, test on hand labels: the gap behind Storyboard B")]
    for i, (head, body) in enumerate(leaks):
        y = 2.2 + i * 1.0
        text(s, xr + 0.25, y, wr - 0.5, 0.95, [(head + ": ", True, VIOLET), (body, False)], size=15)
    text(s, X0, 6.42, W_FULL, 0.5, [("Controlled: ", True, TEAL), ("12 tuning trials each, on validation only · same pairs, context and metric code · 3 seeds · budgets 1 GPU-h, 1 CPU-h, 8 GPU-h, 2,000 API calls", False)], size=14)
    footer(s)


def slide_metric(prs):
    s = new_slide(prs, "Precision of “proves”: a wrong one is never reviewed", number=5, notes=(
        "Presenter: Ishan. The metric is support precision: of the verdicts that say 'proves', the share our hand "
        "labels confirm. The target is 0.95, which the originator accepted. Why precision? Look at the cost of each "
        "error. A wrong 'proves' makes a criterion met, the case can auto-approve, and nobody ever looks at it "
        "again. A wrong 'doesn't prove' sends the case to Rosa for a few minutes. The Storyboard B slice is the "
        "planted near-misses in gold dev-test, at least 40 pairs, in phrasings no model trained on; its metric is "
        "the catch rate. We use hand labels for it because the datasheet gap is that silver labels record what the "
        "generator meant, not what it wrote. Rosa sees the score, so we report calibration too."))
    box(s, X0, 1.5, 3.7, 4.6, MINT, name="Target card")
    text(s, X0 + 0.25, 1.65, 3.2, 1.4, "≥ 0.95", size=66, bold=True, color=TEAL, font=HEAD_FONT)
    text(s, X0 + 0.25, 3.05, 3.2, 0.5, "support precision", size=20, bold=True, color=DEEP, font=HEAD_FONT)
    text(s, X0 + 0.25, 3.6, 3.2, 2.4, ["The share of “proves” verdicts that the hand labels confirm.", "The target the originator accepted (specification §4)."], size=14, space_after=8)
    xm, wm = 4.55, 4.05
    text(s, xm, 1.5, wm, 0.45, "What each error costs", size=18, bold=True, color=DEEP, font=HEAD_FONT)
    box(s, xm, 2.05, wm, 1.85, RED_BG, RED, name="Wrong proves")
    text(s, xm + 0.2, 2.15, wm - 0.4, 0.45, "A wrong “proves”", size=17, bold=True, color=RED, font=HEAD_FONT)
    text(s, xm + 0.2, 2.62, wm - 0.4, 1.2, "The criterion counts as met, the case can auto-approve, and nobody ever reviews it", size=15)
    box(s, xm, 4.15, wm, 1.95, AMBER_BG, AMBER, name="Wrong does not prove")
    text(s, xm + 0.2, 4.25, wm - 0.4, 0.45, "A wrong “doesn't prove”", size=17, bold=True, color=AMBER, font=HEAD_FONT)
    text(s, xm + 0.2, 4.72, wm - 0.4, 1.3, "The case goes to Rosa, which costs a few minutes of review", size=15)
    xs, ws = 8.95, 3.78
    card(s, xs, 1.5, ws, 4.6, "Storyboard B slice: near-misses", [
        "Planted near-misses in gold dev-test: at least 40 pairs",
        "Phrasings no candidate trained or tuned on",
        [("Metric: ", True), ("catch rate, the share not judged “proves”", False)],
        [("Datasheet gap: ", True), ("silver labels record what the generator meant, not what it wrote", False)],
    ], head_color=VIOLET, body_size=14, head_size=17)
    text(s, X0, 6.35, W_FULL, 0.5, [("Calibration: ", True, TEAL), ("Rosa sees the score, so every candidate reports ECE (10 bins) and the Brier score, after the same Platt scaling fit on validation.", False)], size=14)
    footer(s)


def slide_rule(prs):
    s = new_slide(prs, "The decision rule, written before any run", number=6, notes=(
        "Presenter: Ishan. We wrote this on October 25, before any experiment. First, a gate on gold dev-test: "
        "support precision at least 0.95, disagreement with gold at most 10 percent, which is the contract's own "
        "trigger for demoting stage 2, recall at least 0.80, and calibration error at most 0.10. Second, a ladder: "
        "we keep the simplest eligible candidate, and step up only when a more complex one catches more "
        "near-misses than every simpler one, by McNemar's exact test on the same pairs. Third, the foundation "
        "rule: Inkling must beat the baseline and the fine-tuned model on the slice, whether they passed the gate "
        "or not. An overall metric never picks the winner on its own."))
    y, h = 1.5, 4.25
    card(s, X0, y, 3.75, h, "1  Gate, on gold dev-test", [
        "Support precision ≥ 0.95", "Disagreement with gold ≤ 10% (the contract's trigger)", "Support recall ≥ 0.80", "ECE ≤ 0.10"], body_size=15)
    arrow(s, X0 + 3.82, y + 1.9)
    xl, wl = 4.82, 4.55
    box(s, xl, y, wl, h, MINT, name="Ladder")
    text(s, xl + 0.2, y + 0.15, wl - 0.4, 0.5, "2  Climb only on the slice", size=18, bold=True, color=TEAL, font=HEAD_FONT)
    rungs = ["Foundation: Inkling Small", "Deep: fine-tuned DeBERTa", "Classical: logistic regression", "Baseline: zero-shot NLI"]
    for i, r in enumerate(rungs):
        pill(s, xl + 0.3, y + 0.75 + i * 0.5, 2.55, 0.4, r, WHITE, DEEP, size=12, line=MINT_LINE)
    up = s.shapes.add_shape(MSO_SHAPE.UP_ARROW, Inches(xl + 2.98), Inches(y + 0.78), Inches(0.32), Inches(1.85))
    up.fill.solid()
    up.fill.fore_color.rgb = TEAL
    up.line.fill.background()
    up.shadow.inherit = False
    up.name = "Up arrow"
    text(s, xl + 3.38, y + 0.8, wl - 3.5, 1.9, "only if it beats every simpler one", size=13, color=TEAL, bold=True)
    text(s, xl + 0.2, y + 2.85, wl - 0.4, 1.3, "Keep the simplest eligible candidate. Step up only if one catches more near-misses than every simpler one (McNemar's exact test, p < 0.05).", size=14)
    arrow(s, xl + wl + 0.07, y + 1.9)
    card(s, 9.82, y, 2.91, h, "3  Foundation rule", [
        "Inkling must also beat the zero-shot baseline and the fine-tuned DeBERTa on the slice, eligible or not"],
        fill=VIOLET_BG, line=VIOLET, head_color=VIOLET, body_size=15, bullets=False)
    text(s, X0, 6.0, W_FULL, 0.85, [
        [("An overall metric never picks the winner on its own. ", True, TEAL), ("The result is recorded as a decision record before holdout read #1. Choosing the logistic regression would need a contract amendment.", False)]],
        size=14)
    footer(s)


def slide_table(prs):
    s = new_slide(prs, "The comparison table: fixed now, filled in Weeks 8 and 9", number=7, notes=(
        "Presenter: Ishan. This is the table we will fill. Rows, columns, units and the rule are fixed today, and "
        "every cell is empty. The baseline row comes from an end-to-end pipeline in Week 8; every row, the error "
        "analysis and the rule as written in Week 9. If we change a split, metric, slice or the rule after today, "
        "the Week 9 submission says what changed and why."))
    heads = ["Architecture (row owner)", "Support precision (share)", "Near-miss catch rate (share)", "Spread across seeds (SD)",
             "Calibration: ECE; Brier", "Gate: recall; disagreement", "Training cost (GPU-h; CPU-h; API calls)", "Latency (ms per pair, median)", "Inspect­ability (1–3)"]
    rows = ["Baseline: zero-shot NLI, DeBERTa-v3-large (Teja)", "Classical: logistic regression on pair features (Devadarshini)",
            "Deep: DeBERTa-v3-base, fine-tuned (Ishan)", "Foundation: Inkling Small judge (Ishan)"]
    widths = [2.75] + [(W_FULL - 2.75) / 8] * 8
    shape = s.shapes.add_table(len(rows) + 1, len(heads), Inches(X0), Inches(1.5), Inches(W_FULL), Inches(3.9))
    shape.name = "Comparison table F2"
    tbl = shape.table
    for j, w in enumerate(widths):
        tbl.columns[j].width = Inches(w)
    tbl.rows[0].height = Inches(1.0)
    for i in range(1, len(rows) + 1):
        tbl.rows[i].height = Inches(0.72)
    for j, h in enumerate(heads):
        c = tbl.cell(0, j)
        c.fill.solid()
        c.fill.fore_color.rgb = DEEP
        c.text_frame.word_wrap = True
        p = c.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
        runs_into(p, h, 12, WHITE, bold=True)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, r in enumerate(rows, start=1):
        for j in range(len(heads)):
            c = tbl.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = MINT if i % 2 else WHITE
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            if j == 0:
                runs_into(c.text_frame.paragraphs[0], r, 13, DEEP, bold=True)
    steps = [("Week 7, today", "rows, columns, splits and rule fixed; cells empty", VIOLET),
             ("Week 8, Nov 3", "baseline row from a pipeline that runs end to end", TEAL),
             ("Week 9, Nov 10", "every row, the error analysis, the rule applied as written", GREEN)]
    w, gap = 3.85, 0.29
    for i, (when, what, color) in enumerate(steps):
        x = X0 + i * (w + gap)
        text(s, x, 5.65, w, 0.4, when, size=16, bold=True, color=color, font=HEAD_FONT)
        text(s, x, 6.05, w, 0.8, what, size=14)
        if i < 2:
            arrow(s, x + w + 0.0, 5.72, w=0.26, h=0.26, color=MUTED)
    footer(s)


def slide_fallback(prs):
    s = new_slide(prs, "If no candidate passes, stage 2 turns advisory", number=8, notes=(
        "Presenter: Teja. If no candidate passes the gate, the contract already says what happens: stage 2 "
        "becomes advisory. It can still force an escalation, but it can never approve. The candidate that catches "
        "the most near-misses runs as a veto, and Rosa sees its verdict and score under a warning to read the "
        "sentence herself. In practice that switches auto-approval off until a verifier qualifies, and we report "
        "escalation quality instead of coverage. That is a real, reportable outcome, not a failure we hide."))
    x, y, w, h = X0, 1.5, 6.7, 4.95
    box(s, x, y, w, h, WHITE, MINT_LINE, radius=0.03, name="Mock screen")
    box(s, x, y, w, 0.55, MINT, radius=0.0, name="Screen title bar")
    text(s, x + 0.2, y + 0.08, w - 0.4, 0.4, [("PolicyLens  ·  Mr. Park", True, DEEP)], size=15)
    pill(s, x + 0.3, y + 0.8, w - 0.6, 0.5, "⚠  Support check not validated: read the sentence", AMBER_BG, AMBER, size=14, line=AMBER)
    card(s, x + 0.3, y + 1.55, 2.9, 1.5, "Rule", "“4+ weeks of conservative care”", fill=MINT, line=None, body_size=14, head_size=15, bullets=False)
    card(s, x + 3.5, y + 1.55, 2.9, 1.5, "Sentence", "“started physical therapy last week”", fill=SOFT, line=MINT_LINE, body_size=14, head_size=15, bullets=False)
    pill(s, x + 0.3, y + 3.3, w - 0.6, 0.48, "✓  Check 1: found word for word in Mr. Park's chart", GREEN_BG, GREEN, size=14)
    pill(s, x + 0.3, y + 3.95, w - 0.6, 0.48, "?  Check 2: proves it? score 0.41, advisory only", AMBER_BG, AMBER, size=14)
    text(s, 7.75, 1.5, 4.98, 4.95, [
        [("It can force an escalation, never an approval ", True, TEAL), ("(specification §2)", False)],
        "The best near-miss catcher runs as a veto",
        "No case auto-approves on its word: auto-approval stays off until a verifier qualifies",
        "We report escalation quality instead of coverage",
    ], size=17, bullets=True, space_after=14)
    footer(s)


def slide_debt(prs):
    s = new_slide(prs, "Technical debt: what F2 depends on, and what depends on F2", number=9, notes=(
        "Presenter: Devadarshini. Sculley's risks, applied to F2. Entanglement: claims come from F1, so rewording one "
        "claim moves every verdict on that criterion; results carry the tree version. Data dependency: spans come "
        "from Nemotron, a free model that can change or be retired, so IDs are pinned and outputs cached. "
        "Consumers: F3 sets its approval threshold on our score's distribution, so swapping the verifier silently "
        "moves F3's operating point; any verifier change forces the threshold to be chosen again. Hidden feedback "
        "loop: only escalated cases reach a person, so if Rosa's overrides became training labels, the verifier "
        "would learn only from cases it already doubted. Overrides become regression tests instead. What would void "
        "Week 9: real charts, a new LCD version, or a retired free model."))
    cx, cy, cw, ch = 5.17, 2.9, 3.0, 1.35
    hub = box(s, cx, cy, cw, ch, DEEP, name="F2 hub")
    tf = hub.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    runs_into(p, "F2 stage-2 verifier", 19, WHITE, bold=True, font=HEAD_FONT)
    left = [("Claims from F1", "reword one, every verdict moves (entanglement)"),
            ("Spans from Nemotron", "a free model that can change or retire (data dependency)"),
            ("Context from the renderer", "versioned, pinned per run")]
    right = [("F3's approval threshold", "set on our score: swap the verifier, re-choose it"),
             ("The review report", "shows Rosa the verdict and the score"),
             ("Undeclared", "anything comparing raw scores across models")]
    bw, bh = 4.1, 1.12
    for i, (head, body) in enumerate(left):
        y = 1.5 + i * 1.32
        box(s, X0, y, bw, bh, WHITE, MINT_LINE, name=f"Input: {head}")
        text(s, X0 + 0.18, y + 0.08, bw - 0.36, bh - 0.12, [[(head, True, DEEP)], [(body, False)]], size=14, space_after=2)
        connector(s, X0 + bw, y + bh / 2, cx, cy + ch / 2)
    xr = SLIDE_W - X0 - bw
    for i, (head, body) in enumerate(right):
        y = 1.5 + i * 1.32
        box(s, xr, y, bw, bh, MINT, name=f"Consumer: {head}")
        text(s, xr + 0.18, y + 0.08, bw - 0.36, bh - 0.12, [[(head, True, TEAL)], [(body, False)]], size=14, space_after=2)
        connector(s, cx + cw, cy + ch / 2, xr, y + bh / 2)
    box(s, X0, 5.62, W_FULL, 0.78, VIOLET_BG, VIOLET, name="Feedback loop")
    text(s, X0 + 0.2, 5.68, W_FULL - 0.4, 0.68, [("Hidden feedback loop, avoided: ", True, VIOLET), ("Rosa's overrides become regression tests, never training labels. Only escalated cases are reviewed, so training on them would teach the verifier only from cases it already doubted.", False)], size=14, anchor=MSO_ANCHOR.MIDDLE)
    text(s, X0, 6.5, W_FULL, 0.4, [("What would void Week 9: ", True, TEAL), ("real charts, a new LCD version, or a retired free model", False)], size=14)
    footer(s)


def slide_every_card(prs):
    s = new_slide(prs, "Also on every card", number=10, notes=(
        "Presenter: Devadarshini. Three things the handout asks of our project. The scoping conditions: decision "
        "support only, synthetic data only, and no clinical reviewer, so a written rubric per criterion settles "
        "interpretation. The labeling plan: all three of us label 120 gold cases against the rubric, 30 of them "
        "together; Cohen's kappa per criterion, and below 0.70 we fix the rubric and relabel; 400 silver cases come "
        "from the manifests, 20 percent audited. And the person-with-AI check for F2 in Week 9: four to six "
        "classmates acting as nurses review cases with and without the evidence view, and we see whether they "
        "catch the near-miss more often, in no more time."))
    cols = [
        ("Scoping conditions", MINT, None, TEAL, [
            "Decision support only: no denial exists, and the nurse can override every criterion",
            "Synthetic data only: Synthea records and Gemma notes with planted difficulty, logged to manifests",
            "No clinical reviewer: a rubric per criterion (the LCD, then ACR, read by people only)"]),
        ("Labeling plan", WHITE, MINT_LINE, DEEP, [
            "Who: all three of us, against the rubric",
            "How many: 120 gold cases (about 1,000 labels), 30 labeled by all three; about 400 silver, 20% audited",
            "Disagreement: Cohen's κ per criterion; below 0.70, fix the rubric and relabel"]),
        ("Person-with-AI check", GREEN_BG, None, GREEN, [
            "For F2, run in Week 9: 4–6 classmates acting as UM nurses, 6 validation cases, consent script, anonymous codes",
            "With and without the evidence view, each person doing both",
            "Better means: more near-misses caught, in no more time"]),
    ]
    w, gap = 3.88, 0.25
    for i, (head, fill, line, hc, body) in enumerate(cols):
        card(s, X0 + i * (w + gap), 1.5, w, 4.55, head, body, fill=fill, line=line, head_color=hc, body_size=15, head_size=18)
    text(s, X0, 6.25, W_FULL, 0.6, [("Row owners on every card: ", True, TEAL), ("baseline Teja · classical Devadarshini · deep and foundation Ishan (F1: rules Ishan, LLM draft Teja). The team owns the splits, metrics, slices and rules.", False)], size=14)
    footer(s)


def slide_questions(prs):
    s = new_slide(prs, "Questions", dark=True, notes=(
        "All three. Take questions. If asked about the other cards: F1 compares rules, a logistic regression and "
        "Nemotron for drafting the criteria, gated on zero dangerous typing errors, with the slice being "
        "broad-category clauses like 'conservative management'. F3 compares B0, a logistic regression, B1 and the "
        "full pipeline for the case decision, gated on false approvals at most 5 percent and no red flag ever sent "
        "to a records request, with the slice being compound negations like Ms. Chen's."))
    s.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(40)
    others = [
        ("F1  Criteria-tree drafting", "Rule-based transcription vs. logistic regression vs. Nemotron 3 Super. Slice: broad-category clauses such as “conservative management”. Gate: zero dangerous typing errors."),
        ("F3  Case decision", "B0 rules vs. logistic regression vs. B1 vs. PolicyLens. Slice: compound-negation red flags (Ms. Chen). Gate: false approvals ≤ 5%, no red flag sent to a records request."),
    ]
    w, gap = 5.9, 0.33
    for i, (head, body) in enumerate(others):
        x = X0 + i * (w + gap)
        box(s, x, 2.5, w, 2.0, DEEP_2, MINT_LINE, name=f"Other card {i + 1}")
        text(s, x + 0.25, 2.65, w - 0.5, 0.5, head, size=19, bold=True, color=WHITE, font=HEAD_FONT)
        text(s, x + 0.25, 3.25, w - 0.5, 1.2, body, size=15, color=MINT_TEXT)
    text(s, X0, 1.55, W_FULL, 0.6, "The other two cards, in one line each. All three are in PolicyLens_Experiment_Cards.pdf.", size=18, color=MINT_TEXT)
    footer(s, dark=True)


# ---- Speaker notes kept across rebuilds --------------------------------------
def read_notes(path: Path):
    """Each slide's notes text body from an existing deck, as XML, or None for a slide without notes."""
    old = Presentation(path)
    bodies = []
    for slide in old.slides:
        ph = slide.notes_slide.notes_placeholder if slide.has_notes_slide else None
        bodies.append(copy.deepcopy(ph._element.txBody) if ph is not None else None)
    return bodies


def write_notes(prs, bodies) -> None:
    if len(bodies) != len(prs.slides):
        raise SystemExit(f"the existing deck has {len(bodies)} slides, the new one {len(prs.slides)}; "
                         "rerun with --fresh-notes, then paste the notes back by hand")
    for slide, body in zip(prs.slides, bodies):
        if body is None:
            continue
        sp = slide.notes_slide.notes_placeholder._element
        sp.replace(sp.txBody, copy.deepcopy(body))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fresh-notes", action="store_true", help="use this script's notes instead of the existing deck's")
    args = ap.parse_args()
    kept = None if args.fresh_notes or not OUT.exists() else read_notes(OUT)

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)
    for build in (slide_title, slide_feature, slide_candidates, slide_splits, slide_metric, slide_rule,
                  slide_table, slide_fallback, slide_debt, slide_every_card, slide_questions):
        build(prs)
    if kept is not None:
        write_notes(prs, kept)
    cp = prs.core_properties
    cp.title = "PolicyLens: Architecture and Tooling Seminar (card F2)"
    cp.author = cp.last_modified_by = "Team Policy Lens"
    cp.subject = "CS6170 AI Capstone, experiment cards"
    cp.comments = ""
    cp.revision = 1
    cp.created = cp.modified = datetime(2026, 10, 27, 12, 0, 0)
    prs.save(OUT)
    print(f"wrote {OUT} ({len(prs.slides)} slides; notes {'kept from the existing deck' if kept else 'from this script'})")


if __name__ == "__main__":
    main()
