"""Build the PolicyLens Interaction Walkthrough storyboards (Week 6) as SVG.

Run from the repository root:
    uv run --no-project --python 3.12 docs/storyboards/make_storyboards.py --png

The three storyboards follow the AI features in the Development Contract's
specification (Appendix A, Section 2): F1 criteria-tree drafting, F2 evidence
citation with two-stage verification, and F3 case decision and documentation
request. Each storyboard is one SVG: a header, row A (PolicyLens is right) and
row B (PolicyLens is wrong). Every row has five panels, each with a stage and
Amershi et al. (2019) guideline tag on top and a one-sentence tagline below.
Two bridge SVGs show Stages 6 and 7 between storyboards.

The script also writes every row and bridge panel without taglines to rows/,
for the slide deck (make_deck.py), which sets the taglines as editable text.
With --png it renders each SVG to png/ at 2x with headless Chrome or Edge; set
CHROME to the browser's path if it is not found. Standard library only.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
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


def quote_mark(x, y, size=14):
    """A pair of blue quotation marks: this rule carries its policy text."""
    return t(x, y, "“”", size, "middle", 800, BLUE)


# ---- Storyboard 1: criteria-tree drafting (F1) -------------------------------
def s1_a1():
    o = [
        doc(12, 40, 76, 102, "LCD L34220", [None, None, None, None, None], size=9.5),
        t(50, 160, "Medicare policy", 10, "middle", 600, MUTED),
        t(102, 82, "AI", 11, "middle", 800, BLUE),
        arrow(92, 94, 112, 94, BLUE, 2.2),
        rect(116, 30, 164, 160, PAPER, INK, 1.6, 5),
        rect(117, 31, 162, 20, BLUE_BG, BLUE_BG, 0, 4),
        ln(117, 51, 279, 51, INK, 1),
        t(124, 45, "Drafted checklist", 10.5, weight=700, fill=BLUE),
    ]
    for i, label in enumerate(["Red flag documented", "Signed, dated order", "4+ weeks of care", "Changes treatment?"]):
        y = 74 + i * 30
        o += [rect(124, y - 14, 148, 22, GREY_BG, FAINT, 1, 4), t(132, y + 1, label, 10.5, weight=600), quote_mark(262, y + 4)]
    return o


def s1_a2():
    return [
        rect(10, 30, 268, 60, BLUE_BG, BLUE, 1.6, 6),
        t(20, 47, "Policy says", 10, weight=700, fill=BLUE),
        tp(20, 64, "“a reasonable trial of conservative management lasting at least four weeks”", 250, 11, italic=True),
        arrow(80, 94, 74, 112, INK, 1.8),
        arrow(208, 94, 214, 112, INK, 1.8),
        rect(10, 116, 128, 72, PAPER, BLUE, 1.6, 6),
        t(20, 134, "Time check", 10, weight=700, fill=BLUE),
        t(20, 154, "4+ weeks of", 11.5, weight=600),
        t(20, 170, "conservative care", 11.5, weight=600),
        rect(150, 116, 128, 72, AMBER_BG, AMBER, 1.6, 6),
        qmark(166, 134, 8),
        t(180, 138, "Nurse decides", 10.5, weight=800, fill=AMBER),
        t(160, 158, "“reasonable” is", 10.5, fill=AMBER),
        t(160, 173, "never defined", 10.5, fill=AMBER),
    ]


def signoff(rule_label, rule_lines, fill, stroke, action, mood="neutral"):
    """The analyst's sign-off screen: the policy clause beside a drafted rule. A3, B3 and B4 share it."""
    o = [
        person(40, 100, mood, "policy analyst", reach="right"),
        monitor(76, 26, 204, 152, "PolicyLens · sign-off"),
        t(86, 56, "Policy text", 9.5, weight=700, fill=MUTED),
        ln(88, 68, 166, 68, FAINT, 3),
        rect(84, 76, 88, 30, HILITE, "none", 0, 3),
        t(90, 88, "“…conservative", 9.5, italic=True),
        t(90, 101, "management…”", 9.5, italic=True),
        ln(88, 116, 160, 116, FAINT, 3),
        ln(88, 128, 166, 128, FAINT, 3),
        arrow(174, 92, 186, 92, INK, 1.6),
        t(190, 56, rule_label, 9.5, weight=700, fill=MUTED),
        rect(188, 64, 84, 62, fill, stroke, 1.2, 4),
    ]
    o += [t(195, 82 + i * 14, line, 10, weight=600) for i, line in enumerate(rule_lines)]
    return o + action


def s1_a3():
    return signoff("Drafted rule", ["4+ weeks of", "conservative", "care"], BLUE_BG, BLUE,
                   [button(108, 140, 140, 28, "Sign off", "selected", GREEN, 11, tick=True), cursor(222, 156)])


def s1_a4():
    o = [rosa(), monitor(68, 26, 210, 152, "PolicyLens 1.0 · new case")]
    for i, label in enumerate(["Signed, dated order", "Findings documented"]):
        y = 60 + i * 24
        o += [check(80, y - 4, 10), t(96, y, label, 10.5, weight=600), quote_mark(262, y + 3)]
    o += [
        check(80, 104, 10),
        t(96, 108, "4+ weeks of conservative care", 10.5, weight=600),
        rect(78, 116, 190, 52, BLUE_BG, BLUE, 1.2, 4),
        t(86, 131, "“…a reasonable trial of conservative", 9.5, italic=True),
        t(86, 145, "management lasting at least four", 9.5, italic=True),
        t(86, 159, "weeks…”", 9.5, italic=True),
        t(262, 159, "policy text", 9, "end", 700, BLUE),
    ]
    return o


