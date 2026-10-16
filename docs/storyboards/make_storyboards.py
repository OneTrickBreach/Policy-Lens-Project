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


def lens(x, y, r=5, color=BLUE):
    return circ(x, y, r, PAPER, color, 1.8) + ln(x + r * 0.7, y + r * 0.7, x + r * 1.6, y + r * 1.6, color, 2.2)


def policylens(x, y, w=88, h=28):
    return (
        rect(x, y, w, h, BLUE_BG, BLUE, 1.6, 6)
        + lens(x + 13, y + h / 2 - 1)
        + t(x + 25, y + h / 2 + 4, "PolicyLens", 11, weight=700, fill=BLUE)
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
    if nurse:  # a small badge with a cross marks Dana, the UM nurse
        bx, by = x + 3.5 * s, neck + 11 * s
        o.append(rect(bx, by, 9 * s, 9 * s, PAPER, RED, 1.2, 1.5))
        o.append(ln(bx + 4.5 * s, by + 2 * s, bx + 4.5 * s, by + 7 * s, RED, 1.6))
        o.append(ln(bx + 2 * s, by + 4.5 * s, bx + 7 * s, by + 4.5 * s, RED, 1.6))
    if label:
        o.append(t(x, hip + 26 * s + 13, label, 10, "middle", 600, MUTED))
    return "".join(o)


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


def stack(x, y, label, w=46, h=34, color=INK, opacity=1.0):
    o = [rect(x + 8, y - 8, w, h, PAPER, color, 1.4, 3), rect(x + 4, y - 4, w, h, PAPER, color, 1.4, 3)]
    o.append(rect(x, y, w, h, PAPER, color, 1.6, 3))
    o.append(t(x + w / 2, y + h / 2 + 5, label, 13, "middle", 700, color))
    body = "".join(o)
    return f'<g opacity="{opacity}">{body}</g>' if opacity < 1 else body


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


# ---- Storyboard 1: escalation triage -----------------------------------------
def sb1_a1():
    return [
        clock(252, 46, 18, 8, 0),
        t(252, 78, "Monday", 9.5, "middle", 600, MUTED),
        person(40, 100, "neutral", "Dana", nurse=True),
        monitor(74, 54, 138, 92, "PolicyLens 1.0"),
        check(83, 88, 9),
        t(97, 91, "Approves clear cases", 9.5),
        t(84, 108, "•  Asks for missing records", 9.5),
        t(84, 124, "•  Sends you the rest", 9.5),
        t(84, 140, "Never denies", 9.5, weight=700, fill=RED),
        stack(224, 126, "40"),
    ]


def sb1_a2():
    return [
        stack(14, 96, "40"),
        arrow(70, 113, 94, 113),
        policylens(97, 99),
        arrow(187, 108, 199, 55, GREEN),
        arrow(187, 113, 199, 113, BLUE),
        arrow(187, 118, 199, 168, AMBER),
        tray(201, 30, 80, 46, "Approved", "26", GREEN, GREEN_BG),
        check(209, 64, 9),
        tray(201, 90, 80, 46, "Records", "5", BLUE, BLUE_BG, "requested"),
        tray(201, 146, 80, 44, "To Dana", "9", AMBER, AMBER_BG),
    ]


def sb1_a3():
    rows = [
        (AMBER, "Judgment call", "Will the MRI change treatment?"),
        (RED, "Conflicting evidence", "Note and therapy record disagree"),
        (BLUE, "Unclear dates", "When did therapy start?"),
    ]
    o = [person(34, 100, "neutral", "Dana", nurse=True), monitor(68, 26, 210, 150, "PolicyLens 1.0 · your queue: 9")]
    for i, (c, head, why) in enumerate(rows):
        y = 52 + i * 40
        o += [rect(78, y, 190, 34, PAPER, FAINT, 1.2, 4), rect(78, y, 5, 34, c, c, 0, 1)]
        o += [t(90, y + 14, head, 10, weight=700, fill=c), t(90, y + 27, why, 9.5)]
    return o


def sb1_a4():
    return [
        person(34, 100, "neutral", "Dana", nurse=True),
        monitor(68, 26, 210, 150, "PolicyLens 1.0 · case 1 of 9"),
        t(78, 58, "Will the MRI change treatment?", 10, weight=700),
        pill(118, 74, "judgment call", AMBER_BG, AMBER, AMBER, 9),
        card(78, 90, 190, 70, AMBER, label="Found in the surgeon's note", label_color=MUTED),
        tp(88, 120, "“Plan: epidural injection if the MRI shows stenosis.”", 172, 10, italic=True),
    ]


def sb1_a5():
    return [
        clock(252, 46, 18, 12, 0),
        t(252, 78, "noon", 9.5, "middle", 600, MUTED),
        person(42, 100, "smile", "Dana", nurse=True),
        monitor(78, 60, 140, 90, "PolicyLens 1.0"),
        check(92, 108, 16),
        t(116, 114, "0 left", 18, weight=800, fill=GREEN),
        t(88, 138, "your queue, in deadline order", 9, fill=MUTED),
    ]


def sb1_b1():
    return [
        bubble(62, 24, 156, 48, "“I'm numb down there when I wipe.”", 60, 84),
        person(48, 104, "worried", "patient"),
        person(178, 104, "neutral", "doctor", reach="right"),
        doc(208, 92, 72, 84, "Note", ["“numb", "down there", "when I", "wipe”"], hi=(0, 1, 2, 3), size=9),
    ]


def sb1_b2():
    return [
        policylens(12, 94),
        qmark(108, 92, 10),
        tray(196, 24, 84, 38, "Approved", "", GREEN, GREEN_BG),
        arrow(102, 100, 192, 48, MUTED, 1.8, "5 4"),
        cross(140, 66, 12, RED, 2.8),
        arrow(102, 116, 150, 128, AMBER, 2.2),
        rect(154, 84, 126, 102, PAPER, INK, 1.6, 5),
        t(162, 99, "Dana's queue", 9.5, weight=700, fill=MUTED),
        rect(160, 106, 114, 34, AMBER_BG, AMBER, 1.6, 4),
        t(166, 120, "1st: possible red flag", 9.5, weight=700, fill=AMBER),
        t(166, 133, "unsure, not approved", 9, fill=AMBER),
        ln(166, 154, 266, 154, FAINT, 4),
        ln(166, 170, 250, 170, FAINT, 4),
    ]


def sb1_b3():
    return [
        person(34, 100, "worried", "Dana", nurse=True),
        monitor(68, 26, 210, 150, "PolicyLens 1.0 · case 1 of 9"),
        qmark(86, 58, 8),
        t(100, 62, "Possible red flag: saddle numbness", 9.5, weight=700, fill=AMBER),
        card(78, 74, 190, 46, AMBER, label="Doctor's note", label_color=MUTED),
        t(88, 109, "“numb down there when I wipe”", 10, italic=True),
        tp(78, 138, "Unsure: these are not the medical words I look for.", 190, 9.5, fill=AMBER, italic=True),
    ]


def sb1_b4():
    return [
        person(34, 100, "neutral", "Dana", nurse=True, reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.0 · case 1 of 9"),
        t(80, 58, "Saddle numbness (red flag)?", 10, weight=700),
        button(84, 72, 180, 30, "Red flag confirmed", "selected", GREEN, tick=True),
        button(84, 112, 180, 26, "Not a red flag"),
        cursor(232, 90),
        t(84, 160, "Approve scan  ✓", 10, weight=700, fill=GREEN),
    ]


def sb1_b5():
    return [
        scanner(72, 96, 38),
        clock(252, 46, 18, 3, 0),
        t(252, 78, "same day", 9.5, "middle", 600, MUTED),
        card(150, 104, 130, 72, GREEN, GREEN_BG, "Saved for the next update", GREEN),
        tp(160, 132, "“numb down there” means saddle numbness", 116, 9.5),
        t(160, 168, "from Dana", 9, fill=MUTED),
    ]


# ---- Storyboard 2: supporting evidence, checked twice -----------------------
def sb2_a1():
    rows = [
        (True, "Signed, dated order"),
        (True, "Red flags: none found"),
        (True, "4+ weeks of conservative care"),
        (False, "Reasonable trial? needs you"),
    ]
    o = [person(34, 100, "neutral", "Dana", nurse=True), monitor(68, 26, 210, 150, "PolicyLens 1.1 · case 2 of 9")]
    o.append(t(78, 62, "68 years old · back pain 7 weeks", 9.5, weight=700))
    for i, (ok, label) in enumerate(rows):
        y = 86 + i * 22
        o.append(check(80, y - 3, 10) if ok else qmark(85, y - 4, 7))
        o.append(t(98, y, label, 9.5, weight=400 if ok else 700, fill=INK if ok else AMBER))
    return o


def sb2_a2():
    return [
        rect(10, 46, 118, 96, BLUE_BG, BLUE, 1.6, 6),
        t(20, 64, "Medicare policy", 10, weight=700, fill=BLUE),
        tp(20, 84, "“at least four weeks of conservative care”", 100, 10, italic=True),
        arrow(130, 94, 158, 94, AMBER, 2.2),
        doc(162, 30, 118, 156, "PT note", [None, "“Completed 6", "weeks of PT,", "twice a week,", "no improvement.”", None, None], hi=(1, 2, 3, 4)),
    ]


def sb2_a3():
    return [
        rect(14, 34, 262, 56, GREEN_BG, GREEN, 1.6, 6),
        check(26, 62, 14),
        t(50, 58, "Check 1: found word for word", 10.5, weight=700, fill=GREEN),
        t(50, 75, "in this patient's chart", 10),
        rect(14, 102, 262, 78, GREEN_BG, GREEN, 1.6, 6),
        check(26, 130, 14),
        t(50, 126, "Check 2: supports the criterion", 10.5, weight=700, fill=GREEN),
        t(50, 143, "a second model reads it", 10),
        meter(50, 156, 170, 0.92, GREEN),
        t(228, 164, "high", 10, weight=700, fill=GREEN),
    ]


def sb2_a4():
    return [
        person(38, 100, "smile", "Dana", nurse=True, reach="right"),
        doc(84, 26, 168, 160, "PT discharge note · Oct 2", [None, None, "“Completed 6 weeks of PT,", "twice a week,", "no improvement.”", None, None, None], hi=(2, 3, 4)),
        cursor(214, 100),
    ]


def sb2_a5():
    return [
        stack(16, 118, "40 pp", 50, 38, MUTED, 0.45),
        t(45, 176, "not needed", 9.5, "middle", 600, MUTED),
        person(112, 96, "smile", "Dana", nurse=True),
        rect(150, 40, 128, 118, GREEN_BG, GREEN, 1.6, 6),
        check(162, 64, 14),
        t(184, 68, "Approved", 13, weight=800, fill=GREEN),
        tp(162, 92, "Sent to the office with the criteria and quotes used", 108, 9.5),
    ]


def sb2_b1():
    return [
        doc(14, 32, 150, 140, "PT note", [None, "“Began PT on Oct 8.", "Plan: 6 weeks.”", None, None, None], hi=(1, 2), size=10),
        calendar(188, 50, 74, 74, "OCT", "16"),
        t(225, 144, "request sent", 10, "middle", 700, MUTED),
    ]


def sb2_b2():
    return [
        rect(14, 32, 262, 50, GREEN_BG, GREEN, 1.6, 6),
        check(26, 57, 13),
        t(48, 54, "Check 1: found word for word", 10.5, weight=700, fill=GREEN),
        t(48, 70, "in this patient's chart", 9.5),
        rect(14, 94, 262, 88, AMBER_BG, AMBER, 1.6, 6),
        qmark(32, 118, 10),
        t(50, 122, "Check 2: unsure", 10.5, weight=700, fill=AMBER),
        meter(50, 136, 170, 0.45, AMBER),
        t(228, 144, "low", 10, weight=700, fill=AMBER),
        t(50, 168, "“Check the dates.”", 10.5, weight=700, fill=AMBER, italic=True),
    ]


def sb2_b3():
    x0, per_day = 30, 8.0  # timeline: 8 px per day, starting Oct 8
    x16, x28 = x0 + 8 * per_day, x0 + 28 * per_day
    return [
        rect(12, 30, 264, 40, PAPER, FAINT, 1.2, 4),
        t(22, 55, "“Began PT on Oct 8. Plan: 6 weeks.”", 10.5, italic=True),
        ln(26, 59, 146, 59, AMBER, 2.4),
        ln(x0, 128, x28 + 10, 128, INK, 2),
        ln(x0, 120, x0, 136, INK, 2),
        ln(x16, 120, x16, 136, INK, 2),
        t(x0, 150, "Oct 8", 9.5, "middle", 600),
        t(x16, 150, "Oct 16", 9.5, "middle", 600),
        pth(f"M{x0},{110} V104 H{x16} V110", AMBER, 2),
        t((x0 + x16) / 2, 99, "8 days", 10, "middle", 800, AMBER),
        pth(f"M{x0},{146 + 18} V170 H{x28} V164", MUTED, 1.6),
        t((x0 + x28) / 2 + 30, 184, "4 weeks needed", 9.5, "middle", 700, MUTED),
        ln(x28, 120, x28, 136, MUTED, 1.6, "3 3"),
    ]


def sb2_b4():
    return [
        person(34, 100, "neutral", "Dana", nurse=True, reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.1 · case 3 of 9"),
        t(80, 56, "4+ weeks of conservative care", 10, weight=700),
        button(82, 66, 82, 26, "Met"),
        button(172, 66, 92, 26, "Not met", "selected", RED),
        cursor(250, 84),
        rect(82, 102, 182, 52, PAPER, INK, 1.4, 4),
        t(90, 118, "Why:", 9.5, weight=700, fill=MUTED),
        tp(90, 132, "PT began 8 days before the request.", 168, 9.5),
    ]


def sb2_b5():
    return [
        person(38, 98, "neutral", "Dana", nurse=True),
        arrow(64, 120, 186, 120, INK, 2),
        rect(72, 62, 112, 44, PAPER, INK, 1.4, 4),
        t(80, 78, "Not met", 9.5, weight=700, fill=RED),
        t(80, 94, "PT began 8 days ago", 9, fill=INK),
        person(220, 98, "neutral", "plan physician"),
        pill(124, 156, "override logged", GREEN_BG, GREEN, GREEN, 9.5),
    ]


# ---- Storyboard 3: evidence against approval --------------------------------
def sb3_a1():
    return [
        person(34, 100, "neutral", "Dana", nurse=True),
        monitor(68, 40, 210, 120, "PolicyLens 1.2 · case 4 of 9"),
        rect(80, 70, 186, 58, PAPER, FAINT, 1.2, 4),
        rect(80, 70, 5, 58, RED, RED, 0, 1),
        arrow(96, 92, 112, 92, GREEN, 2.2, head=6),
        arrow(132, 92, 116, 92, RED, 2.2, head=6),
        t(140, 96, "Conflicting evidence", 10, weight=700, fill=RED),
        t(92, 118, "4+ weeks of conservative care", 9.5),
    ]


def sb3_a2():
    return [
        rect(8, 34, 130, 132, GREEN_BG, GREEN, 1.6, 6),
        pill(52, 50, "supports", PAPER, GREEN, GREEN, 9),
        t(18, 76, "Doctor's note", 10, weight=700),
        tp(18, 96, "“Completed 6 weeks of PT.”", 112, 10.5, italic=True),
        rect(150, 34, 130, 132, RED_BG, RED, 1.6, 6),
        pill(204, 50, "argues against", PAPER, RED, RED, 9),
        t(160, 76, "PT visit record", 10, weight=700),
        t(160, 98, "Sep 2   visit", 10),
        t(160, 116, "Sep 5   visit", 10),
        t(160, 138, "no more visits", 10, weight=700, fill=RED),
    ]


def sb3_a3():
    return [
        ln(144, 176, 144, 74, INK, 2.6),
        pth("M126,180 L162,180 L144,170 Z", INK, 1.6, INK),
        ln(56, 66, 232, 92, INK, 2.6),
        circ(144, 79, 3.5, INK, INK, 1),
        ln(56, 66, 56, 82, INK, 1.4),
        ln(232, 92, 232, 108, INK, 1.4),
        rect(12, 82, 90, 50, GREEN_BG, GREEN, 1.6, 5),
        t(57, 100, "note: 6 weeks", 9.5, "middle", 700, GREEN),
        t(57, 120, "check: medium", 9, "middle", 400, GREEN),
        rect(186, 108, 92, 50, RED_BG, RED, 1.6, 5),
        t(232, 126, "record: 2 visits", 9.5, "middle", 700, RED),
        t(232, 146, "check: high", 9, "middle", 400, RED),
    ]


def sb3_a4():
    return [
        person(34, 100, "neutral", "Dana", nurse=True, reach="right"),
        monitor(70, 26, 208, 92, "PolicyLens 1.2 · case 4 of 9"),
        button(82, 54, 184, 30, "Request PT discharge note", "primary"),
        cursor(240, 72),
        envelope(98, 136, 44, 30),
        arrow(146, 151, 160, 151, INK, 1.8, head=6),
        card(164, 128, 114, 50, BLUE, label="to the ordering office", label_color=MUTED),
        tp(172, 156, "Note: 6 weeks. Record: 2 visits.", 102, 9),
    ]


def sb3_a5():
    return [
        doc(10, 36, 96, 118, "PT discharge", ["“Stopped after", "2 visits.”", None, None, None], hi=(0, 1)),
        arrow(110, 96, 128, 96, INK, 2),
        rect(132, 50, 92, 94, PAPER, INK, 1.4, 4),
        rect(138, 58, 38, 78, GREEN_BG, GREEN, 1.2, 3),
        rect(180, 58, 38, 78, RED_BG, RED, 1.2, 3),
        t(157, 88, "note", 9, "middle", 600, GREEN),
        t(157, 104, "6 weeks", 9, "middle", 800, GREEN),
        t(199, 88, "record", 9, "middle", 600, RED),
        t(199, 104, "2 visits", 9, "middle", 800, RED),
        person(248, 96, "neutral", "plan physician"),
    ]


def sb3_b1():
    return [
        person(40, 100, "neutral", "doctor", reach="right"),
        doc(84, 34, 194, 128, "Doctor's note", ["“No PT. Completed 6 weeks of a", "home exercise program,", "no relief.”", None, None], size=10),
    ]


def sb3_b2():
    return [
        policylens(18, 30),
        arrow(62, 60, 80, 90, INK, 2),
        rect(40, 94, 236, 84, RED_BG, RED, 1.6, 6),
        t(52, 112, "argues against conservative care", 9.5, weight=700, fill=RED),
        t(52, 150, "“No PT.”", 20, weight=800, fill=RED, italic=True),
        pill(232, 150, "unsure", AMBER_BG, AMBER, AMBER, 10),
    ]


def sb3_b3():
    return [
        rect(12, 30, 264, 86, PAPER, FAINT, 1.2, 4),
        rect(20, 40, 50, 18, RED_BG, "none", 0, 3),
        t(24, 54, "“No PT.", 11, weight=700, fill=RED, italic=True),
        t(72, 54, "Completed 6 weeks of a", 11, italic=True),
        ln(72, 59, 196, 59, GREEN, 2.4),
        t(24, 76, "home exercise program,", 11, italic=True),
        ln(24, 81, 148, 81, GREEN, 2.4),
        t(24, 98, "no relief.”", 11, italic=True),
        qmark(30, 140, 10),
        tp(48, 138, "Unsure: the same sentence mentions 6 weeks of exercise.", 222, 10, fill=AMBER, italic=True),
    ]


def sb3_b4():
    return [
        person(34, 100, "neutral", "Dana", nurse=True, reach="right"),
        monitor(70, 26, 208, 150, "PolicyLens 1.2 · case 5 of 9"),
        rect(82, 50, 182, 48, RED_BG, RED, 1.4, 5, opacity=0.5),
        t(92, 68, "argues against", 9, weight=700, fill=RED),
        t(92, 88, "“No PT.”", 13, weight=800, fill=RED, italic=True),
        ln(86, 74, 258, 74, INK, 2.2),
        button(82, 112, 182, 30, "Dismiss: home exercise counts", "selected", GREEN, 9.5),
        cursor(252, 134),
    ]


def sb3_b5():
    return [
        person(40, 98, "smile", "Dana", nurse=True),
        rect(74, 38, 104, 46, GREEN_BG, GREEN, 1.6, 6),
        check(86, 60, 13),
        t(106, 66, "Approved", 12, weight=800, fill=GREEN),
        rect(104, 108, 66, 28, RED_BG, RED, 1.4, 4, dash="4 3"),
        t(137, 127, "“No PT”", 10, "middle", 700, RED),
        arrow(174, 122, 214, 122, MUTED, 1.8, "4 3"),
        cross(186, 112, 14, RED, 2.8),
        person(244, 98, "neutral", "plan physician"),
        pill(138, 172, "dismissal logged", GREEN_BG, GREEN, GREEN, 9.5),
    ]


# ---- Bridges: Stages 6 and 7 between storyboards ----------------------------
def bridge_1():
    return [
        person(70, 102, "smile", "Dana", nurse=True),
        calendar(112, 40, 56, 56, "LATER", "+2w", BLUE),
        monitor(196, 26, 420, 150, "PolicyLens · what changed in version 1.1"),
        t(212, 64, "Now reads plain-language descriptions of saddle numbness.", 12, weight=700),
        t(212, 92, "•  Learned from 14 nurse corrections, including yours.", 11.5),
        t(212, 116, "•  Tested on held-back cases before release.", 11.5),
        t(212, 140, "•  See the corrections it learned from  ›", 11.5, fill=BLUE, weight=600),
    ]


def bridge_2():
    return [
        person(70, 102, "smile", "Dana", nurse=True),
        monitor(130, 26, 486, 150, "PolicyLens · version 1.2 and your settings"),
        t(146, 62, "Compares therapy dates with the request date.", 12, weight=700),
        t(146, 86, "•  Learned from 12 nurse overrides, including yours; passed the test cases first.", 11),
        rect(146, 106, 456, 52, BLUE_BG, BLUE, 1.2, 5),
        toggle(160, 124),
        t(202, 137, "Always show me the dates PolicyLens weighed", 12, weight=700, fill=BLUE),
    ]


# ---- Content ----------------------------------------------------------------
STORYBOARDS = [
    {
        "file": "storyboard-1-escalation-triage",
        "title": "Storyboard 1 of 3 · Escalation triage: why this case needs a nurse",
        "subtitle": (
            "AI feature: PolicyLens approves cases that meet every criterion with checked evidence, asks offices "
            "for missing records, and sends every other case to a nurse with the reason. It never denies.   "
            "Reader: Dana, a utilization management (UM) nurse at a Medicare Advantage plan."
        ),
        "A": [
            ("S1 / G1", "Monday, 8 a.m.: 40 lumbar MRI requests came in over the weekend.", sb1_a1, False),
            ("S1 / G2", "PolicyLens approves 26 clear cases, asks offices for missing records on 5, and sends Dana the other 9.", sb1_a2, False),
            ("S5 / G11", "Each case in Dana's queue names the criterion that needs a nurse, and why.", sb1_a3, False),
            ("S2 / G4", "For the first case, it shows the surgeon's sentence: an injection depends on the MRI.", sb1_a4, True),
            ("S2 / G3", "Working in deadline order, Dana approves it in minutes and clears the queue by noon.", sb1_a5, False),
        ],
        "B": [
            ("S3 / G6", "A patient tells the doctor, “I'm numb down there when I wipe,” and the doctor writes those exact words.", sb1_b1, False),
            ("S5 / G10", "Unsure the words mean saddle numbness, a red flag, PolicyLens does not approve; it puts the case first in Dana's queue.", sb1_b2, False),
            ("S5 / G11", "The case shows the patient's words and why PolicyLens is unsure.", sb1_b3, True),
            ("S4 / G9", "Dana recognizes the red flag, marks it confirmed with one click, and approves the scan.", sb1_b4, False),
            ("S7 / G15", "The patient is scanned that afternoon, and Dana's correction is saved as a new example.", sb1_b5, False),
        ],
        "stages": "B, Stage 4: G9, Dana corrects the red flag (B4).   Stage 5: G10, PolicyLens shows doubt (B2); G11, it explains why (B3).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.3, “Unknown”): our notes are written by an LLM in medical terms, "
            "so a patient's own words, like “numb down there,” never appear in the data."
        ),
    },
    {
        "file": "storyboard-2-supporting-evidence",
        "title": "Storyboard 2 of 3 · Supporting evidence, checked twice",
        "subtitle": (
            "AI feature: for each criterion, PolicyLens cites the chart sentence that meets it, checks that the quote is "
            "word for word in this patient's chart, and has a second model check that it supports the criterion.   "
            "Reader: Dana, UM nurse."
        ),
        "A": [
            ("S1 / G1", "Dana opens a case escalated for one judgment call; every other criterion already has evidence.", sb2_a1, False),
            ("S5 / G11", "It shows the policy line beside the sentence it found in the physical therapy (PT) note.", sb2_a2, False),
            ("S1 / G2", "Two separate checks: the quote is really in this chart, and a second model agrees it supports the criterion.", sb2_a3, False),
            ("S2 / G4", "Dana clicks the quote, sees it in the PT note, and decides to rely on it.", sb2_a4, True),
            ("S7 / G16", "Dana approves without reading the 40-page chart, and the office sees which sentences were used.", sb2_a5, False),
        ],
        "B": [
            ("S2 / G4", "Another chart says “Began PT on Oct 8. Plan: 6 weeks.” The request was sent on Oct 16.", sb2_b1, False),
            ("S5 / G10", "PolicyLens cites it for “at least four weeks,” but the second check is unsure: “check the dates.”", sb2_b2, False),
            ("S5 / G11", "The highlight shows the words it weighed: therapy began only eight days before the request.", sb2_b3, True),
            ("S4 / G9", "Dana marks the criterion not met with one click and types why.", sb2_b4, False),
            ("S7 / G15", "The case goes to the plan physician with Dana's note, not approved on a near-miss; the override is logged.", sb2_b5, False),
        ],
        "stages": "B, Stage 4: G9, Dana overrides the verdict (B4).   Stage 5: G10, PolicyLens shows doubt (B2); G11, it shows the words it weighed (B3).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.2, splits): planted near-misses come from a fixed template list, "
            "such as “started PT last week,” so the verifier never practiced counting the days between two dates."
        ),
    },
    {
        "file": "storyboard-3-evidence-against",
        "title": "Storyboard 3 of 3 · Evidence against approval",
        "subtitle": (
            "AI feature: PolicyLens also cites sentences that argue against a criterion, shows both sides, and says how "
            "sure it is, so a misread sentence never becomes a reason to deny.   Reader: Dana, UM nurse."
        ),
        "A": [
            ("S5 / G11", "Dana opens a case marked “conflicting evidence” for conservative care.", sb3_a1, False),
            ("S2 / G4", "PolicyLens shows both sides: the doctor's note says six weeks of PT, but the PT record lists two visits.", sb3_a2, False),
            ("S1 / G2", "Each side gets its own check, and the visit record outweighs the summary line.", sb3_a3, True),
            ("S4 / G7", "Dana asks the office for the PT discharge note with one click; the request names the conflict.", sb3_a4, False),
            ("S7 / G16", "The note confirms two visits, and the plan physician gets the case with both sentences side by side.", sb3_a5, False),
        ],
        "B": [
            ("S2 / G4", "Another note says: “No PT. Completed 6 weeks of a home exercise program, no relief.”", sb3_b1, False),
            ("S5 / G10", "PolicyLens quotes “No PT” as evidence against conservative care, but marks it unsure.", sb3_b2, False),
            ("S5 / G11", "It shows the whole sentence and why it is unsure: the same sentence mentions six weeks of exercise.", sb3_b3, True),
            ("S4 / G8", "Dana dismisses that reading with one click: a home exercise program is conservative care.", sb3_b4, False),
            ("S7 / G15", "Dana approves, so “No PT” never reaches a physician as a reason to deny; the dismissal is logged.", sb3_b5, False),
        ],
        "stages": "B, Stage 4: G8, Dana dismisses the misreading (B4).   Stage 5: G10, PolicyLens shows doubt (B2); G11, it shows the whole sentence (B3).",
        "datasheet": (
            "Error from the datasheet (proposal Appendix B.3, collection): negation is planted from a fixed taxonomy as one "
            "short clause, such as “denies radiculopathy,” so a negation followed by another treatment never appears."
        ),
    },
]

BRIDGES = [
    {
        "file": "bridge-1-to-2",
        "title": "Between storyboards 1 and 2 · Stages 6 and 7",
        "tags": ["S6 / G14", "S7 / G18"],
        "tagline": "Two weeks later, PolicyLens tells Dana what changed, which corrections it learned from, and that it was tested before release.",
        "draw": bridge_1,
    },
    {
        "file": "bridge-2-to-3",
        "title": "Between storyboards 2 and 3 · Stages 6 and 7",
        "tags": ["S6 / G13", "S7 / G17"],
        "tagline": "Dana's overrides shape the next release, and a new setting lets Dana always see the dates PolicyLens weighed.",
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
    total = sum(len(tag) * 10 * 0.58 + 14 for tag in tag_list) + 8 * (len(tag_list) - 1)
    cx = x + w / 2 - total / 2
    for tag in tag_list:
        tw = len(tag) * 10 * 0.58 + 14
        o.append(pill(cx + tw / 2, y, tag, TAG_BG, TAG_LINE, INK, 10))
        cx += tw + 8
    o.append(tp(x + w / 2, y + h + 20, tagline, w - 6, 13, "middle", 500, INK, 1.27))
    return "".join(o)


def storyboard(sb):
    h = 780
    o = [
        t(MX, 42, sb["title"], 24, weight=800),
        tp(MX, 68, sb["subtitle"], W - 2 * MX, 13, fill=MUTED, lh=1.35),
    ]
    for row, label, color, bg, y in (("A", "A · PolicyLens is right", GREEN, GREEN_BG, 132), ("B", "B · PolicyLens is wrong", RED, RED_BG, 436)):
        o.append(pill(MX + 92, y - 22, label, bg, color, color, 12))
        for i, (tag, tagline, draw, calib) in enumerate(sb[row]):
            x = MX + i * (PW + GAP)
            o.append(panel(x, y, PW, PH, f"{row}{i + 1}", [tag], tagline, draw, calib))
    o.append(t(MX, 724, sb["stages"], 12.5, weight=700))
    o.append(tp(MX, 746, sb["datasheet"], W - 2 * MX, 12.5, fill=MUTED, lh=1.3))
    return svg_doc(W, h, "\n".join(o))


def bridge(br):
    h, pw = 360, 640
    x, y = (W - pw) / 2, 100
    o = [
        t(MX, 42, br["title"], 22, weight=800),
        tp(MX, 66, "The same person carries the thread: a correction Dana made in the last B becomes a change Dana can see and control before the next A.", W - 2 * MX, 13, fill=MUTED),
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
