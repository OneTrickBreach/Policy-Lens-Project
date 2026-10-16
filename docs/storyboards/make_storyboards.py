"""Build the PolicyLens Interaction Walkthrough storyboards (Week 6) as SVG.

Run from the repository root:
    uv run --no-project --python 3.12 docs/storyboards/make_storyboards.py

Each storyboard is one SVG: a header, row A (PolicyLens is right) and row B
(PolicyLens is wrong). Every row has exactly five panels, each with a stage and
Amershi et al. (2019) guideline tag on top and a one-sentence tagline below.
Two bridge SVGs show Stages 6 and 7 between storyboards. Standard library only.
"""

from __future__ import annotations

import math
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent

# ---- Palette, type, layout -------------------------------------------------
INK = "#1f2d4d"
MUTED = "#6b7280"
FAINT = "#d6dae3"
PAPER = "#ffffff"
GREEN, GREEN_BG = "#2e7d32", "#e6f4ea"
RED, RED_BG = "#c62828", "#fdecea"
AMBER, AMBER_BG = "#a85d00", "#fff1cc"
BLUE, BLUE_BG = "#1a56a8", "#e8f0fe"
GREY_BG = "#f1f3f6"
TAG_BG, TAG_LINE = "#fff4c2", "#c9a227"
HILITE = "#fff59d"
FONT = "'Segoe UI', 'Helvetica Neue', Arial, sans-serif"

PW, PH = 288, 200  # panel size
GAP, MX = 20, 40  # gap between panels, page margin
W = 2 * MX + 5 * PW + 4 * GAP  # 1600
ROW_A, ROW_B, H = 132, 448, 800  # panel tops and page height; taglines may run to four lines


# ---- Text ------------------------------------------------------------------
def t(x, y, s, size=11, anchor="start", weight=400, fill=INK, italic=False):
    extra = ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
        f'font-weight="{weight}" fill="{fill}"{extra}>{escape(s)}</text>'
    )


def wrap(s, width, size):
    """Greedy word wrap using an average glyph width of about 0.53 em."""
    limit = max(6, int(width / (size * 0.53)))
    lines, cur = [], ""
    for word in s.split():
        if cur and len(cur) + 1 + len(word) > limit:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        lines.append(cur)
    return lines


def tp(x, y, s, width, size=11, anchor="start", weight=400, fill=INK, lh=1.25, italic=False):
    """Wrapped text block; y is the first baseline."""
    extra = ' font-style="italic"' if italic else ""
    spans = "".join(
        f'<tspan x="{x:.1f}" dy="{0 if i == 0 else size * lh:.1f}">{escape(line)}</tspan>'
        for i, line in enumerate(wrap(s, width, size))
    )
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
        f'font-weight="{weight}" fill="{fill}"{extra}>{spans}</text>'
    )


# ---- Shapes ----------------------------------------------------------------
def rect(x, y, w, h, fill=PAPER, stroke=INK, sw=1.5, rx=4, dash=None, opacity=1.0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    o = f' opacity="{opacity}"' if opacity < 1 else ""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}{o}/>'
    )


def ln(x1, y1, x2, y2, stroke=INK, sw=2, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round"{d}/>'
    )


def circ(cx, cy, r, fill="none", stroke=INK, sw=2):
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'