def s1_a5():
    return [
        rosa(reach="right"),
        monitor(70, 26, 208, 152, "PolicyLens 1.0 · new case"),
        qmark(88, 58, 8),
        t(102, 62, "Will the MRI change", 10.5, weight=700, fill=AMBER),
        t(102, 76, "treatment? Your call.", 10.5, weight=700, fill=AMBER),
        button(84, 88, 86, 26, "Yes", "selected", GREEN, tick=True),
        button(178, 88, 88, 26, "No"),
        cursor(150, 106),
        rect(84, 126, 182, 40, GREY_BG, MUTED, 1.2, 4),
        t(92, 141, "Record", 9.5, weight=700, fill=MUTED),
        t(92, 156, "decided by Rosa, with her note", 9.5),
    ]


def s1_b1():
    """The same drafting step as A1: B fails at drafting, not at review."""
    return s1_a1()


def s1_b2():
    o = [
        monitor(10, 26, 268, 154, "PolicyLens · drafted rule 4"),
        rect(20, 52, 122, 116, BLUE_BG, BLUE, 1.4, 5),
        t(28, 68, "Policy says", 9.5, weight=700, fill=BLUE),
        rect(24, 90, 114, 28, HILITE, "none", 0, 2),
    ]
    for i, line in enumerate(["“…a reasonable trial", "of conservative", "management lasting at", "least four weeks”"]):
        o.append(t(28, 86 + i * 14, line, 10, italic=True))
    o += [
        rect(150, 52, 118, 116, AMBER_BG, AMBER, 1.4, 5),
        t(158, 68, "AI's draft", 9.5, weight=700, fill=AMBER),
        t(158, 92, "4+ weeks of", 11.5, weight=700),
        t(158, 108, "physical", 11.5, weight=700),
        t(158, 124, "therapy", 11.5, weight=700),
    ]
    return o


def s1_b3():
    """A3's screen, opposite outcome: the analyst rejects the narrow rule, with a reason."""
    return signoff("Drafted rule", ["4+ weeks of", "physical", "therapy"], AMBER_BG, AMBER,
                   [button(100, 140, 156, 28, "Reject: too narrow", "selected", RED, 10.5), cursor(232, 156)])


def s1_b4():
    return signoff("Redrafted rule", ["4+ weeks of", "conservative", "care"], BLUE_BG, BLUE,
                   [button(108, 140, 140, 28, "Sign off", "selected", GREEN, 11, tick=True), cursor(222, 156)], mood="smile")


def s1_b5():
    o = [
        rect(14, 30, 170, 150, PAPER, INK, 2, 6),
        rect(15, 31, 168, 20, GREEN_BG, GREEN_BG, 0, 5),
        ln(15, 51, 183, 51, INK, 1),
        t(24, 45, "Checklist v1 · signed off", 10, weight=700, fill=GREEN),
    ]
    for i in range(4):
        y = 74 + i * 27
        o += [check(26, y - 3, 10), ln(44, y - 4, 146, y - 4, FAINT, 4), quote_mark(166, y + 2, 13)]
    o += [
        arrow(188, 104, 200, 104, GREEN, 2),
        rect(204, 60, 76, 88, GREEN_BG, GREEN, 1.6, 8),
        t(242, 92, "Live", 15, "middle", 800, GREEN),
        t(242, 114, "0 cases", 10.5, "middle", 700, GREEN),
        t(242, 128, "affected", 10.5, "middle", 700, GREEN),
    ]
    return o


# ---- Storyboard 2: evidence citation with two-stage verification (F2) --------
def s2_a1():
    rows = [(True, "Signed, dated order"), (True, "Findings documented"), (True, "4+ weeks of care"), (False, "Changes treatment?")]
    o = [rosa(), monitor(68, 26, 210, 152, "PolicyLens 1.1 · Mr. Lee")]
    for i, (ok, label) in enumerate(rows):
        y = 60 + i * 26
        if ok:
            o += [check(80, y - 4, 10), t(96, y, label, 10.5, weight=600), quote_mark(262, y + 3)]
        else:
            o += [qmark(85, y - 4, 7), t(96, y, label, 10.5, weight=700, fill=AMBER)]
    o.append(t(96, y + 15, "needs your judgment", 9.5, fill=AMBER, italic=True))
    return o


def s2_a2():
    return [
        rect(10, 50, 118, 96, BLUE_BG, BLUE, 1.6, 6),
        t(20, 68, "Rule", 10, weight=700, fill=BLUE),
        tp(20, 88, "“4+ weeks of conservative care”", 100, 11, italic=True),
        arrow(130, 98, 158, 98, AMBER, 2.2),
        doc(162, 30, 116, 158, "PT note", [None, "“Completed six", "weeks of physical", "therapy.”", None, None], hi=(1, 2, 3), size=10.5),
    ]


def s2_a3():
    return [
        rect(14, 30, 262, 46, GREEN_BG, GREEN, 1.6, 6),
        check(26, 54, 14),
        t(50, 50, "Check 1: found", 11.5, weight=700, fill=GREEN),
        t(50, 66, "word for word in Mr. Lee's chart", 10),
        rect(14, 84, 262, 62, GREEN_BG, GREEN, 1.6, 6),
        check(26, 112, 14),
        t(50, 104, "Check 2: proves the rule", 11.5, weight=700, fill=GREEN),
        t(50, 120, "a separate model reads it", 10),
        meter(50, 130, 170, 0.94, GREEN),
        t(228, 138, "0.94", 10, weight=800, fill=GREEN),
        rect(14, 154, 262, 30, GREY_BG, MUTED, 1.2, 5, dash="4 3"),
        cross(24, 164, 9, MUTED, 2),
        t(42, 173, "1 quote from another chart: dropped", 10, weight=600, fill=MUTED),
    ]


def s2_a4():
    return [
        rosa(reach="right"),
        doc(84, 26, 184, 162, "Mr. Lee · PT note", [None, None, "“Completed six weeks of", "physical therapy.”", None, None, None, None], hi=(2, 3), size=10),
        cursor(226, 96),
    ]


def s2_a5():
    return [
        rosa(mood="smile", reach="right"),
        monitor(70, 26, 208, 152, "PolicyLens 1.1 · Mr. Lee"),
        check(84, 58, 11),
        t(102, 62, "Changes treatment? Yes", 10.5, weight=700, fill=GREEN),
        t(102, 76, "decided by Rosa", 9.5, fill=MUTED),
        button(84, 90, 180, 32, "Approve MRI", "selected", GREEN, 11.5, tick=True),
        cursor(236, 110),
        t(84, 146, "sent with every sentence", 9.5, fill=MUTED),
        t(84, 159, "it relied on", 9.5, fill=MUTED),
    ]


def s2_b1():
    return [
        doc(12, 30, 176, 152, "Mr. Park · PT note", [None, "“Started physical therapy", "last week.”", None, None, None], hi=(1, 2), size=10.5),
        calendar(206, 56, 66, 66, "OCT", "16"),
        t(239, 140, "request sent", 10, "middle", 700, MUTED),
    ]


def s2_b2():
    return [
        verifier_box(14, 32),
        arrow(62, 64, 62, 80, INK, 1.8),
        rect(14, 84, 168, 96, AMBER_BG, AMBER, 1.6, 6),
        t(24, 103, "Leans: proves the rule", 10.5, weight=700, fill=AMBER),
        meter(24, 116, 116, 0.41, AMBER),
        t(146, 124, "0.41", 10.5, weight=800, fill=AMBER),
        t(24, 146, "support score: low", 10, weight=600, fill=AMBER),
        t(24, 164, "so it can't approve", 10, fill=AMBER, italic=True),
        arrow(186, 132, 208, 132, AMBER, 2.2),
        t(244, 76, "to Rosa", 10, "middle", 700, MUTED),
        rect(210, 84, 70, 92, PAPER, INK, 1.4, 5),
        rect(216, 92, 58, 34, AMBER_BG, AMBER, 1.4, 4),
        t(245, 106, "low", 10, "middle", 800, AMBER),
        t(245, 119, "score", 10, "middle", 800, AMBER),
        ln(220, 142, 270, 142, FAINT, 4),
        ln(220, 158, 260, 158, FAINT, 4),
    ]


def s2_b3():
    return [
        monitor(10, 26, 268, 154, "PolicyLens 1.1 · Mr. Park"),
        rect(20, 52, 118, 60, BLUE_BG, BLUE, 1.4, 5),
        t(28, 68, "Rule", 9.5, weight=700, fill=BLUE),
        tp(28, 86, "“4+ weeks of conservative care”", 104, 10, italic=True),
        rect(150, 52, 118, 60, PAPER, INK, 1.2, 5),
        t(158, 68, "Sentence", 9.5, weight=700, fill=MUTED),
        tp(158, 86, "“started physical therapy last week”", 104, 10, italic=True),
        rect(20, 118, 248, 24, GREEN_BG, GREEN, 1.2, 4),
        check(28, 131, 10),
        t(46, 134, "Check 1: found in Mr. Park's chart", 10, weight=600, fill=GREEN),
        rect(20, 148, 248, 26, AMBER_BG, AMBER, 1.2, 4),
        qmark(32, 161, 7),
        t(46, 165, "Check 2: proves it? score 0.41, low", 10, weight=700, fill=AMBER),
    ]


def s2_b4():
    return [
        rosa(reach="right"),
        monitor(70, 26, 208, 152, "PolicyLens 1.1 · Mr. Park"),
        t(82, 56, "4+ weeks of conservative care", 10.5, weight=700),
        button(82, 66, 82, 26, "Met"),
        button(172, 66, 92, 26, "Not met", "selected", RED),
        cursor(250, 84),
        why_box(82, 102, 182, 56, "One week of therapy, not four."),
    ]


def s2_b5():
    return [
        t(144, 42, "PolicyLens never denies; the physician decides.", 9.5, "middle", 600, MUTED, italic=True),
        rosa(38, 98),
        arrow(64, 124, 188, 124, INK, 2),
        rect(72, 62, 110, 48, PAPER, INK, 1.4, 4),
        t(80, 80, "Mr. Park · not met", 9.5, weight=700, fill=RED),
        t(80, 96, "1 week of PT, not 4", 9.5),
        person(226, 98, "neutral", "physician reviewer"),
    ]


# ---- Storyboard 3: case decision and documentation request (F3) --------------
def s3_a1():
    return [
        rosa(),
        monitor(68, 26, 210, 152, "PolicyLens 1.2 · this morning"),
        tray(78, 52, 190, 34, "Approved", "21", GREEN, GREEN_BG),
        tray(78, 92, 190, 34, "Records requested", "6", BLUE, BLUE_BG),
        tray(78, 132, 190, 34, "For you", "5", AMBER, AMBER_BG),
    ]