def pth(d, stroke=INK, sw=2, fill="none"):
    return (
        f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def arrow(x1, y1, x2, y2, color=INK, sw=2, dash=None, head=8):
    a = math.atan2(y2 - y1, x2 - x1)
    bx, by = x2 - head * math.cos(a), y2 - head * math.sin(a)
    lx, ly = bx + head * 0.55 * math.sin(a), by - head * 0.55 * math.cos(a)
    rx_, ry = bx - head * 0.55 * math.sin(a), by + head * 0.55 * math.cos(a)
    return ln(x1, y1, bx, by, color, sw, dash) + (
        f'<polygon points="{x2:.1f},{y2:.1f} {lx:.1f},{ly:.1f} {rx_:.1f},{ry:.1f}" fill="{color}"/>'
    )


# ---- Icons -----------------------------------------------------------------
def check(x, y, s=12, color=GREEN, sw=2.6):
    return pth(f"M{x:.1f},{y:.1f} l{s * 0.35:.1f},{s * 0.38:.1f} l{s * 0.65:.1f},{-s * 0.8:.1f}", color, sw)


def cross(x, y, s=10, color=RED, sw=2.4):
    return ln(x, y, x + s, y + s, color, sw) + ln(x + s, y, x, y + s, color, sw)


def qmark(cx, cy, r=9, color=AMBER):
    return circ(cx, cy, r, AMBER_BG, color, 1.8) + t(cx, cy + r * 0.48, "?", r * 1.45, "middle", 800, color)


def pill(x, y, s, fill=TAG_BG, stroke=TAG_LINE, color=INK, size=10, weight=700, pad=7):
    """Rounded label centred on (x, y)."""
    w = len(s) * size * 0.58 + 2 * pad
    h = size + 8
    return rect(x - w / 2, y - h / 2, w, h, fill, stroke, 1.2, h / 2) + t(
        x, y + size * 0.36, s, size, "middle", weight, color
    )


def datechip(x, y, s, color=BLUE, bg=BLUE_BG):
    """A small date label whose left edge is at x, vertically centred on y."""
    w = len(s) * 9 * 0.6 + 12
    return rect(x, y - 8, w, 16, bg, color, 1.1, 8) + t(x + w / 2, y + 3.3, s, 9, "middle", 700, color)


def lens(x, y, r=5, color=BLUE):
    return circ(x, y, r, PAPER, color, 1.8) + ln(x + r * 0.7, y + r * 0.7, x + r * 1.6, y + r * 1.6, color, 2.2)


def policylens(x, y, w=88, h=28):
    return (
        rect(x, y, w, h, BLUE_BG, BLUE, 1.6, 6)
        + lens(x + 13, y + h / 2 - 1)
        + t(x + 25, y + h / 2 + 4, "PolicyLens", 11, weight=700, fill=BLUE)
    )


def verifier_box(x, y, w=96, h=30):
    """The separate stage-2 verifier, drawn apart from PolicyLens's extractor."""
    return rect(x, y, w, h, BLUE_BG, BLUE, 1.6, 6) + check(x + 9, y + h / 2, 11, BLUE, 2.2) + t(
        x + 28, y + h / 2 + 4, "Verifier", 11, weight=700, fill=BLUE
    )


def office(x, y, w=64, h=50, label="doctor's office"):
    """A clinic building with a cross on its front."""
    return "".join(
        [
            pth(f"M{x - 4},{y} L{x + w / 2},{y - 18} L{x + w + 4},{y}", INK, 2),
            rect(x, y, w, h, PAPER, INK, 1.8, 1),
            rect(x + w / 2 - 8, y + h - 20, 16, 20, FAINT, INK, 1.4, 1),
            ln(x + w / 2, y + 8, x + w / 2, y + 22, RED, 2.6),
            ln(x + w / 2 - 7, y + 15, x + w / 2 + 7, y + 15, RED, 2.6),
            t(x + w / 2, y + h + 14, label, 9.5, "middle", 600, MUTED),
        ]
    )


def person(x, y, mood="neutral", label=None, nurse=False, s=1.0, reach=None, color=INK):
    """Stick figure; (x, y) is the head centre. reach: None, 'right' or 'left'."""
    r = 10 * s
    o = [circ(x, y, r, PAPER, color, 2)]
    o.append(circ(x - 3.6 * s, y - 2 * s, 1.1 * s, color, color, 1))
    o.append(circ(x + 3.6 * s, y - 2 * s, 1.1 * s, color, color, 1))
    mouths = {
        "smile": f"M{x - 4 * s:.1f},{y + 3 * s:.1f} Q{x:.1f},{y + 7.5 * s:.1f} {x + 4 * s:.1f},{y + 3 * s:.1f}",
        "sad": f"M{x - 4 * s:.1f},{y + 6.5 * s:.1f} Q{x:.1f},{y + 2.5 * s:.1f} {x + 4 * s:.1f},{y + 6.5 * s:.1f}",
        "neutral": f"M{x - 3.5 * s:.1f},{y + 4.5 * s:.1f} L{x + 3.5 * s:.1f},{y + 4.5 * s:.1f}",
        "worried": f"M{x - 3.5 * s:.1f},{y + 5.5 * s:.1f} Q{x:.1f},{y + 3 * s:.1f} {x + 3.5 * s:.1f},{y + 5.5 * s:.1f}",
    }
    o.append(pth(mouths[mood], color, 1.4))
    if mood == "worried":
        o.append(ln(x - 6 * s, y - 6.5 * s, x - 2 * s, y - 5 * s, color, 1.2))
        o.append(ln(x + 6 * s, y - 6.5 * s, x + 2 * s, y - 5 * s, color, 1.2))
    neck, hip = y + r, y + r + 34 * s
    o.append(ln(x, neck, x, hip, color, 2.2))
    sh = neck + 9 * s
    left = (x - 16 * s, sh + 16 * s)
    right = (x + 16 * s, sh + 16 * s)
    if reach == "right":
        right = (x + 25 * s, sh - 3 * s)
    if reach == "left":
        left = (x - 25 * s, sh - 3 * s)
    o.append(ln(x, sh, *left, color, 2.2))
    o.append(ln(x, sh, *right, color, 2.2))
    o.append(ln(x, hip, x - 12 * s, hip + 26 * s, color, 2.2))
    o.append(ln(x, hip, x + 12 * s, hip + 26 * s, color, 2.2))
    if nurse:  # a small badge with a cross marks Rosa, the UM nurse
        bx, by = x + 3.5 * s, neck + 11 * s
        o.append(rect(bx, by, 9 * s, 9 * s, PAPER, RED, 1.2, 1.5))
        o.append(ln(bx + 4.5 * s, by + 2 * s, bx + 4.5 * s, by + 7 * s, RED, 1.6))
        o.append(ln(bx + 2 * s, by + 4.5 * s, bx + 7 * s, by + 4.5 * s, RED, 1.6))
    if label:
        o.append(t(x, hip + 26 * s + 13, label, 10, "middle", 600, MUTED))
    return "".join(o)


def rosa(x=34, y=100, mood="neutral", reach=None):
    return person(x, y, mood, "Rosa", nurse=True, reach=reach)


def monitor(x, y, w, h, title="PolicyLens"):
    """A screen with a title band and a stand; content goes inside by the caller."""
    return "".join(
        [
            rect(x, y, w, h, PAPER, INK, 2, 5),
            rect(x + 1, y + 1, w - 2, 17, BLUE_BG, BLUE_BG, 0, 4),
            ln(x + 1, y + 18, x + w - 1, y + 18, INK, 1),
            lens(x + 11, y + 9, 3.6),
            t(x + 20, y + 13, title, 9.5, weight=700, fill=BLUE),
            ln(x + w / 2, y + h, x + w / 2, y + h + 8, INK, 2),
            ln(x + w / 2 - 16, y + h + 8, x + w / 2 + 16, y + h + 8, INK, 2),
        ]
    )


def doc(x, y, w, h, title=None, lines=(), hi=(), size=9.5, fold=10, color=INK):
    """A page with a folded corner. A None line draws a grey bar; hi holds highlighted line indices."""
    o = [
        pth(f"M{x},{y} H{x + w - fold} L{x + w},{y + fold} V{y + h} H{x} Z", color, 1.6, PAPER),
        pth(f"M{x + w - fold},{y} V{y + fold} H{x + w}", color, 1.2),
    ]
    cy = y + 15
    if title:
        o.append(t(x + 7, cy, title, size, weight=700))
        cy += size + 6
    for i, line in enumerate(lines):
        if i in hi:
            o.append(rect(x + 4, cy - size, w - 10, size + 4, HILITE, "none", 0, 2))
        if line is None:
            o.append(ln(x + 8, cy - size * 0.35, x + w - 14, cy - size * 0.35, FAINT, 3))
        else:
            o.append(t(x + 7, cy, line, size))
        cy += size + 5
    return "".join(o)


def tray(x, y, w, h, title, count, color, bg, sub=None):
    o = [rect(x, y, w, h, bg, color, 1.6, 5), t(x + 8, y + 15, title, 10, weight=700, fill=color)]
    if sub:
        o.append(t(x + 8, y + 27, sub, 9, fill=color))
    o.append(t(x + w - 8, y + h - 7, count, 17, "end", 800, color))
    return "".join(o)


def clock(cx, cy, r, hour, minute=0):
    o = [circ(cx, cy, r, PAPER, INK, 2)]
    for k in range(12):
        a = math.radians(k * 30)
        o.append(ln(cx + r * 0.78 * math.sin(a), cy - r * 0.78 * math.cos(a), cx + r * 0.92 * math.sin(a), cy - r * 0.92 * math.cos(a), INK, 1.2))
    ha = math.radians(((hour % 12) + minute / 60) * 30)
    ma = math.radians(minute * 6)
    o.append(ln(cx, cy, cx + r * 0.5 * math.sin(ha), cy - r * 0.5 * math.cos(ha), INK, 2.4))
    o.append(ln(cx, cy, cx + r * 0.75 * math.sin(ma), cy - r * 0.75 * math.cos(ma), INK, 1.6))
    o.append(circ(cx, cy, 1.6, INK, INK, 1))
    return "".join(o)


def calendar(x, y, w, h, month, day, color=RED):
    return "".join(
        [
            rect(x, y, w, h, PAPER, INK, 1.6, 4),
            rect(x + 1, y + 1, w - 2, 15, color, color, 0, 3),
            t(x + w / 2, y + 12, month, 9, "middle", 700, PAPER),
            t(x + w / 2, y + h - 10, day, 22, "middle", 800),
            ln(x + w * 0.3, y - 4, x + w * 0.3, y + 5, INK, 2),
            ln(x + w * 0.7, y - 4, x + w * 0.7, y + 5, INK, 2),
        ]
    )


def bubble(x, y, w, h, s, tail_x, tail_y, size=10.5):
    tx = min(max(tail_x, x + 14), x + w - 14)
    return "".join(
        [
            pth(f"M{tx - 7:.1f},{y + h - 1:.1f} L{tail_x:.1f},{tail_y:.1f} L{tx + 7:.1f},{y + h - 1:.1f}", INK, 1.6, PAPER),
            rect(x, y, w, h, PAPER, INK, 1.6, 10),
            rect(tx - 6, y + h - 3, 12, 4, PAPER, "none", 0, 0),
            tp(x + w / 2, y + 17, s, w - 16, size, "middle", 600, italic=True),
        ]
    )


def button(x, y, w, h, s, kind="plain", color=GREEN, size=10, tick=False):
    if kind == "selected":
        fill, stroke, fg = color, color, PAPER
    elif kind == "primary":
        fill, stroke, fg = BLUE, BLUE, PAPER
    else:
        fill, stroke, fg = PAPER, MUTED, INK
    o = [rect(x, y, w, h, fill, stroke, 1.6, 5)]
    if tick:
        o.append(check(x + 10, y + h / 2, 10, fg, 2.2))
        o.append(t(x + w / 2 + 8, y + h / 2 + 3.6, s, size, "middle", 700, fg))
    else:
        o.append(t(x + w / 2, y + h / 2 + 3.6, s, size, "middle", 700, fg))
    return "".join(o)


def cursor(x, y, s=1.0):
    pts = [(0, 0), (0, 15), (4, 11.5), (7, 17.5), (9.5, 16.5), (6.5, 10.5), (11.5, 10.5)]
    p = " ".join(f"{x + a * s:.1f},{y + b * s:.1f}" for a, b in pts)
    return f'<polygon points="{p}" fill="{INK}" stroke="{PAPER}" stroke-width="1.2" stroke-linejoin="round"/>'


def meter(x, y, w, frac, color, h=8):
    return rect(x, y, w, h, FAINT, "none", 0, h / 2) + rect(x, y, w * frac, h, color, "none", 0, h / 2)


def toggle(x, y, on=True):
    fill = GREEN if on else FAINT
    knob = x + 22 if on else x + 8
    return rect(x, y, 30, 16, fill, fill, 0, 8) + circ(knob, y + 8, 6, PAPER, PAPER, 1)


def envelope(x, y, w, h):
    return rect(x, y, w, h, PAPER, INK, 1.6, 2) + pth(f"M{x},{y} L{x + w / 2},{y + h * 0.55} L{x + w},{y}", INK, 1.4)


def scanner(cx, cy, r=36):
    """An MRI scanner seen from the front, with a patient lying on the bed."""
    return "".join(
        [
            rect(cx - r - 6, cy + r - 6, 2 * r + 12, 10, FAINT, INK, 1.4, 2),
            circ(cx, cy, r, PAPER, INK, 3),
            circ(cx, cy, r * 0.52, PAPER, INK, 2),
            rect(cx - r * 0.45, cy + r * 0.1, r * 1.75, 7, PAPER, INK, 1.4, 2),
            circ(cx + r * 1.12, cy + r * 0.02, 5, PAPER, INK, 1.6),
            ln(cx + r * 0.1, cy + r * 0.02, cx + r * 0.95, cy + r * 0.02, INK, 2),
        ]
    )


def card(x, y, w, h, accent, bg=PAPER, label=None, label_color=None):
    """A quote card with a coloured left edge and an optional small label."""
    o = [rect(x, y, w, h, bg, FAINT, 1.2, 4), rect(x, y, 4, h, accent, accent, 0, 1)]
    if label:
        o.append(t(x + 10, y + 13, label, 9, weight=700, fill=label_color or accent))
    return "".join(o)


def why_box(x, y, w, h, s, size=9.5):
    """The free-text reason Rosa writes down with a correction."""
    return rect(x, y, w, h, PAPER, INK, 1.4, 4) + t(x + 8, y + 16, "Why:", 9.5, weight=700, fill=MUTED) + tp(
        x + 8, y + 31, s, w - 16, size
    )


# ---- Storyboard 1: evidence citation ----------------------------------------
def f1_a1():
    rows = [
        (True, "Signed, dated order"),
        (True, "Red flags: none found"),
        (True, "4+ weeks of therapy"),
        (False, "Will the MRI change treatment?"),
    ]
    o = [rosa(), monitor(68, 26, 210, 150, "PolicyLens 1.0 · new case")]
    o.append(t(78, 60, "Lumbar MRI request", 10, weight=700))
    for i, (ok, label) in enumerate(rows):
        y = 84 + i * 22
        o.append(check(80, y - 3, 10) if ok else qmark(85, y - 4, 7))
        o.append(t(98, y, label, 9.5, weight=400 if ok else 700, fill=INK if ok else AMBER))
    o.append(t(98, y + 14, "needs your review", 9, fill=AMBER, italic=True))
    return o


def f1_a2():
    rows = [
        ("4+ weeks of therapy", "“Completed 6 weeks of PT.”", "Sep 30"),
        ("Findings documented", "“Positive straight-leg raise.”", "Oct 2"),
        ("Signed, dated order", "“MRI lumbar spine, signed.”", "Oct 6"),
    ]
    o = [monitor(12, 26, 264, 154, "PolicyLens 1.0 · sentence and date for each rule")]
    for i, (rule, quote, date) in enumerate(rows):
        y = 52 + i * 42
        o += [card(20, y, 248, 36, BLUE), t(30, y + 14, rule, 9.5, weight=700)]
        o += [t(30, y + 29, quote, 9.5, italic=True), datechip(214, y + 18, date)]
    return o


def f1_a3():
    return [
        rosa(reach="right"),
        doc(84, 26, 180, 162, "Doctor's note · Sep 30", [None, None, "“Completed 6 weeks of PT,", "no improvement.”", None, None, None, None], hi=(2, 3)),
        cursor(222, 84),
    ]


def f1_a4():
    return [
        rosa(mood="smile", reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.0 · new case"),
        check(84, 62, 13),
        t(104, 64, "Everything matches", 11, weight=800, fill=GREEN),
        t(104, 80, "every sentence found and dated", 9.5, fill=GREEN),
        button(84, 104, 180, 32, "Approve MRI", "selected", GREEN, 11, tick=True),
        cursor(236, 124),
    ]


def f1_a5():
    return [
        rect(10, 44, 126, 104, GREEN_BG, GREEN, 1.6, 6),
        check(22, 68, 14),
        t(44, 72, "Approved", 13, weight=800, fill=GREEN),
        t(22, 98, "each rule's sentence", 9.5),
        t(22, 113, "and its date go with it", 9.5),
        envelope(146, 70, 30, 20),
        arrow(142, 100, 186, 100, INK, 2),
        office(200, 76),
    ]


def f1_b1():
    return [
        doc(10, 28, 196, 160, "Mr. Diaz · progress note · Oct 1", [None, None], size=9.5),
        rect(18, 84, 178, 62, GREY_BG, MUTED, 1.2, 4, dash="4 3"),
        t(26, 99, "copied and pasted from March 12", 9, weight=700, fill=MUTED, italic=True),
        t(26, 124, "“Has not started therapy.”", 11, weight=700, italic=True),
        ln(26, 168, 180, 168, FAINT, 3),
        calendar(220, 54, 58, 58, "MAR", "12", MUTED),
        t(249, 130, "old text", 9.5, "middle", 700, MUTED),
    ]


def f1_b2():
    return [
        doc(10, 30, 74, 62, "Mar 12", [None, None], size=9, color=MUTED),
        t(14, 106, "copied", 9, weight=700, fill=MUTED, italic=True),
        doc(10, 116, 74, 62, "Sep 28", [None, None], size=9),
        arrow(88, 64, 104, 92, MUTED, 1.8),
        arrow(88, 146, 104, 112, INK, 1.8),
        policylens(106, 88),
        qmark(204, 80, 9),
        arrow(196, 102, 214, 102, AMBER, 2.2),
        t(248, 62, "to Rosa", 9, "middle", 700, MUTED),
        rect(216, 70, 64, 66, AMBER_BG, AMBER, 1.6, 5),
        t(248, 90, "unsure", 11, "middle", 800, AMBER),
        t(248, 106, "the notes", 9, "middle", 400, AMBER),
        t(248, 120, "disagree", 9, "middle", 400, AMBER),
    ]


def f1_b3():
    return [
        monitor(10, 26, 268, 154, "PolicyLens 1.0 · Mr. Diaz · both notes"),
        rect(20, 54, 120, 112, GREY_BG, MUTED, 1.4, 5),
        datechip(28, 70, "Mar 12 · copied", MUTED, PAPER),
        tp(28, 98, "“Has not started therapy.”", 104, 10.5, italic=True),
        rect(148, 54, 120, 112, GREEN_BG, GREEN, 1.4, 5),
        datechip(156, 70, "Sep 28 · newer", GREEN, PAPER),
        tp(156, 98, "“Completed 6 weeks of PT, no improvement.”", 104, 10.5, italic=True),
    ]


def f1_b4():
    return [
        rosa(40, 100),
        rect(86, 34, 192, 96, GREEN_BG, GREEN, 1.8, 6),
        datechip(96, 52, "Sep 28 · newer note", GREEN, PAPER),
        tp(96, 82, "“Completed 6 weeks of PT, no improvement.”", 172, 11.5, weight=600, italic=True),
        rect(112, 142, 150, 34, GREY_BG, MUTED, 1.2, 4, opacity=0.55),
        t(120, 163, "Mar 12, copied: not started", 9, fill=MUTED, italic=True),
    ]


def f1_b5():
    return [
        rosa(reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.0 · Mr. Diaz"),
        t(80, 56, "4+ weeks of therapy", 10, weight=700),
        button(82, 66, 86, 26, "Met", "selected", GREEN, tick=True),
        button(176, 66, 88, 26, "Not met"),
        cursor(158, 86),
        why_box(82, 102, 182, 58, "March text was copied forward; the Sep 28 note says PT is done.", 9),
    ]


# ---- Storyboard 2: support check --------------------------------------------
def f2_a1():
    o = [rosa(), monitor(68, 26, 210, 150, "PolicyLens 1.1 · your queue")]
    o += [rect(78, 50, 190, 40, BLUE_BG, BLUE, 1.4, 4), t(88, 66, "Mr. Lee · lumbar MRI", 10, weight=700), t(88, 81, "new case, just arrived", 9, fill=MUTED)]
    o += [rect(78, 98, 190, 30, PAPER, FAINT, 1.2, 4), ln(88, 113, 230, 113, FAINT, 4)]
    o += [rect(78, 134, 190, 30, PAPER, FAINT, 1.2, 4), ln(88, 149, 210, 149, FAINT, 4)]
    o.append(cursor(240, 72))
    return o


def f2_a2():
    return [
        rect(10, 50, 118, 92, BLUE_BG, BLUE, 1.6, 6),
        t(20, 68, "Rule", 10, weight=700, fill=BLUE),
        tp(20, 88, "“at least four weeks of therapy”", 100, 10.5, italic=True),
        arrow(130, 96, 158, 96, AMBER, 2.2),
        doc(162, 30, 116, 156, "PT note", [None, "“Completed six", "weeks of physical", "therapy.”", None, None], hi=(1, 2, 3)),
    ]


def f2_a3():
    return [
        rect(14, 36, 262, 68, GREEN_BG, GREEN, 1.6, 6),
        check(28, 70, 16),
        t(54, 64, "Check 1: found", 11.5, weight=700, fill=GREEN),
        t(54, 84, "word for word in Mr. Lee's chart", 10),
        doc(96, 118, 56, 70, None, [None, None, None, None], hi=(2,), size=8),
        lens(176, 148, 14),
    ]


def f2_a4():
    return [
        rect(14, 32, 262, 36, GREEN_BG, GREEN, 1.4, 6),
        check(24, 51, 11),
        t(44, 55, "Check 1: found in the chart", 10, weight=700, fill=GREEN),
        rect(14, 78, 262, 106, GREEN_BG, GREEN, 1.8, 6),
        check(26, 108, 15),
        t(50, 104, "Check 2: proves the rule", 11.5, weight=700, fill=GREEN),
        t(50, 122, "a separate verifier reads it", 10),
        meter(50, 138, 170, 0.94, GREEN),
        t(228, 146, "0.94", 10, weight=800, fill=GREEN),
        t(50, 168, "support score: high", 9.5, weight=600, fill=MUTED),
    ]


def f2_a5():
    return [
        rosa(42, 100, "smile", reach="right"),
        monitor(84, 34, 190, 126, "PolicyLens 1.1 · Mr. Lee"),
        check(96, 66, 11),
        t(114, 69, "Both checks passed", 10, weight=700, fill=GREEN),
        button(96, 82, 166, 32, "Approve MRI", "selected", GREEN, 11, tick=True),
        cursor(236, 102),
        t(96, 140, "sent to the office with both checks", 9, fill=MUTED),
    ]


def f2_b1():
    return [
        doc(12, 30, 174, 150, "PT note · Oct 9", [None, "“Started physical therapy", "last week.”", None, None, None], hi=(1, 2), size=10),
        calendar(206, 56, 66, 66, "OCT", "16"),
        t(239, 140, "request sent", 9.5, "middle", 700, MUTED),
    ]


def f2_b2():
    return [
        verifier_box(14, 36),
        arrow(62, 68, 62, 84, INK, 1.8),
        rect(14, 88, 166, 88, AMBER_BG, AMBER, 1.6, 6),
        t(24, 106, "Leans: proves the rule", 10, weight=700, fill=AMBER),
        meter(24, 120, 116, 0.41, AMBER),
        t(146, 128, "0.41", 10, weight=800, fill=AMBER),
        t(24, 150, "support score: low", 9.5, weight=600, fill=AMBER),
        t(24, 166, "so it does not decide", 9.5, fill=AMBER, italic=True),
        arrow(184, 132, 208, 132, AMBER, 2.2),
        t(244, 76, "to Rosa", 9, "middle", 700, MUTED),
        rect(210, 84, 70, 92, PAPER, INK, 1.4, 5),
        rect(216, 92, 58, 34, AMBER_BG, AMBER, 1.4, 4),
        t(245, 106, "low", 9.5, "middle", 800, AMBER),
        t(245, 119, "score", 9.5, "middle", 800, AMBER),
        ln(220, 142, 270, 142, FAINT, 4),
        ln(220, 158, 260, 158, FAINT, 4),
    ]


def f2_b3():
    return [
        monitor(10, 26, 268, 154, "PolicyLens 1.1 · Mr. Lee"),
        rect(20, 52, 118, 66, BLUE_BG, BLUE, 1.4, 5),
        t(28, 68, "Rule", 9.5, weight=700, fill=BLUE),
        tp(28, 84, "“at least four weeks of therapy”", 104, 9.5, italic=True),
        rect(150, 52, 118, 66, AMBER_BG, AMBER, 1.4, 5),
        t(158, 68, "Sentence · score 0.41", 9, weight=700, fill=AMBER),
        tp(158, 84, "“started physical therapy last week”", 104, 9.5, italic=True),
        t(20, 136, "needed", 9, weight=700, fill=MUTED),
        meter(64, 129, 204, 1.0, FAINT),
        t(20, 156, "found", 9, weight=700, fill=AMBER),
        meter(64, 149, 204, 0.25, AMBER),
        t(64, 172, "1 week of 4", 9, weight=700, fill=AMBER),
    ]


def f2_b4():
    return [
        rosa(reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.1 · Mr. Lee"),
        t(80, 56, "4+ weeks of therapy", 10, weight=700),
        button(82, 66, 82, 26, "Met"),
        button(172, 66, 92, 26, "Not met", "selected", RED),
        cursor(250, 84),
        why_box(82, 102, 182, 52, "One week of PT, not four."),
    ]


def f2_b5():
    return [
        t(144, 42, "PolicyLens never denies; the physician decides.", 9, "middle", 600, MUTED, italic=True),
        rosa(38, 98),
        arrow(64, 124, 188, 124, INK, 2),
        rect(72, 62, 110, 48, PAPER, INK, 1.4, 4),
        t(80, 80, "Mr. Lee · not met", 9.5, weight=700, fill=RED),
        t(80, 96, "1 week of PT, not 4", 9, fill=INK),
        person(226, 98, "neutral", "physician reviewer"),
    ]


# ---- Storyboard 3: case routing ---------------------------------------------
def f3_a1():
    return [
        bubble(50, 22, 172, 50, "“The weakness in my foot is getting worse.”", 54, 84),
        person(46, 104, "worried", "Ms. Chen"),
        person(176, 104, "neutral", "doctor", reach="right"),
        doc(206, 92, 74, 84, "Note", ["worsening", "weakness,", "left foot"], hi=(0, 1, 2), size=9),
    ]


def f3_a2():
    return [
        policylens(12, 62),
        arrow(102, 76, 122, 70, INK, 1.8),
        doc(126, 30, 152, 92, "Doctor's note", [None, "“worsening weakness", "in her left foot”", None], hi=(1, 2)),
        arrow(202, 124, 202, 138, RED, 2),
        rect(28, 142, 250, 40, RED_BG, RED, 1.6, 6),
        t(153, 167, "Red flag found: worsening weakness", 10.5, "middle", 800, RED),
    ]


def f3_a3():
    return [
        rect(12, 44, 178, 84, GREEN_BG, GREEN, 1.8, 6),
        check(26, 82, 18),
        t(56, 80, "Approved", 15, weight=800, fill=GREEN),
        t(56, 102, "urgent MRI", 12, weight=700, fill=GREEN),
        t(26, 120, "red flag: no four-week wait", 9, fill=GREEN),
        clock(240, 64, 22, 10, 2),
        t(240, 104, "within minutes", 9.5, "middle", 600, MUTED),
        scanner(84, 160, 20),
    ]


def f3_a4():
    return [
        rosa(),
        monitor(68, 26, 210, 150, "PolicyLens 1.2 · audit sample"),
        t(78, 52, "a random share of automatic approvals", 9, fill=MUTED, italic=True),
        card(78, 60, 190, 90, GREEN),
        t(88, 76, "Ms. Chen · approved: red flag", 9.5, weight=700),
        tp(88, 98, "“worsening weakness in her left foot”", 172, 10, italic=True),
        t(88, 140, "doctor's note, Oct 14", 8.5, fill=MUTED),
        t(78, 168, "the safeguard our proposal recommends", 8.5, fill=MUTED, italic=True),
    ]


def f3_a5():
    return [
        rosa(mood="smile", reach="right"),
        monitor(72, 30, 206, 122, "PolicyLens 1.2 · audit sample"),
        t(84, 64, "Was the system right?", 10.5, weight=700),
        button(84, 78, 86, 30, "Yes", "selected", GREEN, tick=True),
        button(178, 78, 86, 30, "No"),
        cursor(150, 98),
        pill(175, 182, "confirmation logged", GREEN_BG, GREEN, GREEN, 9.5),
    ]


def f3_b1():
    return [
        person(38, 104, "worried", "Ms. Chen"),
        doc(76, 36, 202, 128, "Ms. Chen · doctor's note", [None, "“No numbness; worsening", "weakness in her foot.”", None, None], size=10.5),
    ]


def f3_b2():
    return [
        rect(10, 34, 128, 104, RED_BG, RED, 1.6, 6),
        t(20, 52, "Reading 1", 10, weight=800, fill=RED),
        t(20, 72, "“no” covers both", 10),
        t(20, 92, "numbness and weakness", 9.5),
        t(20, 120, "no red flag", 11, weight=800, fill=RED),
        cross(116, 110, 12, RED, 2.8),
        rect(150, 34, 128, 104, PAPER, INK, 1.6, 6),
        t(160, 52, "Reading 2", 10, weight=800),
        t(160, 72, "“no” covers", 10),
        t(160, 92, "numbness only", 9.5),
        t(160, 120, "red flag", 11, weight=800),
        qmark(30, 164, 10),
        t(48, 168, "The two readings disagree", 11, weight=800, fill=AMBER),
    ]


def f3_b3():
    return [
        policylens(12, 94),
        qmark(108, 92, 10),
        tray(196, 24, 84, 38, "Decided", "", MUTED, GREY_BG),
        arrow(102, 100, 192, 48, MUTED, 1.8, "5 4"),
        cross(140, 66, 12, RED, 2.8),
        arrow(102, 116, 150, 128, AMBER, 2.2),
        rect(154, 84, 126, 102, PAPER, INK, 1.6, 5),
        t(162, 99, "Rosa's queue", 9.5, weight=700, fill=MUTED),
        rect(160, 106, 114, 34, AMBER_BG, AMBER, 1.6, 4),
        t(166, 120, "1st: unsure, urgent", 9.5, weight=700, fill=AMBER),
        t(166, 133, "possible red flag", 9, fill=AMBER),
        ln(166, 154, 266, 154, FAINT, 4),
        ln(166, 170, 250, 170, FAINT, 4),
    ]


def f3_b4():
    return [
        rosa(mood="worried"),
        monitor(68, 26, 210, 150, "PolicyLens 1.2 · Ms. Chen"),
        qmark(86, 56, 8),
        t(100, 60, "Our two readings disagree", 10, weight=800, fill=AMBER),
        rect(78, 72, 190, 58, PAPER, FAINT, 1.2, 4),
        t(86, 92, "“No numbness;", 11, italic=True),
        ln(86, 97, 168, 97, AMBER, 2.4),
        t(86, 115, "worsening weakness in her foot.”", 10.5, italic=True),
        ln(86, 120, 220, 120, RED, 2.4),
        t(78, 148, "Reading 1: no red flag", 9.5, fill=MUTED),
        t(78, 164, "Reading 2: red flag", 9.5, weight=700, fill=RED),
    ]


def f3_b5():
    return [
        rosa(reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.2 · Ms. Chen"),
        button(82, 48, 182, 32, "Approve urgent MRI", "selected", GREEN, 10.5, tick=True),
        cursor(246, 68),
        why_box(82, 92, 182, 66, "“No” covers numbness only; the weakness is worsening, a red flag.", 9),
    ]


# ---- Bridges: Stages 6 and 7 between storyboards ----------------------------
def bridge_1():
    return [
        person(70, 102, "smile", "Rosa", nurse=True),
        calendar(112, 40, 56, 56, "LATER", "+2w", BLUE),
        monitor(196, 26, 420, 150, "PolicyLens · what changed in version 1.1"),
        t(212, 64, "When copied text disagrees with a newer note, it shows the newest first.", 11.5, weight=700),
        t(212, 92, "•  Learned from 9 nurse corrections, including yours.", 11.5),
        t(212, 116, "•  Tested on held-back cases before release.", 11.5),
        t(212, 140, "•  See the corrections it learned from  ›", 11.5, fill=BLUE, weight=600),
    ]


def bridge_2():
    return [
        person(70, 102, "smile", "Rosa", nurse=True),
        monitor(130, 26, 486, 150, "PolicyLens · version 1.2 and your settings"),
        t(146, 62, "The verifier now compares durations with the rule: one week is not four.", 11.5, weight=700),
        t(146, 86, "•  Learned from 12 nurse notes, including yours; passed the test cases first.", 11),
        rect(146, 106, 456, 52, BLUE_BG, BLUE, 1.2, 5),
        toggle(160, 124),
        t(202, 137, "Always show me the support score beside each sentence", 12, weight=700, fill=BLUE),
    ]


# ---- Content ----------------------------------------------------------------
READER = "Reader: Rosa, a utilization management (UM) nurse at a Medicare Advantage plan."

STORYBOARDS = [
    {
        "file": "storyboard-1-evidence-citation",
        "title": "Storyboard 1 of 3 · Evidence citation",
        "subtitle": f"AI feature: the system cites the chart sentence that decides each criterion, along with its date.   {READER}",
        "A": [
            (["S1 / G1"], "A case arrives on Rosa's screen. One rule still needs her review.", f1_a1, False),
            (["S5 / G11"], "For each rule, the system shows the sentence it used and the date it was written.", f1_a2, False),
            (["S2 / G4"], "Rosa clicks the sentence to see it in the full doctor's note.", f1_a3, True),
            (["S1 / G2"], "Everything matches, so she approves the MRI.", f1_a4, False),
            (["S7 / G16"], "The approval goes back to the doctor's office with each sentence and its date.", f1_a5, False),
        ],
        "B": [
            (["S2 / G4"], "Mr. Diaz's records have an old note, copied and pasted from March, saying he hasn't started therapy.", f1_b1, False),
            (["S5 / G10"], "The system reads the old note, but notices a newer note says something different, so it warns Rosa it's unsure.", f1_b2, False),
            (["S5 / G11"], "It shows her both notes, side by side, with their dates.", f1_b3, False),
            (["S1 / G2"], "Rosa sees the newer note says therapy is done.", f1_b4, True),
            (["S4 / G9", "S7 / G15"], "She marks the rule as met and writes down why.", f1_b5, False),
        ],
        "stages": "B, Stage 4: G9, Rosa corrects the rule and writes why (B5).   Stage 5: G10, the system warns it is unsure (B2); G11, it shows both notes with their dates (B3).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.3, collection): our copy-forward injection only buries the correct fact "
            "inside repeated text; it never carries an outdated sentence forward under an old date, so the pipeline never learned "
            "to prefer the newer note."
        ),
    },
    {
        "file": "storyboard-2-support-check",
        "title": "Storyboard 2 of 3 · Support check",
        "subtitle": f"AI feature: a separate verifier decides whether the cited sentence actually proves the criterion.   {READER}",
        "A": [
            (["S1 / G1"], "A case for Mr. Lee arrives on Rosa's screen.", f2_a1, False),
            (["S2 / G4"], "The rule about four weeks of therapy shows the sentence “completed six weeks of physical therapy.”", f2_a2, False),
            (["S5 / G11"], "The screen shows the first check: the sentence was found in Mr. Lee's chart.", f2_a3, False),
            (["S1 / G2"], "And the second: a separate verifier says the sentence proves the rule.", f2_a4, True),
            (["S7 / G16"], "Rosa approves the MRI.", f2_a5, False),
        ],
        "B": [
            (["S2 / G4"], "A note says “started physical therapy last week.”", f2_b1, False),
            (["S5 / G10"], "The verifier leans toward saying this proves the rule, but its score is low, so the case goes to Rosa.", f2_b2, False),
            (["S5 / G11"], "The screen shows the rule (“at least four weeks of therapy”) next to the sentence, with the low score, so the gap is easy to see.", f2_b3, True),
            (["S4 / G9", "S7 / G15"], "Rosa sees one week isn't four. She marks the rule as not met and writes down why.", f2_b4, False),
            (["S7 / G16"], "She passes the case to the physician reviewer.", f2_b5, False),
        ],
        "stages": "B, Stage 4: G9, Rosa marks the rule not met and writes why (B4).   Stage 5: G10, the low score sends the case to Rosa (B2); G11, the rule and the sentence side by side (B3).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.2, errors and noise): silver labels record what the generator meant, not "
            "what it wrote; where a planted near-miss was labeled as support, the verifier learned to lean toward “proves.”"
        ),
    },
    {
        "file": "storyboard-3-case-routing",
        "title": "Storyboard 3 of 3 · Case routing",
        "subtitle": (
            "AI feature: the aggregator combines the results for all criteria and decides whether to approve, escalate to Rosa, "
            f"or request more documents. Red-flag cases are approved for urgent imaging right away.   {READER}"
        ),
        "A": [
            (["S2 / G4"], "Ms. Chen tells her doctor the weakness in her foot is getting worse, a red flag.", f3_a1, False),
            (["S5 / G11"], "The system finds that sentence.", f3_a2, False),
            (["S2 / G3"], "It approves an urgent MRI immediately.", f3_a3, False),
            (["S1 / G2"], "Later, in the plan's audit sample of automatic approvals, Rosa sees this approval with its cited sentence.", f3_a4, True),
            (["S7 / G15"], "She confirms the system was right.", f3_a5, False),
        ],
        "B": [
            (["S2 / G4"], "Ms. Chen's note says “no numbness; worsening weakness in her foot.”", f3_b1, False),
            (["S5 / G10"], "The system wrongly lets the “no” cover both findings, but its two ways of reading the chart disagree.", f3_b2, False),
            (["S2 / G3"], "So instead of deciding, it sends the case to Rosa as unsure.", f3_b3, False),
            (["S5 / G11"], "The screen shows Rosa the sentence and flags that the system's two readings disagree.", f3_b4, True),
            (["S4 / G9", "S7 / G15"], "Rosa sees the worsening weakness is real, approves the urgent MRI, and writes down why.", f3_b5, False),
        ],
        "stages": "B, Stage 4: G9, Rosa approves the urgent MRI and writes why (B5).   Stage 5: G10, the readings disagree, so it does not decide (B2); G11, it flags the disagreement (B4).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.3, collection): negation is planted as one short clause, such as "
            "“denies radiculopathy,” so a “no” followed by a separate finding in the same sentence never appears."
        ),
    },
]

BRIDGES = [
    {
        "file": "bridge-1-to-2",
        "title": "Between storyboards 1 and 2 · Stages 6 and 7",
        "tags": ["S6 / G14", "S7 / G18"],
        "tagline": "Two weeks later, PolicyLens tells Rosa what changed, which corrections it learned from, and that it was tested before release.",
        "draw": bridge_1,
    },
    {
        "file": "bridge-2-to-3",
        "title": "Between storyboards 2 and 3 · Stages 6 and 7",
        "tags": ["S6 / G13", "S7 / G17"],
        "tagline": "Rosa's notes shape the next release, and a new setting lets her always see the support score beside each sentence.",
        "draw": bridge_2,
    },
]


# ---- Assembly ---------------------------------------------------------------
def svg_doc(w, h, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="{FONT}">\n<rect width="{w}" height="{h}" fill="{PAPER}"/>\n{body}\n</svg>\n'
    )


def panel(x, y, w, h, index, tag_list, tagline, draw, calib=False):
    o = [rect(x, y, w, h, PAPER, INK, 2, 6)]
    o.append(f'<g transform="translate({x},{y})">{"".join(draw())}</g>')
    o.append(t(x + 9, y + 20, index, 10, weight=800, fill=MUTED))
    if calib:
        o.append(t(x + w - 9, y + 20, "calibration panel", 9, "end", 600, MUTED, italic=True))
    widths = [len(tag) * 10 * 0.58 + 14 for tag in tag_list]
    cx = x + w / 2 - (sum(widths) + 8 * (len(tag_list) - 1)) / 2
    for tag, tw in zip(tag_list, widths):
        o.append(pill(cx + tw / 2, y, tag, TAG_BG, TAG_LINE, INK, 10))
        cx += tw + 8
    o.append(tp(x + w / 2, y + h + 20, tagline, w - 6, 13, "middle", 500, INK, 1.27))
    return "".join(o)


def storyboard(sb):
    o = [
        t(MX, 42, sb["title"], 24, weight=800),
        tp(MX, 68, sb["subtitle"], W - 2 * MX, 13, fill=MUTED, lh=1.35),
    ]
    rows = (("A", "A · PolicyLens is right", GREEN, GREEN_BG, ROW_A), ("B", "B · PolicyLens is wrong", RED, RED_BG, ROW_B))
    for row, label, color, bg, y in rows:
        o.append(pill(MX + 92, y - 22, label, bg, color, color, 12))
        for i, (tags, tagline, draw, calib) in enumerate(sb[row]):
            x = MX + i * (PW + GAP)
            o.append(panel(x, y, PW, PH, f"{row}{i + 1}", tags, tagline, draw, calib))
    o.append(t(MX, H - 54, sb["stages"], 12.5, weight=700))
    o.append(tp(MX, H - 32, sb["datasheet"], W - 2 * MX, 12.5, fill=MUTED, lh=1.3))
    return svg_doc(W, H, "\n".join(o))


def bridge(br):
    h, pw = 360, 640
    x, y = (W - pw) / 2, 100
    o = [
        t(MX, 42, br["title"], 22, weight=800),
        tp(MX, 66, "The same person carries the thread: a correction Rosa made in the last B becomes a change she can see and control before the next A.", W - 2 * MX, 13, fill=MUTED),
        panel(x, y, pw, PH, "", br["tags"], br["tagline"], br["draw"]),
    ]
    return svg_doc(W, h, "\n".join(o))


def main():
    for sb in STORYBOARDS:
        for row in ("A", "B"):
            assert len(sb[row]) == 5, f"{sb['file']} row {row} must have exactly five panels"
        (OUT / f"{sb['file']}.svg").write_text(storyboard(sb), encoding="utf-8", newline="\n")
    for br in BRIDGES:
        (OUT / f"{br['file']}.svg").write_text(bridge(br), encoding="utf-8", newline="\n")
    print(f"wrote {len(STORYBOARDS)} storyboards and {len(BRIDGES)} bridges to {OUT}")


if __name__ == "__main__":
    main()