def s3_a2():
    return [
        rect(10, 32, 186, 120, GREEN_BG, GREEN, 1.8, 6),
        check(22, 56, 16),
        t(46, 60, "Approved", 13.5, weight=800, fill=GREEN),
        t(22, 82, "urgent MRI · Ms. Chen", 10.5, weight=700),
        tp(22, 100, "“worsening weakness in her left foot”", 164, 10.5, italic=True),
        t(22, 140, "red flag: no four-week wait", 10, weight=600, fill=GREEN),
        clock(242, 62, 22, 10, 2),
        t(242, 102, "within minutes", 10, "middle", 600, MUTED),
        scanner(240, 150, 18),
    ]


def s3_a3():
    return [
        rect(10, 30, 178, 128, PAPER, INK, 1.6, 5),
        rect(11, 31, 176, 20, BLUE_BG, BLUE_BG, 0, 4),
        ln(11, 51, 187, 51, INK, 1),
        t(18, 45, "Records request · Mr. Ruiz", 10, weight=700, fill=BLUE),
        t(18, 70, "Rule 4: 4+ weeks of", 11, weight=700),
        t(18, 85, "conservative care", 11, weight=700),
        t(18, 106, "Please send the record", 10),
        t(18, 120, "of his therapy.", 10),
        t(18, 144, "Nothing is denied.", 10, weight=700, fill=GREEN),
        envelope(190, 60, 24, 16),
        arrow(192, 104, 212, 104, INK, 2),
        office(218, 92, 58, 46),
    ]


def s3_a4():
    o = [rosa(), monitor(68, 26, 210, 152, "PolicyLens 1.2 · for you (5)")]
    for i, (case, why) in enumerate([("Case 1042", "rule 5 needs your judgment"), ("Case 1047", "two sentences disagree"), ("Case 1051", "low support score")]):
        y = 50 + i * 38
        o += [rect(78, y, 190, 32, AMBER_BG, AMBER, 1.4, 4), t(86, y + 13, case, 10, weight=700), t(86, y + 26, why, 9.5, fill=AMBER)]
    o += [t(86, 172, "+ 2 more", 9, fill=MUTED), cursor(252, 62)]
    return o


def s3_a5():
    return [
        person(40, 98, "smile", "PA coordinator", reach="right"),
        doc(70, 44, 52, 66, None, [None, None, None, None], size=8),
        t(96, 124, "therapy record", 9, "middle", 600, MUTED),
        arrow(126, 78, 148, 78, INK, 2),
        policylens(150, 64, 92, 28),
        arrow(196, 96, 196, 112, GREEN, 2),
        rect(140, 116, 140, 56, GREEN_BG, GREEN, 1.6, 6),
        check(152, 140, 14),
        t(176, 140, "Approved", 13, weight=800, fill=GREEN),
        t(176, 158, "Mr. Ruiz · re-run", 10, fill=GREEN),
    ]


def s3_b1():
    return [
        person(38, 104, "worried", "Ms. Chen"),
        doc(76, 36, 202, 128, "Ms. Chen · doctor's note", [None, "“No numbness; worsening", "weakness in her foot.”", None, None], size=11),
    ]


def s3_b2():
    o = []
    readings = [("Reading 1", "both", "no red flag", True), ("Reading 2", "both", "no red flag", True), ("Reading 3", "numbness only", "red flag", False)]
    for i, (label, scope, verdict, wrong) in enumerate(readings):
        x = 10 + i * 92
        color = RED if wrong else INK
        o += [
            rect(x, 34, 84, 96, RED_BG if wrong else PAPER, color, 1.6, 6),
            t(x + 8, 52, label, 10, weight=800, fill=color),
            t(x + 8, 72, "“no” covers", 9.5),
            t(x + 8, 86, scope, 9.5),
            t(x + 8, 114, verdict, 10.5, weight=800, fill=color),
        ]
    o += [qmark(30, 160, 10), t(48, 164, "The three readings disagree", 11.5, weight=800, fill=AMBER)]
    return o


def s3_b3():
    return [
        policylens(10, 94, 92, 28),
        qmark(108, 92, 10),
        tray(190, 26, 90, 40, "Records", "", MUTED, GREY_BG, sub="request"),
        arrow(104, 102, 186, 52, MUTED, 1.8, "5 4"),
        cross(138, 70, 12, RED, 2.8),
        arrow(104, 118, 150, 128, AMBER, 2.2),
        rect(154, 84, 126, 102, PAPER, INK, 1.6, 5),
        t(162, 100, "Rosa's queue", 10, weight=700, fill=MUTED),
        rect(160, 108, 114, 36, AMBER_BG, AMBER, 1.6, 4),
        t(166, 123, "Ms. Chen", 10, weight=700, fill=AMBER),
        t(166, 137, "possible red flag", 9.5, fill=AMBER),
        ln(166, 158, 266, 158, FAINT, 4),
        ln(166, 172, 250, 172, FAINT, 4),
    ]


def s3_b4():
    return [
        rosa(mood="worried"),
        monitor(68, 26, 210, 152, "PolicyLens 1.2 · Ms. Chen"),
        qmark(86, 56, 8),
        t(100, 60, "Our readings disagree", 10.5, weight=800, fill=AMBER),
        rect(78, 72, 190, 58, PAPER, FAINT, 1.2, 4),
        t(86, 92, "“No numbness;", 11, italic=True),
        ln(86, 97, 168, 97, AMBER, 2.4),
        t(86, 115, "worsening weakness in her foot.”", 10.5, italic=True),
        ln(86, 120, 240, 120, RED, 2.4),
        t(78, 148, "2 readings: no red flag", 10, fill=MUTED),
        t(78, 164, "1 reading: red flag", 10, weight=700, fill=RED),
    ]


def s3_b5():
    return [
        rosa(reach="right"),
        monitor(70, 26, 208, 152, "PolicyLens 1.2 · Ms. Chen"),
        button(82, 48, 182, 32, "Approve urgent MRI", "selected", GREEN, 11, tick=True),
        cursor(246, 68),
        why_box(82, 92, 182, 70, "“No” covers numbness only; the weakness is worsening, a red flag.", 9.5),
    ]


# ---- Bridges: Stages 6 and 7 between storyboards ----------------------------
def bridge_1():
    """If a narrow rule ever slips past sign-off: Mr. Diaz's case reaches Rosa, and her note becomes version 2."""
    o = [person(40, 100, "neutral", "Mr. Diaz")]
    for i, (label, ok) in enumerate([("Medication", True), ("Home exercise", True), ("No PT", False)]):
        y = 40 + i * 38
        o += [rect(70, y, 120, 28, GREEN_BG if ok else RED_BG, GREEN if ok else RED, 1.4, 6),
              check(80, y + 14, 11) if ok else cross(78, y + 8, 11),
              t(100, y + 19, label, 10.5, weight=700, fill=GREEN if ok else RED)]
    o += [
        arrow(196, 100, 220, 100, INK, 2.2),
        person(250, 100, "neutral", "Rosa", nurse=True, reach="right"),
        monitor(276, 30, 150, 140, "Rule 4 · Mr. Diaz"),
        t(286, 62, "Rule says: not met", 10, weight=700, fill=RED),
        button(286, 72, 62, 24, "Met", "selected", GREEN, 10, tick=True),
        button(354, 72, 64, 24, "Not met", size=10),
        rect(286, 106, 132, 52, PAPER, INK, 1.2, 4),
        t(292, 121, "Why:", 9.5, weight=700, fill=MUTED),
        tp(292, 136, "medication and exercise count", 120, 9.5),
        arrow(432, 100, 456, 100, INK, 2.2),
        monitor(460, 30, 170, 140, "Checklist version 2"),
        t(470, 64, "Rule 4 fixed", 12, weight=800, fill=GREEN),
        t(470, 92, "•  every case re-run", 10.5),
        t(470, 114, "•  Rosa told what changed", 10.5),
        t(470, 136, "•  decision record ›", 10.5, fill=BLUE, weight=600),
    ]
    return o


def bridge_2():
    return [
        person(70, 102, "smile", "Rosa", nurse=True),
        monitor(130, 26, 486, 152, "PolicyLens 1.2 · what changed, and your settings"),
        t(146, 62, "Now the verifier checks durations: one week is not four.", 12, weight=700),
        t(146, 86, "•  Your correction on Mr. Park's case is now a test it had to pass.", 11.5),
        rect(146, 106, 456, 52, BLUE_BG, BLUE, 1.2, 5),
        toggle(160, 124),
        t(202, 137, "Always show me the support score beside each sentence", 12, weight=700, fill=BLUE),
    ]


# ---- Content ----------------------------------------------------------------
# Each panel is (tags, story sentence, tagline, drawing, calibration panel?). A row's five story
# sentences are its written story, one per panel; the tagline is the short caption under the panel.
READER = "Rosa, a utilization management (UM) nurse at a Medicare Advantage plan"

PATH = "Path 1: three AI features, each storyboarded as an A and B pair, six storyboards in all."
STAKEHOLDERS = (
    "Rosa, the UM nurse from our stakeholder map, is the reader of every storyboard. Also appearing: the policy analyst (F1), "
    "the physician reviewer (F2), the PA coordinator at the doctor's office (F3), and the patients. All are fictional."
)
YANG_NOTE = (
    "No feature keeps learning after deployment: capability changes only when a tested release ships, "
    "which the bridges between storyboards show."
)

STRANGER_TEST = {
    "feedback": "Label the diagrams properly.",
    "changes": [
        "Every panel now has a short tagline and its guideline tag, and each storyboard opens with its reader and its written story.",
        "Every person is named under their figure, and every screen, note and request carries a title.",
        "Each row is marked A (right) or B (wrong), and the calibration panel says so.",
        "Our Week 5 pair, a PA coordinator facing a missed outside-clinic record, became Storyboard 3: "
        "the records request now names the exact rule, and Rosa carries the thread through all three features.",
    ],
}

TRADEOFFS = [
    ("G3 vs. G10", "Act fast, or hold back when unsure?",
     "A clear red flag is approved at once (G3); a doubtful one goes to Rosa instead (G10). Speed where it is safe, a person where it is not."),
    ("G2 vs. G11", "Show a score, or show the evidence?",
     "A support score says how sure the verifier is (G2), but a bare number invites overtrust. It never appears without the sentence and the rule (G11)."),
    ("G10 vs. G1", "Escalate more, or keep Rosa's queue short?",
     "Every escalation costs Rosa time. Her queue says why each case is there, so she works the open rule, not the whole chart."),
    ("G13 vs. G14", "Learn from Rosa, or change cautiously?",
     "Her corrections become test cases (G13), and a new version ships only after passing them, with a notice of what changed (G14, G18)."),
]

STORYBOARDS = [
    {
        "file": "storyboard-1-criteria-drafting",
        "feature": "F1",
        "name": "Criteria-tree drafting",
        "title": "Storyboard 1 of 3 · Criteria-tree drafting",
        "what": "A language model drafts the policy into a checklist of rules, each quoting the policy; the policy analyst signs every rule off.",
        "yang": "Level 2: a fixed, pinned language model whose output, a drafted checklist, is open-ended.",
        "subtitle": (
            "AI feature (F1): a language model drafts Medicare's lumbar MRI policy (LCD L34220) into a checklist of rules, the criteria tree, "
            f"each quoting the policy word for word. The plan's policy analyst checks and signs off every rule before it is used.   Reader: {READER}."
        ),
        "acts_A": "A3 (the policy analyst signs off) and A5 (Rosa decides the judgment rule)",
        "acts_B": "B3 (the analyst rejects the rule) and B4 (the analyst approves the fix)",
        "A": [
            (["S1 / G1"], "Before launch, the AI drafts Medicare's MRI policy into a checklist of rules, each quoting the policy word for word.",
             "The AI drafts the policy into quoted rules.", s1_a1, False),
            (["S1 / G2"], "Where the policy is vague, like “a reasonable trial,” it marks the rule for a nurse's judgment.",
             "A vague rule is marked for a nurse to judge.", s1_a2, False),
            (["S5 / G11"], "The policy analyst checks every rule against its highlighted policy text and signs it off.",
             "The analyst checks every rule and signs off.", s1_a3, True),
            (["S2 / G4"], "When Rosa opens a case, each rule shows the policy's own words beside it.",
             "Rosa sees the policy's words beside each rule.", s1_a4, False),
            (["S7 / G16"], "The judgment rule comes to Rosa, and the record shows she decided it.",
             "Rosa decides the judgment rule, on record.", s1_a5, False),
        ],
        "B": [
            (["S1 / G1"], "The AI drafts the rules from the policy, just as in A.",
             "The AI drafts the rules from the policy.", s1_b1, False),
            (["S5 / G11"], "One rule says “physical therapy,” but the policy beside it says “conservative management.”",
             "One rule says “physical therapy”; the policy says “conservative management.”", s1_b2, False),
            (["S4 / G9"], "The analyst reads the rule against the policy and rejects it, with a reason.",
             "The analyst reads it against the policy and rejects it.", s1_b3, True),
            (["S5 / G10"], "The AI redrafts the rule, and nothing ships until the analyst approves the correction.",
             "The AI redrafts; the analyst approves the corrected rule.", s1_b4, False),
            (["S7 / G16"], "The checklist ships right, and no patient ever saw the bad rule.",
             "The checklist ships right. No patient saw the bad rule.", s1_b5, False),
        ],
        "stages": "Stage 4: G9, the analyst rejects the rule in one click, with a reason (B3).   Stage 5: G11, the policy's words beside the rule make the gap visible (B2); G10, nothing ships until a person approves it (B4).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.3, collection): our custom Synthea module records conservative care mostly as "
            "physical-therapy referrals, so “physical therapy” is exactly the narrowing the AI would make, and a therapy-only rule would "
            "have passed every development case."
        ),
    },
    {
        "file": "storyboard-2-evidence-citation",
        "feature": "F2",
        "name": "Evidence citation with two-stage verification",
        "title": "Storyboard 2 of 3 · Evidence citation with two-stage verification",
        "what": "For each rule, the system quotes the chart sentence that decides it and checks the quote twice.",
        "yang": "Level 2: open-ended quotes from a fixed model; the separate verifier on top returns one of three verdicts.",
        "subtitle": (
            "AI feature (F2): for each rule, the system quotes the chart sentence that decides it and checks the quote twice: it must appear word for word "
            f"in this patient's chart, and a separate verifier must agree that it supports the rule.   Reader: {READER}."
        ),
        "acts_A": "A4 (Rosa reads the quote in its note) and A5 (she decides and approves)",
        "acts_B": "B4 (Rosa marks the rule not met) and B5 (she passes the case on)",
        "A": [
            (["S1 / G1"], "Mr. Lee's case comes to Rosa because one rule needs her judgment; the others arrive with evidence.",
             "Mr. Lee's case needs one judgment call.", s2_a1, False),
            (["S2 / G4"], "Under the four-week rule, the system highlights the sentence it found: “completed six weeks of physical therapy.”",
             "The four-week rule's sentence, highlighted.", s2_a2, False),
            (["S5 / G11"], "Two separate checks: the quote is word for word in Mr. Lee's chart, and a second model agrees it proves the rule.",
             "Two checks: in his chart, and proves the rule.", s2_a3, False),
            (["S1 / G2"], "Rosa clicks the sentence and reads it in the full note before relying on it.",
             "Rosa reads the sentence in the full note.", s2_a4, True),
            (["S7 / G16"], "She decides the judgment rule and approves; the approval carries every sentence it relied on.",
             "She approves; the cited sentences go along.", s2_a5, False),
        ],
        "B": [
            (["S2 / G4"], "Mr. Park's newest note says “started physical therapy last week.”",
             "Mr. Park: “started PT last week.”", s2_b1, False),
            (["S5 / G10"], "The second check wrongly leans toward “proves the rule,” but its score is low, so the case goes to Rosa.",
             "The verifier leans “proves,” but scores low.", s2_b2, False),
            (["S5 / G11"], "Her screen shows the rule beside the sentence, with “found” and “proves” as separate checks and the low score.",
             "Rule, sentence and both checks, side by side.", s2_b3, True),
            (["S4 / G9", "S7 / G15"], "Rosa sees one week isn't four, marks the rule not met, and writes why.",
             "One week isn't four: Rosa marks it not met.", s2_b4, False),
            (["S7 / G16"], "She passes the case to the physician reviewer, the only one who can deny.",
             "Only a physician can deny; it goes there.", s2_b5, False),
        ],
        "stages": "Stage 4: G9, Rosa marks the rule not met and writes why (B4).   Stage 5: G10, the low score keeps the case from being approved automatically (B2); G11, the rule, the sentence and both checks side by side (B3).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.2, errors and noise): silver labels record what the generator meant, not "
            "what it wrote; where a planted near-miss was labeled as support, the verifier learned to lean toward “proves.”"
        ),
    },
    {
        "file": "storyboard-3-case-decision",
        "feature": "F3",
        "name": "Case decision and documentation request",
        "title": "Storyboard 3 of 3 · Case decision and documentation request",
        "what": "The system approves a clearly qualifying case, sends it to a nurse, or asks for the missing record. It never denies.",
        "yang": "Level 1: a fixed capability with three possible outcomes.",
        "subtitle": (
            "AI feature (F3): from the checked rules, the system approves a clearly qualifying case, sends it to a nurse, or asks the doctor's office "
            f"for the exact missing record. It never denies; only a physician can.   Reader: {READER}."
        ),
        "acts_A": "A4 (Rosa works her queue) and A5 (the PA coordinator sends the record)",
        "acts_B": "B5 (Rosa approves the urgent MRI)",
        "A": [
            (["S1 / G1"], "Overnight, the system sorts new MRI requests: approved, waiting for records, or waiting for a nurse.",
             "Overnight, new requests are sorted three ways.", s3_a1, False),
            (["S2 / G3"], "Ms. Chen's worsening foot weakness is a clear red flag, so her MRI is approved at once.",
             "Ms. Chen's clear red flag: approved at once.", s3_a2, False),
            (["S5 / G11"], "Mr. Ruiz's chart shows no therapy, so instead of denying, the system asks his doctor's office for that record.",
             "No therapy record: the office is asked for it.", s3_a3, False),
            (["S1 / G2"], "Rosa's queue holds only the cases that need her, each with the open rule and why.",
             "Rosa's queue holds only cases needing her.", s3_a4, True),
            (["S7 / G16"], "When the office sends Mr. Ruiz's therapy record, the case re-runs and is approved.",
             "The record arrives; the re-run approves.", s3_a5, False),
        ],
        "B": [
            (["S2 / G4"], "Ms. Chen's note says “No numbness; worsening weakness in her foot.”",
             "Ms. Chen: “No numbness; worsening weakness.”", s3_b1, False),
            (["S5 / G10"], "The system wrongly lets the “no” cover both findings, but its three readings of the chart disagree.",
             "The “no” is misread; the readings disagree.", s3_b2, False),
            (["S2 / G3"], "A possible red flag never becomes a records request, so the case goes straight to Rosa, marked as one.",
             "Possible red flag: to Rosa, never a request.", s3_b3, False),
            (["S5 / G11"], "Rosa's screen shows the sentence and says the readings disagree.",
             "Rosa sees the sentence and the disagreement.", s3_b4, True),
            (["S4 / G9", "S7 / G15"], "Rosa sees the weakness is real, approves the urgent MRI, and writes why.",
             "Rosa approves the urgent MRI and writes why.", s3_b5, False),
        ],
        "stages": "Stage 4: G9, Rosa approves the urgent MRI and writes why (B5).   Stage 5: G10, the readings disagree, so it does not decide (B2); G11, it shows the sentence and the disagreement (B4).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.3, collection): negation is planted as one short clause, such as "
            "“denies radiculopathy,” so a “no” followed by a separate finding in the same sentence never appears."
        ),
    },
]


def story(sb, row):
    """A row's written story: its five panel sentences, in order."""
    return " ".join(sentence for _, sentence, _, _, _ in sb[row])

BRIDGE_NOTE = "The same person carries the thread: what Rosa logged in the last B becomes a change she can see and control before the next A."

BRIDGES = [
    {
        "file": "bridge-1-to-2",
        "title": "Between storyboards 1 and 2 · Stages 6 and 7",
        "tags": ["S6 / G14", "S7 / G18"],
        "note": "A second catch: a rule that slips past sign-off still meets Rosa, and her note becomes a change she can see and control.",
        "tagline": "If a rule ever slips past sign-off, Rosa catches it, and the fix ships as checklist version 2, with every case re-run and Rosa told what changed.",
        "draw": bridge_1,
    },
    {
        "file": "bridge-2-to-3",
        "title": "Between storyboards 2 and 3 · Stages 6 and 7",
        "tags": ["S6 / G13", "S7 / G17"],
        "tagline": "Rosa's correction becomes a test case the next verifier must pass, and a new setting shows her the support score.",
        "draw": bridge_2,
    },
]


# ---- Assembly ---------------------------------------------------------------
TAG_SIZE, TAG_LH = 14, 1.27
BRIDGE_W = 640
ROW_W, ROW_H = 5 * PW + 4 * GAP + 8, PH + 16  # caption-free rows for the deck: 1528 x 216


def svg_doc(w, h, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="{FONT}">\n<rect width="{w}" height="{h}" fill="{PAPER}"/>\n{body}\n</svg>\n'
    )


def panel(x, y, w, h, index, tag_list, tagline, draw, calib=False):
    """One panel; tagline=None leaves the caption out (the deck sets it as text)."""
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
    if tagline is not None:
        o.append(tp(x + w / 2, y + h + 20, tagline, w - 6, TAG_SIZE, "middle", 500, INK, TAG_LH))
    return "".join(o)


def caption_depth(rows):
    """Height a row's taglines need below the panels, from the longest one."""
    lines = max(len(wrap(tagline, PW - 6, TAG_SIZE)) for _, _, tagline, _, _ in rows)
    return 20 + (lines - 1) * TAG_SIZE * TAG_LH


def footer_lines(sb):
    """The three footer notes: who acts in each row, B's Stage 4 and 5 panels, and B's datasheet entry."""
    return [
        (f"A person acts on the output in A: {sb['acts_A']}; in B: {sb['acts_B']}.", 700, INK),
        (f"B, {sb['stages']}", 700, INK),
        (sb["datasheet"], 400, MUTED),
    ]


def storyboard(sb):
    """The full storyboard and its height: header; per row its label, story, panels and taglines; then the footer."""
    width = W - 2 * MX
    sub_lines = len(wrap(sb["subtitle"], width, 13))
    y = round(68 + (sub_lines - 1) * 13 * 1.35 + 46)  # first row label
    o = [t(MX, 42, sb["title"], 24, weight=800), tp(MX, 68, sb["subtitle"], width, 13, fill=MUTED, lh=1.35)]
    rows = (("A", "A · PolicyLens is right", GREEN, GREEN_BG), ("B", "B · PolicyLens is wrong", RED, RED_BG))
    for row, label, color, bg in rows:
        o.append(pill(MX + 92, y, label, bg, color, color, 12))
        text = f"Story: {story(sb, row)}"
        o.append(tp(MX + 200, y + 4.5, text, width - 200, 13, fill=MUTED, lh=1.35))
        top = round(y + 4.5 + (len(wrap(text, width - 200, 13)) - 1) * 13 * 1.35 + 30)
        for i, (tags, _, tagline, draw, calib) in enumerate(sb[row]):
            o.append(panel(MX + i * (PW + GAP), top, PW, PH, f"{row}{i + 1}", tags, tagline, draw, calib))
        y = round(top + PH + caption_depth(sb[row]) + 42)
    y -= 8
    for line, weight, fill in footer_lines(sb):
        o.append(tp(MX, y, line, width, 12.5, weight=weight, fill=fill, lh=1.3))
        y += len(wrap(line, width, 12.5)) * 16.25 + 4
    return svg_doc(W, round(y + 10), "\n".join(o)), round(y + 10)


def storyboard_row(sb, row):
    """One row's five panels with tags but no taglines, for the deck."""
    body = "".join(
        panel(4 + i * (PW + GAP), 12, PW, PH, f"{row}{i + 1}", tags, None, draw, calib)
        for i, (tags, _, _, draw, calib) in enumerate(sb[row])
    )
    return svg_doc(ROW_W, ROW_H, body)


BRIDGE_H = 360


def bridge(br):
    x, y = (W - BRIDGE_W) / 2, 100
    o = [
        t(MX, 42, br["title"], 22, weight=800),
        tp(MX, 66, br.get("note", BRIDGE_NOTE), W - 2 * MX, 13, fill=MUTED),
        panel(x, y, BRIDGE_W, PH, "", br["tags"], br["tagline"], br["draw"]),
    ]
    return svg_doc(W, BRIDGE_H, "\n".join(o))


def bridge_panel(br):
    return svg_doc(BRIDGE_W + 8, ROW_H, panel(4, 12, BRIDGE_W, PH, "", br["tags"], None, br["draw"]))


# ---- PNG rendering ------------------------------------------------------------
def find_browser():
    candidates = [
        os.environ.get("CHROME"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    sys.exit("No Chrome or Edge found for --png; set CHROME to the browser's path.")


def render(browser, svg, png, w, h, scale=2):
    """Screenshot one SVG at its own size, scale x, with a headless browser."""
    png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            f"--window-size={w},{h}", f"--force-device-scale-factor={scale}",
            f"--screenshot={png}", svg.resolve().as_uri(),
        ],
        check=True, capture_output=True,
    )


def main(argv):
    rows_dir, png_dir = OUT / "rows", OUT / "png"
    rows_dir.mkdir(exist_ok=True)
    jobs = []  # (svg, png, width, height)
    for sb in STORYBOARDS:
        for row in ("A", "B"):
            assert len(sb[row]) == 5, f"{sb['file']} row {row} must have exactly five panels"
            svg = rows_dir / f"{sb['file']}-{row}.svg"
            svg.write_text(storyboard_row(sb, row), encoding="utf-8", newline="\n")
            jobs.append((svg, png_dir / "rows" / f"{svg.stem}.png", ROW_W, ROW_H))
        text, h = storyboard(sb)
        svg = OUT / f"{sb['file']}.svg"
        svg.write_text(text, encoding="utf-8", newline="\n")
        jobs.append((svg, png_dir / f"{svg.stem}.png", W, h))
    for br in BRIDGES:
        svg = OUT / f"{br['file']}.svg"
        svg.write_text(bridge(br), encoding="utf-8", newline="\n")
        jobs.append((svg, png_dir / f"{svg.stem}.png", W, BRIDGE_H))
        svg = rows_dir / f"{br['file']}.svg"
        svg.write_text(bridge_panel(br), encoding="utf-8", newline="\n")
        jobs.append((svg, png_dir / "rows" / f"{svg.stem}.png", BRIDGE_W + 8, ROW_H))
    print(f"wrote {len(STORYBOARDS)} storyboards, {len(BRIDGES)} bridges and their deck rows to {OUT}")
    if "--png" in argv:
        browser = find_browser()
        for svg, png, w, h in jobs:
            render(browser, svg, png, w, h)
        print(f"rendered {len(jobs)} PNGs to {png_dir}")


if __name__ == "__main__":
    main(sys.argv[1:])
