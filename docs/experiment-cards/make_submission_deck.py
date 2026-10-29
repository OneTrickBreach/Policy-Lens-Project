"""Build the submission deck: all three experiment cards, in the seminar deck's style.

Run from the repository root:
    uv run --no-project --python 3.12 --with python-pptx==1.0.2 docs/experiment-cards/make_submission_deck.py

The content follows the final cards (main.tex, card-f1.tex, card-f2.tex, card-f3.tex,
closing.tex); change the cards first, then this script. The look comes from make_deck.py,
the deck presented on Oct 27. Each card gets the same eight slides: a cover, the feature
and its Storyboard B, the candidates, the split and controlled conditions, the metric and
slice, the error analysis and decision rule, the fallback and technical debt, and the empty
comparison table. The deck has no speaker notes. Writes
PolicyLens_Experiment_Cards_Deck.pptx next to this file.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_deck as md  # noqa: E402  (palette and building blocks of the presented deck)

OUT = HERE / "PolicyLens_Experiment_Cards_Deck.pptx"
IMG = HERE / "img"
X0, W, SW = md.X0, md.W_FULL, md.SLIDE_W
INK, TEAL, DEEP, DEEP_2 = md.INK, md.TEAL, md.DEEP, md.DEEP_2
MINT, MINT_LINE, MINT_TEXT, SOFT, MUTED, WHITE = md.MINT, md.MINT_LINE, md.MINT_TEXT, md.SOFT, md.MUTED, md.WHITE
VIOLET, VIOLET_BG, GREEN, GREEN_BG = md.VIOLET, md.VIOLET_BG, md.GREEN, md.GREEN_BG
RED, RED_BG, AMBER, AMBER_BG = md.RED, md.RED_BG, md.AMBER, md.AMBER_BG
FOOT = "PolicyLens  ·  Experiment cards  ·  Architecture and Tooling Seminar  ·  Submitted Oct 29, 2026"
TOP, BODY_H = 1.45, 5.45  # content area under the title


# ---- Helpers -----------------------------------------------------------------
def L(lead, rest="", color=DEEP):
    """A paragraph with a bold lead-in."""
    return [(lead + (" " if rest else ""), True, color), (rest, False)]


def new(prs, title):
    s = md.new_slide(prs, title, number=len(prs.slides) + 1)
    md.footer(s, FOOT)
    return s


def row(s, y, h, specs, gap=0.22):
    """Cards side by side across the content width. Each spec: w (relative), head, body, and options."""
    total = sum(sp["w"] for sp in specs)
    avail = W - gap * (len(specs) - 1)
    x = X0
    for sp in specs:
        w = avail * sp["w"] / total
        md.card(s, x, y, w, h, sp["head"], sp["body"], fill=sp.get("fill", WHITE), line=sp.get("line", MINT_LINE),
                head_color=sp.get("color", TEAL), body_size=sp.get("size", 12.5), head_size=sp.get("hsize", 16),
                bullets=sp.get("bullets", True))
        x += w + gap


def table(s, y, widths, heads, rows, head_size=11, body_size=11, head_h=0.75, row_h=0.55, x=X0):
    """A native table: dark header, alternating mint rows, first column bold."""
    shape = s.shapes.add_table(len(rows) + 1, len(heads), Inches(x), Inches(y), Inches(sum(widths)),
                               Inches(head_h + row_h * len(rows)))
    tbl = shape.table
    for j, w in enumerate(widths):
        tbl.columns[j].width = Inches(w)
    tbl.rows[0].height = Inches(head_h)
    for i in range(1, len(rows) + 1):
        tbl.rows[i].height = Inches(row_h)
    for j, h in enumerate(heads):
        c = tbl.cell(0, j)
        c.fill.solid()
        c.fill.fore_color.rgb = DEEP
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        c.margin_left = c.margin_right = Inches(0.06)
        p = c.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        md.runs_into(p, h, head_size, WHITE, bold=True)
    for i, r in enumerate(rows, start=1):
        for j, val in enumerate(r):
            c = tbl.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = MINT if i % 2 else WHITE
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.margin_left = c.margin_right = Inches(0.06)
            c.text_frame.word_wrap = True
            if val:
                md.runs_into(c.text_frame.paragraphs[0], val, body_size, DEEP if j == 0 else INK, bold=(j == 0))
    return shape


# ---- Opening slides ------------------------------------------------------------
def slide_title(prs):
    s = md.new_slide(prs, "PolicyLens: three AI features, three planned experiments", dark=True)
    t = s.shapes.title
    t.top, t.width, t.height = Inches(1.3), Inches(7.6), Inches(2.3)
    for r in t.text_frame.paragraphs[0].runs:
        r.font.size = Pt(38)
    md.text(s, X0, 0.7, 7.6, 0.4, "Architecture and Tooling Seminar  ·  Experiment cards  ·  October 2026", size=16, bold=True, color=MINT_TEXT)
    md.text(s, X0, 3.7, 7.6, 1.0, "One card per AI feature in specification §2: the handout's twelve fields, the labeling items, and an empty comparison table", size=18, color=MINT_TEXT)
    md.text(s, X0, 4.85, 7.6, 0.8, [[("PolicyLens  ·  Team Policy Lens", True, WHITE)],
                                    [("Devadarshini Pazhanivel Thenmozhi, Ishan Biswas, Sri Sai Teja Mettu Srinivas", False, MINT_TEXT)]], size=15)
    cards = [("F1", "Criteria-tree drafting", "Drafting the policy into typed rules", None),
             ("F2", "Evidence citation, two-stage verification", "Checking that each quote supports its rule", "Presented in class, Oct 27"),
             ("F3", "Case decision and documentation request", "Approve, escalate, or request records", None)]
    xr, wr = 8.75, 3.98
    for i, (cid, name, line, tag) in enumerate(cards):
        y = 1.0 + i * 1.62
        md.box(s, xr, y, wr, 1.42, DEEP_2, MINT_LINE, name=f"Card {cid}")
        md.text(s, xr + 0.2, y + 0.12, 0.9, 0.5, cid, size=24, bold=True, color=WHITE, font=md.HEAD_FONT)
        md.text(s, xr + 1.05, y + 0.14, wr - 1.2, 0.62, name, size=14, bold=True, color=WHITE, font=md.HEAD_FONT)
        md.text(s, xr + 1.05, y + 0.78, wr - 1.2, 0.5, line, size=12, color=MINT_TEXT)
        if tag:
            md.pill(s, xr + wr - 2.3, y - 0.17, 2.2, 0.32, tag, VIOLET, WHITE, size=11)
    chips = [("Decision support only, never determinations", 4.3), ("Synthetic data only", 2.6), ("No clinical reviewer: a rubric per criterion", 4.3)]
    x = X0
    for label, w in chips:
        md.pill(s, x, 6.0, w, 0.5, label, DEEP, WHITE, size=14, line=MINT_TEXT)
        x += w + 0.25
    md.footer(s, FOOT, dark=True)


def slide_overview(prs):
    s = new(prs, "What PolicyLens does, and what this submission contains")
    row(s, TOP, 3.55, [
        {"w": 1, "head": "PolicyLens", "fill": MINT, "line": None, "body": [
            "Reads Medicare's Lumbar MRI policy (LCD L34220) against a synthetic patient chart",
            "Cites the chart sentence that decides each criterion, and checks every citation twice: word for word in this chart (stage 1), and actually supporting the criterion (stage 2)",
            "Returns AUTO_APPROVE, ESCALATE or INSUFFICIENT_DOCUMENTATION; it never denies"]},
        {"w": 1, "head": "This submission", "body": [
            "One card for each AI feature in specification §2. The list is unchanged since the Week 6 walkthrough, and each Storyboard B is the one presented on Oct 20",
            "We presented card F2 in depth at the seminar on Oct 27; no changes were requested in class",
            "No experiment has run. The decision rules were written on Oct 25, and the commit that adds the cards dates them",
            "Slide 38 lists what we tightened after the seminar, from our own review"]},
    ])
    stages = [("LCD L34220", WHITE, INK, MINT_LINE), ("F1  Criteria tree", VIOLET_BG, VIOLET, VIOLET), ("Retrieval", WHITE, INK, MINT_LINE),
              ("Extraction", WHITE, INK, MINT_LINE), ("F2  Two checks", VIOLET_BG, VIOLET, VIOLET), ("F3  Decision", VIOLET_BG, VIOLET, VIOLET)]
    w, gap = 1.72, 0.36
    x0 = X0 + (W - (6 * w + 5 * gap)) / 2
    md.text(s, X0, 5.2, W, 0.35, "Where the three AI features sit in the pipeline (policy parsing, rendering and the tree walk are deterministic)", size=13, bold=True, color=DEEP)
    for i, (label, fill, color, line) in enumerate(stages):
        x = x0 + i * (w + gap)
        md.pill(s, x, 5.7, w, 0.5, label, fill, color, size=13, line=line)
        if i < 5:
            md.arrow(s, x + w + 0.04, 5.8, w=0.28, h=0.3, color=MUTED)
    md.text(s, X0, 6.35, W, 0.5, "The F2 box covers both checks: stage 1 (word for word) and stage 2 (supports the criterion).", size=12, color=MUTED)


def slide_glance(prs):
    s = new(prs, "The three cards at a glance")
    heads = ["Card", "Task type", "Candidates, simplest first", "Storyboard B slice", "Selected on"]
    rows = [
        ["F1  Criteria-tree drafting", "Generation, scored as typing and claim scope", "Rule-based transcription; logistic regression; Nemotron 3 Super",
         "Broad-category clauses (“conservative management”)", "Fewest unfaithful slice leaves, with zero dangerous typing errors and a faithful-leaf rate ≥ 0.80"],
        ["F2  Evidence citation (presented)", "Classification: three verdicts per claim–span pair", "Zero-shot NLI; logistic regression; fine-tuned DeBERTa-v3-base; Inkling Small judge",
         "Planted near-misses (“started PT last week”)", "Near-miss catch rate, with support precision's Wilson lower bound ≥ 0.95 on the pipeline's spans"],
        ["F3  Case decision", "Classification with abstention", "B0 rules; logistic regression; B1 (LLM, no verification); PolicyLens",
         "Compound-negation red flags (“No numbness; worsening weakness”)", "Correct routing on the slice, with no dev-test false approval and acceptance criteria 5 and 6"],
    ]
    table(s, TOP, [2.1, 2.0, 2.8, 2.45, W - 9.35], heads, rows, head_size=13, body_size=13, head_h=0.55, row_h=1.25)
    md.text(s, X0, 6.0, W, 0.8, [L("Every rule has the same shape:", "a gate (the specification's hard rules and the originator's targets), then a ladder on the Storyboard B slice where a more complex candidate must beat every simpler one, then the foundation-model rule. Ties go to the simpler candidate.", TEAL)], size=13)


# ---- Shared design -------------------------------------------------------------
def slide_data(prs):
    s = new(prs, "Data: how the synthetic data is generated")
    row(s, TOP, 4.35, [
        {"w": 1, "head": "Patients", "body": [
            "At least 600 Synthea patients (Apache-2.0), skewed toward Medicare ages",
            "A custom low-back-pain module adds back-pain episodes, dated conservative care (therapy, medication, home exercise), red flags at controlled rates, and the MRI order behind each request"]},
        {"w": 1, "head": "Notes", "body": [
            "Google's Gemma 4 31B writes one to three notes per case from the structured record",
            "Difficulty is planted on purpose: negation, vague durations, note–record contradictions, undocumented care, buried facts, near-misses",
            "Every planted span goes to an injection manifest with its character offsets, checked word for word"]},
        {"w": 1, "head": "Labels", "body": [
            "About 120 gold cases labeled by hand, per criterion (slide 9)",
            "About 400 silver cases labeled from the manifests, 20% audited",
            "Gold and silver are always reported separately"]},
        {"w": 1, "head": "A stress mix", "fill": VIOLET_BG, "line": VIOLET, "color": VIOLET, "body": [
            "Injection rates are set so each slice has enough cases: ≥ 40 near-miss spans and ≥ 30 compound-negation cases in dev-test",
            "Overall rates describe this hard mix, not a health plan's case mix; the holdouts use the same mix"]},
    ])
    md.text(s, X0, 6.0, W, 0.85, [L("The only real document", "is the public LCD L34220 version 40, pinned by its hash. No real patient data is used or sent to any model; only synthetic or public text goes to an LLM, and commercial guidelines never do.", TEAL)], size=13)


def slide_partitions(prs):
    s = new(prs, "One partition for every card, and the leakage it prevents")
    bar_w = 6.7
    seg = {"Train": (MINT, TEAL), "Validation": (GREEN_BG, GREEN), "Dev-test": (VIOLET_BG, VIOLET), "Holdout": (DEEP, WHITE)}
    pools = [("Gold: hand labels, 120 cases", [("Validation", 40), ("Dev-test", 40), ("Holdout", 40)], 120, 1.45),
             ("Silver: labels from manifests, 400 cases", [("Train", 120), ("Validation", 40), ("Dev-test", 40), ("Holdout", 200)], 400, 2.7)]
    for label, parts, total, y in pools:
        md.text(s, X0, y, bar_w, 0.36, label, size=14, bold=True, color=DEEP)
        x = X0
        for name, n in parts:
            w = bar_w * n / total
            shape = md.box(s, x, y + 0.4, w - 0.04, 0.58, seg[name][0], radius=0.0, name=f"Bar: {name}")
            tf = shape.text_frame
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            md.runs_into(p, f"{name} {n}" if w > 1.3 else str(n), 12, seg[name][1], bold=True)
            x += w
    uses = [("Train", "fit learned candidates (silver only)"), ("Validation", "every tuning trial, calibration fit and threshold"),
            ("Dev-test", "the Week 9 tables and error analysis, scored once per candidate and seed"),
            ("Holdout", "the reported numbers (reads #1 and #2); never used to choose")]
    for i, (name, desc) in enumerate(uses):
        y = 4.0 + i * 0.47
        md.pill(s, X0, y, 1.35, 0.37, name, seg[name][0], seg[name][1], size=12)
        md.text(s, X0 + 1.5, y + 0.02, 5.25, 0.42, desc, size=13)
    xr, wr = 7.6, SW - X0 - 7.6
    md.card(s, xr, TOP, wr, 4.4, "Leakage each choice prevents", [
        L("By person:", "all of a patient's cases sit in one partition; notes copy text forward, so a random split would put one sentence in train and test", VIOLET),
        L("By template:", "each near-miss and negation phrasing belongs to one partition only", VIOLET),
        L("By model family:", "Gemma (Google) writes the notes; no candidate is a Google model", VIOLET),
        L("By label:", "gold labelers never see manifests; learned models train on silver only", VIOLET),
        L("By people:", "owners freeze rules, features and prompts before labeling dev-test; few-shot examples and word lists come from train only", VIOLET),
        L("By time:", "not applicable; Synthea dates are simulated and the policy is pinned", VIOLET)], body_size=12, head_size=16)
    md.text(s, X0, 6.0, W, 0.85, [L("Assigned at generation,", "by a seeded script, before anyone reads a case. The totals are the specification's; each dev pool is now split three ways. Until Week 9, the CI subset and full runs use train and validation only, so dev-test stays unread.", TEAL)], size=13)


def slide_controlled(prs):
    s = new(prs, "Controlled conditions, the same on every card")
    row(s, TOP, 4.3, [
        {"w": 1, "head": "Same inputs", "body": ["Within a card: the same partitions, canonical chart text from the pinned renderer, frozen tree (F2, F3) and metric code, unit-tested on hand-computed cases"]},
        {"w": 1, "head": "Equal tuning", "body": ["12 trials per candidate, all scored on validation", "A trial is one full validation run of one configuration: hyperparameters, a prompt version, or a rule revision", "Every scored candidate then gets the same Platt scaling"]},
        {"w": 1, "head": "Test used once", "body": ["Dev-test is scored once per candidate and seed, after configurations freeze", "Code version and results are committed together"]},
        {"w": 1, "head": "Seeds", "body": ["Three runs per candidate: training seeds, resamples, or sampled LLM runs at one fixed temperature", "Cells give the mean; spread is the SD; proportions carry the Wilson 95% interval of the median seed", "Deterministic candidates report a spread of zero"]},
        {"w": 1, "head": "Compute", "body": ["Each card states a budget per candidate", "Local models run on the team's laptop (RTX 5070 Ti, 12 GB), where latency is measured", "LLMs run on OpenRouter's free tier; every response is cached"]},
    ])
    md.text(s, X0, 5.95, W, 0.9, [L("The median seed", "is taken by the card's slice metric; it is the run McNemar's test and the error analysis use.", TEAL)], size=13)


def slide_rules(prs):
    s = new(prs, "How every decision rule works")
    steps = [
        ("a  Gate", WHITE, MINT_LINE, TEAL, [
            "The specification's hard rules (§2, acceptance criteria in §7) and the originator's targets",
            "Set so a candidate that passes can still pass the holdout test: F2 gates precision on its Wilson lower bound; F3, with 40 cases per pool, requires no false approval"]),
        ("b  Ladder on the slice", MINT, None, TEAL, [
            "Candidates in table order, simplest first",
            "A later one wins only if it beats every earlier eligible one on the Storyboard B slice, by McNemar's exact test on the same items, p < 0.05",
            "Only disagreements count: with 30–40 items, a win needs ≥ 6 all one way (or 8–1, 10–2)"]),
        ("c  Foundation models", VIOLET_BG, VIOLET, VIOLET, [
            "An LLM-based candidate must also beat both the baseline and the smaller trained models on the slice, eligible or not"]),
        ("d  Ties", WHITE, MINT_LINE, TEAL, [
            "Go to the simpler candidate", "The overall metric never breaks a tie"]),
    ]
    row(s, TOP, 3.55, [{"w": w, "head": h, "fill": f, "line": ln, "color": c, "body": b} for (h, f, ln, c, b), w in zip(steps, [1.05, 1.2, 0.95, 0.75])])
    md.card(s, X0, 5.2, W, 1.7, "Inspectability scale (defined before any result)", [
        "3: every output traces to rules or weights a person can read    ·    2: a local model whose token attributions we can compute    ·    1: an API model of which we see only the output",
        "If a rule selects a candidate the specification does not name, it ships only after a signed amendment (Contract Clause 6)."], head_size=14, body_size=12.5, bullets=False)


def slide_slices(prs):
    s = new(prs, "The Storyboard B slices")
    md.text(s, X0, TOP, W, 0.6, "A slice is the named subset of test items where a card's Storyboard B failure lives, reported for every candidate. The decision rule uses it, so no candidate can win on an average while failing the case we storyboarded.", size=14)
    heads = ["Card", "Slice", "Size", "Slice metric"]
    rows = [["F1", "Broad-category clauses (“conservative management”, the red-flag list, “other nerve-root compromise”)", "about 3 leaves", "Leaves drafted narrower, broader, omitted or mistyped"],
            ["F2", "Planted near-misses (“started physical therapy last week” against four weeks)", "≥ 40 pairs", "Share not judged ENTAILED (the near-miss catch rate)"],
            ["F3", "Red flags sharing a sentence with a negation (“No numbness; worsening weakness in her foot.”)", "≥ 30 cases", "Share routed to the gold outcome (correct routing)"]]
    table(s, 2.25, [0.8, 5.6, 1.6, W - 8.0], heads, rows, head_size=13, body_size=13, head_h=0.5, row_h=0.75)
    row(s, 5.3, 1.6, [
        {"w": 1, "head": "How they are built", "body": ["F2 and F3 items are planted from templates that belong to dev-test and holdout only, so no learned candidate trained on their phrasing; F1's slice is the policy itself"]},
        {"w": 1, "head": "Why they are small, and what that means", "fill": VIOLET_BG, "line": VIOLET, "color": VIOLET, "body": ["Every slice item needs a hand label, and gold is 120 cases. A small real improvement can lose to the simpler candidate; F1's slice is too small for a test, so it compares counts"]},
    ], gap=0.25)


def slide_labeling(prs):
    s = new(prs, "Labeling plan: our own labels, and how disagreement is settled")
    row(s, TOP, 5.45, [
        {"w": 1, "head": "Who labels", "body": [
            "All three of us, against a written rubric per criterion: what counts as MET and NOT_DOCUMENTED, worked examples including the likeliest near-miss",
            "Authority: the LCD clause, else the ACR Appropriateness Criteria, read by people only",
            "No clinician reviews the labels; the model card says so"]},
        {"w": 1, "head": "How many", "body": [
            "120 gold cases, about 1,000 criterion labels, with a stance and a support label on every evidence span",
            "30 validation cases labeled by all three; the other 90 split three ways; holdout labeled in separate sessions",
            "About 400 silver cases from the manifests",
            "F1: every policy sentence labeled by the steward and again by a second member"]},
        {"w": 1, "head": "A second, blind pass", "fill": VIOLET_BG, "line": VIOLET, "color": VIOLET, "body": [
            "Labelers mark the evidence they find, without seeing manifests, so planted spans could stay unlabeled",
            "So every gold validation and dev-test case also gets its planted spans as bare claim–span pairs, roles hidden: proves, refutes, or neither",
            "Pipeline output is never labeled: an unmatched pipeline span counts as unconfirmed"]},
        {"w": 1, "head": "Disagreement", "body": [
            L("Measured:", "pairwise Cohen's κ per criterion and for support labels on the 30 shared cases; κ on F1's labels and scope judgments; 20% silver audit by two people"),
            L("Resolved:", "κ < 0.70 means the rubric is underspecified, so it is rewritten and relabeled; the 25 hardest cases are settled together; a criterion needing clinical judgment is retyped JUDGMENT; silver error > 5% means the generator is fixed")]},
    ])


# ---- The cards ------------------------------------------------------------------
def card_cover(prs, c):
    s = md.new_slide(prs, f"Card {c['id']}: {c['name']}", dark=True)
    t = s.shapes.title
    t.top, t.height = Inches(1.0), Inches(1.2)
    for r in t.text_frame.paragraphs[0].runs:
        r.font.size = Pt(32)
    md.text(s, X0, 0.6, 6.0, 0.4, f"Card {c['id']} of 3", size=16, bold=True, color=MINT_TEXT)
    if c.get("presented"):
        md.pill(s, X0 + 1.7, 0.6, 2.6, 0.36, "Presented in class, Oct 27", VIOLET, WHITE, size=12)
    md.text(s, X0, 2.3, W, 0.8, c["question"], size=20, italic=True, color=MINT_TEXT)
    heads = ["Decision support only, never determinations", "Synthetic data only", "Clinical reviewer"]
    w, gap = (W - 0.5) / 3, 0.25
    for i, (head, body) in enumerate(zip(heads, c["scoping"])):
        x = X0 + i * (w + gap)
        md.box(s, x, 3.55, w, 3.2, DEEP_2, MINT_LINE, name=f"Scoping {i + 1}")
        md.text(s, x + 0.2, 3.68, w - 0.4, 0.5, head, size=14, bold=True, color=WHITE, font=md.HEAD_FONT)
        md.text(s, x + 0.2, 4.25, w - 0.4, 2.4, body, size=13, color=MINT_TEXT)
    md.text(s, X0, 3.18, W, 0.35, "Scoping conditions (instructor's shortlist, specification §8)", size=12, bold=True, color=MINT_TEXT)
    md.footer(s, FOOT, dark=True)


def card_feature(prs, c):
    s = new(prs, f"{c['id']}  ·  The feature and its Storyboard B")
    f = c["feature"]
    row(s, TOP, 1.9, [
        {"w": 1.0, "head": "Input", "color": TEAL, "body": [f["input"]], "bullets": False, "size": 12},
        {"w": 1.25, "head": "Output", "color": DEEP, "body": [f["output"]], "bullets": False, "size": 12},
        {"w": 1.15, "head": "Who acts on it", "color": GREEN, "body": [f["who"]], "bullets": False, "size": 12},
        {"w": 0.85, "head": "Task type", "color": VIOLET, "body": [f["task"]], "bullets": False, "size": 12, "fill": VIOLET_BG, "line": VIOLET},
    ])
    pic = s.shapes.add_picture(str(c["image"]), Inches(X0), Inches(3.5), width=Inches(W))
    h = pic.height / 914400  # EMU per inch
    md.text(s, X0, 3.55 + h, W, 0.65, [L(f"Storyboard B · {c['sb_lead']}", c["sb_text"], TEAL)], size=13)
    md.box(s, X0, 6.28, W, 0.62, VIOLET_BG, VIOLET, name="What this card compares")
    md.text(s, X0 + 0.15, 6.3, W - 0.3, 0.58, [L("What this card compares:", f["compares"], VIOLET)], size=12, anchor=MSO_ANCHOR.MIDDLE)


def card_candidates(prs, c):
    cands = c["candidates"]
    s = new(prs, f"{c['id']}  ·  {len(cands)} candidates, simplest first")
    n = len(cands)
    gap = 0.22
    w = (W - gap * (n - 1)) / n
    for i, (kind, name, what, why, owner, insp) in enumerate(cands):
        x, y, h = X0 + i * (w + gap), TOP, BODY_H
        md.box(s, x, y, w, h, WHITE, MINT_LINE, name=f"Candidate: {name}")
        md.pill(s, x + 0.18, y + 0.16, 1.6, 0.32, kind, MINT, TEAL, size=11)
        md.text(s, x + 0.18, y + 0.56, w - 0.36, 0.7, name, size=16, bold=True, color=DEEP, font=md.HEAD_FONT)
        md.text(s, x + 0.18, y + 1.22, w - 0.36, 1.45, what, size=12, color=MUTED, italic=True)
        md.text(s, x + 0.18, y + 2.65, w - 0.36, 0.3, "Why it is a candidate", size=12, bold=True, color=TEAL)
        md.text(s, x + 0.18, y + 2.95, w - 0.36, 1.85, why, size=12, bullets=True, space_after=4)
        md.text(s, x + 0.18, y + h - 0.66, w - 0.36, 0.6, [[("Row owner: ", True), (owner, False)], [("Inspectability: ", True), (insp, False)]], size=12, space_after=1)


def card_split(prs, c):
    s = new(prs, f"{c['id']}  ·  Split design and controlled conditions")
    row(s, TOP, BODY_H, [
        {"w": 1, "head": "4  Split design, and the leakage it prevents", "body": c["split"], "size": 12},
        {"w": 1, "head": "5  Controlled conditions", "body": c["controlled"], "size": 12},
    ], gap=0.25)


def card_metric(prs, c):
    m = c["metric"]
    s = new(prs, f"{c['id']}  ·  Metric, target, Storyboard B slice and calibration")
    w1, w2, w3, gap = 4.3, 4.3, W - 8.6 - 0.44, 0.22
    md.box(s, X0, TOP, w1, BODY_H, MINT, name="Metric card")
    md.text(s, X0 + 0.2, TOP + 0.12, w1 - 0.4, 0.4, "6  Metric and target", size=16, bold=True, color=TEAL, font=md.HEAD_FONT)
    md.text(s, X0 + 0.2, TOP + 0.5, w1 - 0.4, 0.85, m["stat"], size=40, bold=True, color=TEAL, font=md.HEAD_FONT)
    md.text(s, X0 + 0.2, TOP + 1.3, w1 - 0.4, 0.65, m["stat_label"], size=13, bold=True, color=DEEP, font=md.HEAD_FONT)
    md.text(s, X0 + 0.2, TOP + 2.0, w1 - 0.4, BODY_H - 2.1, m["body"], size=12, bullets=True, space_after=4)
    md.card(s, X0 + w1 + gap, TOP, w2, BODY_H, "7  Storyboard B slice", c["slice"], head_color=VIOLET, body_size=12, head_size=16)
    md.card(s, X0 + w1 + w2 + 2 * gap, TOP, w3, BODY_H, "8  Calibration", c["calibration"], body_size=12, head_size=16)


def card_rule(prs, c):
    r = c["rule"]
    s = new(prs, f"{c['id']}  ·  Error analysis and decision rule")
    wl = 3.35
    md.card(s, X0, TOP, wl, BODY_H, "9  Error analysis", c["error"], body_size=12, head_size=16)
    xr = X0 + wl + 0.22
    wr = W - wl - 0.22
    md.text(s, xr, TOP - 0.02, wr, 0.4, "10  Decision rule, written Oct 25 before any run, tightened after the seminar", size=15, bold=True, color=TEAL, font=md.HEAD_FONT)
    parts = [("Gate", WHITE, MINT_LINE, TEAL, r["gate"], 1.1), ("Ladder on the slice", MINT, None, TEAL, r["ladder"], 1.0),
             ("Foundation rule, ties", VIOLET_BG, VIOLET, VIOLET, r["foundation"], 0.8)]
    total = sum(p[5] for p in parts)
    avail = wr - 0.22 * 2
    x = xr
    for head, fill, line, color, body, rel in parts:
        w = avail * rel / total
        md.card(s, x, TOP + 0.45, w, 3.55, head, body, fill=fill, line=line, head_color=color, body_size=12, head_size=14)
        x += w + 0.22
    md.box(s, xr, TOP + 4.15, wr, BODY_H - 4.15, SOFT, MINT_LINE, name="Rule note")
    md.text(s, xr + 0.15, TOP + 4.2, wr - 0.3, BODY_H - 4.25, r["note"], size=12, anchor=MSO_ANCHOR.MIDDLE)


def card_debt(prs, c):
    s = new(prs, f"{c['id']}  ·  Fallback, technical debt and labels")
    row(s, TOP, BODY_H, [
        {"w": 0.85, "head": "11  Fallback", "body": c["fallback"], "size": 12, "fill": AMBER_BG, "line": AMBER, "color": AMBER},
        {"w": 1.75, "head": "12  Technical debt (Sculley et al., 2015)", "body": c["debt"], "size": 12},
        {"w": 0.95, "head": "Labels (own labels)", "body": c["labels"], "size": 12},
    ])


def card_table(prs, c):
    t = c["table"]
    s = new(prs, f"{c['id']}  ·  Comparison table: fixed now, filled in Weeks 8 and 9")
    first = 2.55
    rest = (W - first) / (len(t["heads"]) - 1)
    rows = [[r] + [""] * (len(t["heads"]) - 1) for r in t["rows"]]
    table(s, TOP, [first] + [rest] * (len(t["heads"]) - 1), t["heads"], rows, head_size=11, body_size=12, head_h=1.05, row_h=0.72)
    y = TOP + 1.05 + 0.72 * len(rows) + 0.15
    md.text(s, X0, y, W, 0.6, t["note"], size=12, color=MUTED)
    steps = [("Week 7, the seminar", "rows, columns, units, splits and the rule fixed; cells empty", VIOLET),
             ("Week 8, Nov 3", "the baseline row, from a pipeline that runs end to end", TEAL),
             ("Week 9, Nov 10", "every row, the error analysis, and the rule applied as written", GREEN)]
    w, gap = 3.85, 0.29
    y_steps = max(6.05, y + 0.72)
    for i, (when, what, color) in enumerate(steps):
        x = X0 + i * (w + gap)
        md.text(s, x, y_steps, w, 0.35, when, size=14, bold=True, color=color, font=md.HEAD_FONT)
        md.text(s, x, y_steps + 0.33, w, 0.5, what, size=12)


def add_card(prs, c):
    for build in (card_cover, card_feature, card_candidates, card_split, card_metric, card_rule, card_debt, card_table):
        build(prs, c)


# ---- Card content (from card-f1.tex, card-f2.tex, card-f3.tex) ------------------
F1 = {
    "id": "F1", "name": "Criteria-tree drafting", "image": IMG / "storyboard-1-B.png",
    "question": "Can a drafter turn the policy into typed rules without narrowing what they cover?",
    "scoping": [
        "The draft is a proposal. The policy steward signs off every node, and nothing ships unsigned.",
        "F1's only input is the public LCD, the one real document the specification allows (§8.2). Its downstream check runs on synthetic Synthea cases with notes written by Gemma 4 31B.",
        "None is confirmed. The reference is written from the LCD's own text (task A5.2).",
    ],
    "feature": {
        "input": "The pinned text of LCD L34220 version 40, with character offsets",
        "output": "An AND/OR tree of 8–10 leaf criteria, each with its verbatim clause and offsets, a type (OBJECTIVE, TEMPORAL, JUDGMENT, UNRESOLVABLE) and a one-sentence claim",
        "who": "The policy steward checks and signs off every node before the tree is frozen; the UM nurse later decides the JUDGMENT leaves",
        "task": "Generation of a structured tree, scored as clause selection, typing (four classes) and claim scope",
        "compares": "three ways to draft the tree, judged on how much the steward must fix and whether any drafter makes the dangerous error of typing a judgment call as checkable.",
    },
    "sb_lead": "the rule is narrowed.", "sb_text": "The AI drafts “physical therapy” where the policy says “conservative management”. The analyst reads the rule against the policy, rejects it, and only the corrected rule ships.",
    "candidates": [
        ("Baseline", "Rule-based transcription", "One leaf per coverage sentence; an ordered cue list types it (judgment words first, then durations); the claim quotes the clause into a template",
         ["How an analyst turns an LCD into a checklist by hand", "Never paraphrases, so it cannot narrow a category", "Inspectable and free; it can miss or mistype leaves"], "Ishan", "3 of 3"),
        ("Classical", "Logistic regression typist", "TF-IDF n-grams and cue features label each sentence: not a criterion, or one of the four types; claims and structure from the baseline",
         ["Tests whether typing, where the dangerous error lives, is learnable from cues", "Weights show which words push a sentence to JUDGMENT", "CPU, seconds; learns only from the policy's sentences"], "Devadarshini", "3 of 3"),
        ("Foundation", "Nemotron 3 Super draft", "Prompted with the criterion taxonomy and its rules; returns the whole tree as JSON; stage 1 rejects any clause not verbatim at its offsets",
         ["The only candidate that writes readable claims and proposes structure", "Public LCD (D-014); not the note generator's family (D-010)", "It paraphrases, so it is the most able to make Storyboard B's error"], "Teja", "1 of 3"),
    ],
    "split": [
        L("Items:", "every sentence of the LCD's coverage and documentation text, in five topics: red flags; conservative management; degenerative disease; repeat imaging; documentation"),
        L("Test:", "topics 1–2, which hold most leaves and the broad-category clauses. Validation: topics 3–5, where every trial is judged and the classical model trains by grouped cross-validation"),
        L("Nemotron's tuning", "prompts contain only validation text; the full policy is drafted once per seed after the prompt freezes"),
        L("Reference:", "the steward's A5.2 list and sentence labels, written before any draft is seen, labeled again by a second member"),
        L("Leakage prevented:", "by source (no candidate is tuned on its test topics) and anchoring (the reference predates every draft)"),
        L("Not preventable:", "the LCD is public, so Nemotron may have seen it and every member has read it. One policy measures workload and dangerous errors, not generalization"),
    ],
    "controlled": [
        "The same parsed text, offsets and taxonomy for all three",
        "12 validation trials each: rule-list revisions, hyperparameters (C × class weight × n-grams), or prompt versions; the test topics are scored once",
        L("Seeds:", "three sampled Nemotron drafts; the baseline and the classical model are deterministic (spread zero)"),
        L("Budget:", "0.5 CPU-hours each for the baseline and classical model; 60 API calls for Nemotron"),
        L("Judging:", "the steward and a second member judge each leaf's type and scope in shuffled, anonymized drafts. Blinding is partial (template claims are recognizable). The LCD's wording decides; where it does not, the second judge's call stands, because the steward owns the Nemotron row. κ is reported"),
    ],
    "metric": {
        "stat": "≥ 0.80", "stat_label": "faithful-leaf rate, and 0 dangerous typing errors",
        "body": [
            L("Faithful-leaf rate:", "reference leaves in the test topics reproduced with an overlapping clause (≥ 50% of the union), the same type, and a claim of the same scope"),
            L("Why:", "in Storyboard B the AI drafts “physical therapy” for “conservative management”. A narrowed rule that slips through sends every patient without therapy to the nurse, as it would have with Mr. Diaz"),
            L("Target:", "accepted by the originator on Oct 26; a point estimate, since about six test leaves cannot support an interval"),
            L("Also reported:", "dangerous typing errors, spurious leaves, the steward's sign-off minutes"),
        ],
    },
    "slice": [
        L("Broad-category leaves:", "clauses that name a category, not one item: “a reasonable trial of conservative management”, the red-flag list, “other nerve-root compromise”"),
        L("Slice metric:", "unfaithful slice leaves (omitted, narrowed, broadened or mistyped), summed over seeds; an omitted leaf counts, so drafting less cannot help"),
        L("Datasheet gap (B.3):", "our Synthea module records conservative care mostly as therapy referrals, so a narrowed claim would pass every development case. Track B therefore plants care without therapy in every partition"),
    ],
    "calibration": ["Not required: the sign-off screen shows the clause beside the draft, with no score, ranking or “did you mean” option", "So the table has no calibration column"],
    "error": [
        "Every unfaithful and spurious leaf, in all three seeds (a draft has about ten leaves, so all are inspected)",
        "Tagged omitted, narrowed, broadened, mistyped (with direction), wrong clause or wrong structure",
        "Compared with Storyboard B: is it a category replaced by its most common member?",
        "Each narrowed claim is checked by hand against the validation cases with care but no therapy",
    ],
    "rule": {
        "gate": ["Zero dangerous typing errors, in every seed", "Faithful-leaf rate ≥ 0.80, the accepted target", "A mistyped judgment leaf is what would break acceptance criterion 6"],
        "ladder": ["Baseline → classical → foundation", "Keep the earliest eligible, unless a later one has fewer unfaithful slice leaves than every earlier one and a faithful-leaf rate no lower", "Counts, not a test: 3 leaves × 3 seeds have no power"],
        "foundation": ["Nemotron only if it has fewer unfaithful slice leaves than both the baseline and the classical model, eligible or not", "Ties go to the simpler candidate"],
        "note": [L("What this rule decides:", "the rubric, every gold label and the manifests key on the tree's criterion IDs, so tree v1 is frozen first, from the A5.2 list and the planned draft, after sign-off. This comparison runs in Week 9, so it chooses the drafter for later versions (a v2, a new LCD version) and measures what v1's sign-off had to catch. Selecting a non-LLM drafter needs an amendment.", TEAL)],
    },
    "fallback": ["If no drafter is eligible, narrow the scope: the steward writes every type and claim by hand", "The AI only proposes clause offsets for stage 1 to check", "The sign-off screen marks each type and claim “set by the steward, not drafted”"],
    "debt": [
        L("Entanglement:", "the tree feeds F2's queries and claims, F3's walk and routing, the rubric, every gold label, the manifests and B0's rules; rewording a claim moves everything, so any change is a new version with a decision record and a full re-run"),
        L("Undeclared consumers:", "gold labels are keyed by criterion ID; a test fails if a label's ID is missing from the tree"),
        L("Hidden coupling:", "the note generator never sees claim text, or claim phrasing would leak into the charts"),
        L("Overrides:", "the nurse's corrections become new tree versions; the drafter is never trained on them"),
        L("Data dependency:", "Nemotron can change or retire; the signed tree ships, not the model"),
        L("World change:", "an LCD revision (version 41) voids this test; the tree is redrafted and signed again"),
    ],
    "labels": [L("Who:", "the steward labels every policy sentence; a second member labels it again; both judge every draft leaf's scope"),
               L("How many:", "every coverage and documentation sentence, the 8–10 reference leaves, every draft leaf"),
               L("Disagreement:", "κ on sentence labels and scope judgments; the LCD's wording decides; recorded")],
    "table": {
        "heads": ["Architecture (row owner)", "Faithful-leaf rate, test topics (share)", "Slice: unfaithful leaves (count, 3 seeds)", "Spread across seeds (SD)",
                  "Gate: dangerous typing errors (count)", "Training cost (CPU-h; API calls)", "Inference latency (s per full draft)", "Inspectability (1–3)"],
        "rows": ["Baseline: rule-based transcription (Ishan)", "Classical: logistic regression typist (Devadarshini)", "Foundation: Nemotron 3 Super draft (Teja)"],
        "note": "The baseline and the classical model are deterministic, so their spread is zero by construction. There is no calibration column: F1 shows no score. The decision rule is on slide 15.",
    },
}

F2 = {
    "id": "F2", "name": "Evidence citation with two-stage verification", "presented": True, "image": IMG / "storyboard-2-B.png",
    "question": "Can a second check catch a citation that is real but wrong?",
    "scoping": [
        "Verdicts are evidence shown to the nurse. No verdict denies anything, and the nurse can override every criterion.",
        "Every candidate is trained, tuned and tested on PolicyLens-LBP: Synthea patients from our low-back-pain module, with Gemma 4 31B notes and planted difficulty logged to manifests.",
        "None is confirmed. Support labels follow the per-criterion rubric.",
    ],
    "feature": {
        "input": "One PA request (a Synthea record as canonical text, plus 1–3 generated notes) and the frozen criteria tree",
        "output": "Per criterion: verbatim quotes with document ID and offsets, each with a stance, a stage-1 result, and a stage-2 verdict (ENTAILED, NOT_ENTAILED, CONTRADICTED) with a score",
        "who": "The UM nurse, on an escalated case: clause beside quote, “found” and “supports” as separate checks, the score, an override on every criterion",
        "task": "Classification: one of three verdicts per (claim, span, stance) pair, with a score",
        "compares": "the stage-2 verifier, the part that fails in Storyboard B and the only model we train. Retrieval, extraction and stage 1 are frozen (at the settings F3's validation trials choose), so a difference comes from the verifier.",
    },
    "sb_lead": "Mr. Park:", "sb_text": "“started physical therapy last week.” The quote is real, so stage 1 passes. The verifier leaned “proves”; only its low score sent the case to the nurse.",
    "candidates": [
        ("Baseline", "Zero-shot NLI", "DeBERTa-v3-large-mnli-fever-anli-ling-wanli, off the shelf: premise = span with context; hypothesis = the claim",
         ["How citation work checks support (ALCE)", "Three classes map 1:1 to our verdicts", "Local GPU: no chart text leaves the laptop"], "Teja", "2 of 3"),
        ("Classical", "Logistic regression", "Overlap, NegEx negation and scope, weeks against the requirement, onset words from the train templates, the stance",
         ["Our planted errors are surface patterns", "Every verdict traces to readable weights", "CPU; trains in minutes"], "Devadarshini", "3 of 3"),
        ("Deep", "DeBERTa-v3-base, fine-tuned", "From the MNLI checkpoint, one linear head, class-weighted loss; silver-train pairs plus sampled hard negatives",
         ["Small checkers can match LLM judges (MiniCheck, AttrScore)", "Learns from the text itself, not hand-built features", "Fits our 12 GB GPU in bf16"], "Ishan", "2 of 3"),
        ("Foundation", "Inkling Small judge", "Zero- or few-shot (examples from silver-train) via OpenRouter; score = share of 3 samples saying “proves” (D-005)",
         ["A third model family: not the generator, not the extractor", "Tests whether a general LLM reads durations better", "Free but rate-capped; must beat both smaller models"], "Ishan", "1 of 3"),
    ],
    "split": [
        L("Train:", "silver-train pairs from the manifests (planted support or refutation ENTAILED with its stance, CONTRADICTED with the opposite; near-miss and distractor NOT_ENTAILED), plus a sample of hard negatives"),
        L("Validation:", "support labels of the 40 gold validation cases, plus silver-validation pairs"),
        L("Test (40 gold dev-test cases):", "the pipeline spans, which are the overall metric (a span matching no labeled or planted span counts as unconfirmed, the same on the holdout), and the slice pairs; silver reported separately"),
        L("Leakage prevented:", "by person (copy-forward notes); by source (templates disjoint; no shared model family); by people (owners freeze before labeling dev-test; few-shot from silver-train)"),
        L("Silver-only training", "means the gold test also measures the silver-to-gold gap behind this Storyboard B"),
    ],
    "controlled": [
        "Same pairs, the same context (the sentence plus one either side), the same verdict mapping and metric code",
        L("12 validation trials each:", "baseline 3 templates × 2 contexts × 2 mappings; classical C × class weight × n-grams; deep learning rate × weighting × epochs (early stopping on macro-F1); foundation 12 prompt versions, one sample per case"),
        "Platt scaling fit on validation for all four",
        L("Seeds:", "3 training seeds (deep); 3 hard-negative samples (classical); 3 runs × 3 samples (foundation); the baseline is deterministic"),
        L("Budget:", "classical 1 CPU-h; baseline 1 GPU-h; deep 8 GPU-h; foundation 2,000 calls (960 trials, 240 final validation, 720 dev-test)"),
    ],
    "metric": {
        "stat": "≥ 0.95", "stat_label": "support precision, Wilson lower bound",
        "body": [
            L("Support precision:", "ENTAILED verdicts on the pipeline spans that gold confirms; the target the originator accepted (§4)"),
            L("Why:", "a wrong “proves” makes a criterion MET and the case can auto-approve unreviewed. A wrong “doesn't prove” reaches a person: the nurse, or a records request when it removes the only support"),
            L("Also reported:", "support recall, macro-F1, refuting precision, disagreement with gold; evidence recall (≥ 0.85) belongs to the frozen upstream, so it is reported once"),
        ],
    },
    "slice": [
        L("Near-misses:", "one pair per planted near-miss span in the gold dev-test cases, with the supporting stance it invites, labeled in the blind pass"),
        L("Slice metric:", "catch rate, the share not judged ENTAILED; acceptance criterion 4 at scale"),
        L("Also reported:", "wrong ENTAILED verdicts still scoring below 0.5 after calibration, the safety net the storyboard shows; not part of the rule"),
        L("Datasheet gap (B.2):", "silver labels record what the generator meant, so the slice uses hand labels; ≥ 40 spans"),
    ],
    "calibration": ["Required: the nurse sees the score (“0.41, low”), and F3's confidence uses the lowest score on the path",
                    "ECE with a reliability diagram, plus the Brier score, on dev-test after Platt scaling",
                    "10 equal-mass bins for continuous scores; per value for Inkling's four values"],
    "error": [
        "Median seed by slice catch rate; dev-test only, never the holdout",
        "Every slice error, plus 20 random wrong ENTAILED verdicts among the pipeline spans",
        "Two members tag each: Storyboard B's mechanism (an onset or duration short of the requirement), negation scope, label error, or new",
        "Tag counts compared across candidates; new mechanisms become failure-taxonomy entries",
    ],
    "rule": {
        "gate": ["On the gold dev-test pipeline spans:", "Precision's Wilson lower bound ≥ 0.95 (read #1's form)", "Disagreement with gold ≤ 10% (the spec's advisory trigger)", "Recall ≥ 0.80; ECE ≤ 0.10"],
        "ladder": ["Baseline → classical → deep → foundation", "Step up only if it catches more near-misses than every earlier eligible one: McNemar exact, median seed, p < 0.05 (≥ 6 one way, 8–1, 10–2)"],
        "foundation": ["Inkling must also beat the baseline and both smaller trained models (logistic regression, fine-tuned DeBERTa), eligible or not", "Ties go to the simpler"],
        "note": [L("Recorded", "as a decision record before holdout read #1. Selecting the logistic regression would add a verifier the specification does not name, so it needs a signed amendment (Contract Clause 6).", TEAL)],
    },
    "fallback": ["Stage 2 turns advisory: it can force an escalation, never an approval", "The best near-miss catcher runs as a veto, with the warning “support check not validated: read the sentence”", "Auto-approval stays off until a verifier qualifies; we report escalation quality", "Over 10% disagreement is the spec's own rule; a recall or calibration failure is our extension, told to the originator in writing"],
    "debt": [
        L("Entanglement:", "claims come from F1, so rewording one moves every verdict on it; results carry the tree version"),
        L("Unstable data dependency:", "spans come from Nemotron, a free model that can change or retire; IDs recorded, outputs cached"),
        L("Consumers:", "F3 counts MET only on ENTAILED and sets its threshold on our score, so any verifier change forces F3's threshold to be re-chosen; the review report and harness also read it"),
        L("Undeclared:", "anything comparing raw scores across verifiers; the model card defines the score"),
        L("Hidden feedback loop, avoided:", "overrides become regression tests, never labels; only escalated cases reach a person, so training on them would learn only from cases already doubted"),
        L("World change:", "real charts, a new LCD version, or a retired model would void Week 9"),
    ],
    "labels": [L("Who:", "all three of us, against the rubric"),
               L("How many:", "support labels of the 40 gold validation and 40 gold dev-test cases: the evidence labelers find plus every planted span (blind pass); silver from the manifests"),
               L("Disagreement:", "κ on support labels over the 30 shared cases; resolved through the rubric")],
    "table": {
        "heads": ["Architecture (row owner)", "Support precision on pipeline spans (share)", "Slice: near-miss catch rate (share)", "Spread across seeds (SD of both)",
                  "Calibration: ECE; Brier", "Gate: support recall; disagreement", "Training cost (GPU-h; CPU-h; API calls)", "Inference latency (ms per pair, median)", "Inspectability (1–3)"],
        "rows": ["Baseline: zero-shot NLI, DeBERTa-v3-large (Teja)", "Classical: logistic regression on pair features (Devadarshini)", "Deep: DeBERTa-v3-base, fine-tuned (Ishan)", "Foundation: Inkling Small judge (Ishan)"],
        "note": "Both metrics on gold dev-test, silver beside them; evidence recall, the same for every row, is reported once above the table. Baseline inference is deterministic (spread zero). Latency on the team's laptop; the foundation row includes the network.",
    },
}

F3 = {
    "id": "F3", "name": "Case decision and documentation request", "image": IMG / "storyboard-3-B.png",
    "question": "Does the verified pipeline route cases better than rules, a small model, or an unverified LLM?",
    "scoping": [
        "Approve, escalate, or request records; no denial exists, and every adverse path ends with a person. Our reading (no automated adverse determinations) awaits the instructor's confirmation.",
        "Every candidate is trained, tuned and tested on PolicyLens-LBP: Synthea patients with Gemma 4 31B notes and planted difficulty logged to manifests.",
        "None is confirmed. Case outcomes are derived from criterion labels that follow the rubric.",
    ],
    "feature": {
        "input": "In the deployed path: F2's verified criterion results and each criterion's type",
        "output": "AUTO_APPROVE, ESCALATE or INSUFFICIENT_DOCUMENTATION (missing criteria as a records request), a structural confidence score, a PAS-shaped response (certified or pended)",
        "who": "The UM nurse works escalations; the PA coordinator answers records requests; an auto-approval reaches no reviewer",
        "task": "Classification with abstention: three outcomes per case, ESCALATE as the abstention",
        "compares": "four ways to produce criterion results and confidence from the same chart, with the same tree walk, routing (JUDGMENT always escalates; an uncertain red flag goes to the nurse) and threshold procedure. Each supplies its own uncertainty signal.",
    },
    "sb_lead": "Ms. Chen:", "sb_text": "“No numbness; worsening weakness in her foot.” The “no” is misread, but the readings disagree, so the possible red flag goes to the nurse, never to a records request.",
    "candidates": [
        ("Baseline", "B0 keyword and rule matcher", "Patterns from the policy and the rubric, NegEx negation, a duration pattern. Uncertain when NegEx's scope is ambiguous; no score",
         ["The simplest automation a plan could deploy", "NegEx is the standard clinical negation rule", "Inspectable, free; if it does well, the data is too easy"], "Teja", "3 of 3"),
        ("Classical", "Logistic regression per criterion", "Top-k BM25 sentences (k in {3, 5}): TF-IDF, NegEx counts, weeks against the requirement, record flags. Uncertain below a validation margin",
         ["The smaller trained model the foundation rule needs", "CPU; every outcome traces to weights", "Tests whether the decision needs an LLM at all"], "Devadarshini", "3 of 3"),
        ("Foundation", "B1: BM25 + Nemotron, no verification", "Nemotron extraction, all criteria per call, three samples; no rerank, no stage 2. Confidence and uncertainty from sample agreement",
         ["The simplest LLM pipeline (close to Clackett 2026 and TrialGPT)", "Isolates what verification adds"], "Ishan", "1 of 3"),
        ("Deep + foundation", "PolicyLens", "Hybrid retrieval and rerank, Nemotron × 3, stage 1, stage 2 with F2's selected verifier; confidence = the minimum of the five D-005 components (fixed, untrained)",
         ["The only candidate that checks support", "Like B1, it sees the readings disagree", "F2 decides first, so dev-test may be slightly optimistic; read #2 is the unbiased check"], "Ishan", "1 of 3"),
    ],
    "split": [
        L("Unit:", "the case; patients never cross partitions"),
        L("Train:", "silver-train, for the classical model. Validation: thresholds, the classical model's margin, B0's rule revisions"),
        L("Test:", "dev-test, gold and silver separately; outcomes derived from criterion labels (D-007)"),
        L("Holdouts never choose:", "read #2 certifies the selected candidate's false-approval bound on the silver holdout, beside B0, B1 and the ablations"),
        L("Leakage prevented:", "by person; by source (templates disjoint; compound negation only in dev-test and holdout); by people (B0's rules and the classical features frozen before their authors label dev-test). No threshold or margin is set on dev-test"),
    ],
    "controlled": [
        "The same tree v1, tree-walk and routing code, and canonical text; one BM25 configuration (classical, B1, PolicyLens); one extraction prompt (B1, PolicyLens), frozen before this comparison",
        L("12 validation trials each:", "B0 rule revisions; classical C × class weight × k; B1 retrieval depth and layout; PolicyLens retrieval depth and rerank cut-off, which also freeze F2's pipeline"),
        L("LLM trials:", "three samples per case on the 40 gold validation cases, because confidence and uncertainty need all three"),
        L("Threshold:", "the lowest with no false approval on validation, for every scored candidate"),
        L("Seeds:", "3 bootstrap resamples (classical); 3 runs × 3 samples (B1, PolicyLens); B0 deterministic"),
        L("Budget:", "B0 0.1 CPU-h; classical 1 CPU-h; B1 2,500 calls; PolicyLens 2,500 calls and 3 GPU-h"),
    ],
    "metric": {
        "stat": "≤ 5%", "stat_label": "false approvals (Wilson upper bound, silver holdout)",
        "body": [
            L("Coverage at the operating point:", "the share auto-approved, the headline, always beside the false-approval rate; escalation precision ≥ 0.70"),
            L("Certifying ≤ 5%:", "needs ≥ 73 of 200 silver-holdout approvals with none false, so we report whether silver dev-test coverage reaches 37%"),
            L("Why:", "a misread negation costs both ways: a red-flag patient waits on a records request, or a negated red flag approves imaging nobody reviews. So we cap both and push coverage under the cap"),
            L("Also reported:", "accuracy per outcome, red-flag false holds, cost and latency"),
        ],
    },
    "slice": [
        L("Compound-negation red flags:", "a red flag after a negation (“No numbness; worsening weakness”), or a negated red flag beside a positive finding (“Worsening back pain; no saddle anesthesia”)"),
        L("Slice metric:", "correct routing, the share matching the gold outcome; a NEEDS_JUDGMENT red flag sent to the nurse is correct, an escalated clear one is safe but an error"),
        L("Dangerous misroutes,", "counted separately: a present red flag sent to a records request (gated at zero), a negated one auto-approved"),
        L("Datasheet gap (B.3):", "negation is one short clause; templates in dev-test and holdout only; ≥ 30 cases"),
    ],
    "calibration": ["Required: the report shows the confidence, and it decides which cases auto-approve",
                    "ECE of the confidence as the probability an approval is correct: 5 equal-mass bins, gold and silver pooled; per value for B1",
                    "AURC beside it (ranking, not calibration); B0 has no score"],
    "error": [
        "Median seed by slice routing; dev-test only",
        "Every slice misroute, every false approval, and 20 random false holds",
        "Tagged by the stage where it starts: retrieval, extraction, stage 2, aggregation or data",
        "Compared with Ms. Chen: did the “no” cover a second finding, and did the uncertainty signal fire?",
    ],
    "rule": {
        "gate": ["On dev-test, gold and silver each:", "No present red flag sent to a records request (D-021)", "No false approval; escalation precision ≥ 0.70",
                 "Criterion 5 on fragmented-care copies whose gold outcome is a records request; criterion 6 by construction"],
        "ladder": ["Candidates reaching 37% silver coverage first, since only they can certify", "B0 → classical → B1 → PolicyLens; step up only with higher correct routing than every earlier one (McNemar, pooled, p < 0.05, ≥ 6 one way)"],
        "foundation": ["B1 and PolicyLens must also beat B0 and the classical model on the slice", "Ties go to the simpler; coverage never breaks a tie"],
        "note": [L("Recorded", "before holdout read #2. If none reaches 37%, the ladder runs alone and we report the bound as not certifiable. Anything other than PolicyLens drops stage 2, so it needs an amendment and is reported as a finding.", TEAL)],
    },
    "fallback": ["Narrow the scope: auto-approval off", "Every case escalated, or a records request when only non-red-flag criteria are undocumented; red flags always reach the nurse", "The queue says “decision support only: not approved automatically”", "The headline becomes escalation quality; the originator is told in writing"],
    "debt": [
        L("Entanglement:", "the outcome depends on F1's tree, F2's extractor and verifier, and five signals; the threshold is re-chosen after any upstream change; every decision carries its provenance"),
        L("No correction cascade:", "the confidence is a fixed weakest-link rule, not a model trained on F2's outputs"),
        L("Consumers:", "PAS mapping, review report, the nurse's queue, records requests, the harness; undeclared: the auto-approval rate read as a target"),
        L("Feedback:", "auto-approvals are never reviewed, so overrides become tests only, and a deployment would audit a random sample; records requests teach practices what to write, so boilerplate could pass without the care"),
        L("Data dependencies and world change:", "the threshold is set on Gemma charts; real fragmented charts, an LCD revision, or the 2027 API rules would void Week 9"),
    ],
    "labels": [L("Who:", "all three of us, against the rubric"),
               L("How many:", "criterion labels for the 40 gold validation and 40 gold dev-test cases (8–10 per case); outcomes derived; silver from manifests"),
               L("Disagreement:", "κ per criterion on the 30 shared cases; resolved through the rubric")],
    "table": {
        "heads": ["Architecture (row owner)", "Coverage at the operating point (share)", "Slice: correct routing (share; misroutes)", "Spread across seeds (SD of coverage)",
                  "Calibration: ECE (AURC beside)", "Gate: false approvals; esc. precision; D-021; criterion 5", "Training cost (GPU-h; CPU-h; API calls)", "Inference latency (s per case, median)", "Inspectability (1–3)"],
        "rows": ["Baseline: B0 keyword and rule matcher (Teja)", "Classical: logistic regression per criterion (Devadarshini)", "Foundation: B1, BM25 + Nemotron, no verification (Ishan)", "Deep and foundation: PolicyLens (Ishan)"],
        "note": "Gold and silver dev-test reported separately in each cell. B0 is deterministic and shows no score. Ishan owns both LLM rows, so their configurations are committed beforehand and their results are reviewed by Teja or Devadarshini.",
    },
}


# ---- Closing slides --------------------------------------------------------------
def slide_person(prs):
    s = new(prs, "Person-with-AI check, planned for F2 and run in Week 9")
    md.text(s, X0, TOP, W, 0.45, [L("Question:", "does a reviewer decide criteria better with F2's evidence view than with the chart and the policy alone?", TEAL)], size=15)
    row(s, 2.05, 4.85, [
        {"w": 1, "head": "Participants and materials", "body": [
            "Four classmates outside the team, acting as UM nurses (eight if we can), after a consent script; anonymous codes P1–P8; they are not nurses, which limits the result",
            "Six validation cases (never dev-test or holdout) in two sets of three; each with three target criteria, including a near-miss and a negation"]},
        {"w": 1, "head": "Conditions and design", "body": [
            L("Without AI:", "the chart and the policy text"),
            L("With AI:", "the review-report mock-up: clause beside quote, “found” and “supports” as separate checks, and the score"),
            "One with-AI case shows a real verifier error from validation, disclosed at the end",
            "Within subjects: four participants cover the four combinations of which set gets AI and which comes first"]},
        {"w": 1, "head": "Measures and success", "fill": GREEN_BG, "line": GREEN, "color": GREEN, "body": [
            "Accuracy on the target criteria against gold (near-misses first), minutes per case, and whether the planted error was caught",
            L("Better means:", "higher accuracy with the evidence view, in no more time; with four to eight people we report counts, not significance"),
            L("Owner:", "Teja, who owns the review report; all three run sessions")]},
    ])


def slide_roles(prs):
    s = new(prs, "Roles: an owner for every row; the team owns the rules")
    heads = ["Card", "Baseline row", "Classical row", "Deep or foundation row"]
    rows = [["F1  Criteria-tree drafting", "Ishan: rule-based transcription", "Devadarshini: logistic regression", "Teja: Nemotron 3 Super draft"],
            ["F2  Evidence citation (presented)", "Teja: zero-shot NLI", "Devadarshini: logistic regression", "Ishan: fine-tuned DeBERTa-v3-base; Inkling Small judge"],
            ["F3  Case decision", "Teja: B0 rules", "Devadarshini: logistic regression", "Ishan: B1; PolicyLens"]]
    table(s, TOP, [3.0, 2.8, 2.9, W - 8.7], heads, rows, head_size=14, body_size=14, head_h=0.55, row_h=0.85)
    row(s, 4.75, 2.1, [
        {"w": 1, "head": "What a row owner does", "body": ["Chooses the specific model, builds it in Weeks 8 and 9, and reports its results", "Each member owns at least one row in every table; Ishan owns both deep-or-foundation rows on F2 and F3, which run on the team's laptop"]},
        {"w": 1, "head": "What the team owns", "fill": MINT, "line": None, "body": ["The partitions, the metrics, the Storyboard B slices and the decision rules, so no row owner can change them alone", "No one merges their own row's results: another member reviews them"]},
    ], gap=0.25)


CHANGES_1 = [
    ["Partitions", "PLAN §9.4, datasheet: dev and holdout only", "Each dev pool split by patient into train, validation and dev-test; holdouts unchanged", "A test set used once, and error analysis we may look at (D-008)"],
    ["Classical candidates", "Spec §2: DeBERTa verifiers and the Inkling judge; §6: only the verifier is trained", "A logistic regression on every card, as an experiment arm", "The handout requires a classical row; selecting one needs an amendment"],
    ["Baselines", "Spec §4: B0 and B1 are the benchmark's baselines", "B0 and B1 are F3 rows; F2's baseline is off-the-shelf NLI; F1's is rule-based transcription", "Each feature needs the simplest method for its own output"],
    ["Choosing on the holdout", "D-008: two holdout reads", "Chosen on dev-test once; read #2 reports the winner beside B0, B1 and the ablations", "Choosing on the holdout would bias its numbers"],
    ["Baseline numbers", "Spec §5: B0 and B1 measured on dev by Oct 27, the midpoint gate", "Baseline rows filled by Nov 3 (Week 8)", "The gate was missed; the team, originator included, keeps full scope rather than cut, and records it in writing"],
    ["Schedule", "Spec §5: aggregation, confidence, operating point and the fine-tuned verifier by Nov 17", "Needed by Nov 10", "The course fills every row in Week 9"],
    ["Development runs", "PLAN §11.2: a CI subset of gold-dev cases, full runs twice a week", "Train and validation cases only, until Week 9", "Dev-test stays unread until it is scored"],
    ["Advisory mode", "Spec §2: advisory if stage 2 disagrees with gold on > 10% of spans", "Also if no verifier passes the recall or calibration gate", "A verifier failing those cannot gate approvals; the originator is told"],
]
CHANGES_2 = [
    ["Row ownership", "PLAN §4: Track C owns baselines, training and evaluation", "At least one row per member on every card", "The handout's roles"],
    ["Compound negation", "Datasheet B.3: negation is one short clause", "Compound-negation templates, in dev-test and holdout only", "F3's slice (Storyboard 3 B)"],
    ["Conservative care", "Datasheet B.3: mostly therapy referrals", "Care without therapy planted in every partition", "F1's check (Storyboard 1 B)"],
    ["Generator input", "Not stated", "The note generator never sees claim text", "Claim wording would leak into the notes"],
    ["Calibration", "Spec §4 lists no calibration measure", "ECE for F2 and F3, Brier for F2; AURC beside F3's ECE", "The nurse sees these scores"],
    ["F1 target", "Spec §4 sets none", "Accepted Oct 26: zero dangerous typing errors, faithful-leaf rate ≥ 0.80", "A card states a target; this one is for the experiment"],
    ["Person-with-AI check", "Not planned", "A Week 9 walkthrough for F2 (slide 34)", "The handout requires one"],
]
SINCE = [
    ["F2", "Precision gated on a Wilson lower bound ≥ 0.95 (was a point estimate), over the frozen pipeline's spans, unmatched spans unconfirmed", "A 0.95 point estimate cannot pass read #1's interval test; labeled pairs alone overstate precision"],
    ["F2", "The slice is one pair per planted near-miss, labeled in a new blind pass; Inkling's examples come from silver-train", "First-pass labelers can skip planted spans; validation examples would leak"],
    ["F2", "Inkling must beat both smaller trained models", "A stricter reading of the handout's rule"],
    ["F3", "Slice metric is correct routing (was misroutes); coverage never breaks a tie", "Misroute counts would tie at zero and let coverage decide"],
    ["F3", "Gate: no dev-test false approval (allowed 5%), plus acceptance criteria 5 and 6", "5% on 40 cases cannot certify the bound; rules must draw on spec §7"],
    ["F3", "B0 and the logistic regression gain an uncertainty signal; PolicyLens's confidence is a fixed weakest-link rule", "Without a signal they could never escalate a doubtful red flag; a fitted combiner would be miscalibrated"],
    ["F1", "The slice counts omitted leaves; the accepted target is in the gate; tuning sees only validation text", "The verbatim candidates had no scope errors by construction"],
    ["All", "Budgets cover the protocol; every card states its data generation and labels; a stress-mix note; no dev-test in development runs", "The budgets did not add up; the handout asks for these on every card"],
]


def slide_changes(prs, rows, part):
    s = new(prs, f"Changes from earlier documents ({part} of 2)")
    table(s, TOP, [1.75, 3.35, 3.6, W - 8.7], ["Topic", "Earlier document said", "The cards say", "Why"], rows, head_size=12, body_size=11.5, head_h=0.45, row_h=0.6)


def slide_since(prs):
    s = new(prs, "Changes since the seminar, from our own review")
    md.text(s, X0, TOP - 0.05, W, 0.45, "No changes were requested in class on Oct 27. Before submitting, we checked the cards against the handout and the specification; no experiment has run.", size=13, color=MUTED)
    table(s, TOP + 0.5, [0.75, 6.2, W - 6.95], ["Card", "What changed", "Why"], SINCE, head_size=12, body_size=11.5, head_h=0.42, row_h=0.55)


def slide_records(prs):
    s = new(prs, "Decision records cited, and references")
    recs = [["D-001", "No denial outcome exists anywhere; only a plan physician may deny"],
            ["D-005", "Confidence is structural, never a model's self-report"],
            ["D-007", "Labels per criterion; case outcomes are derived from them"],
            ["D-008", "Holdouts read twice, by a person: #1 by Nov 10, #2 by Dec 1"],
            ["D-009", "Stage 2 sees only the claim and the span, never the retriever's reasoning"],
            ["D-010", "Note generator and pipeline models come from different families"],
            ["D-014", "Policy source: LCD L34220; commercial guidelines never go to a model"],
            ["D-021", "A clear red flag approves at once; an uncertain one goes to the nurse"],
            ["D-022", "“Never determinations” read as no automated adverse determinations; awaiting the instructor"]]
    table(s, TOP, [0.85, 5.15], ["Record", "Decision"], recs, head_size=12, body_size=11.5, head_h=0.4, row_h=0.5)
    refs = [
        "Chapman et al. (2001). NegEx. J. Biomed. Inform. 34(5)",
        "Clackett et al. (2026). LLMs vetting lumbar MRI referrals. Scott. Med. J. 71(2)",
        "Cohen (1960). Coefficient of agreement. Educ. Psychol. Meas. 20(1)",
        "Gao et al. (2023). ALCE: LLMs with citations. EMNLP",
        "Geifman & El-Yaniv (2017). Selective classification. NeurIPS 30",
        "Guo et al. (2017). Calibration of modern neural networks. ICML",
        "He et al. (2023). DeBERTaV3. ICLR",
        "Jin et al. (2024). TrialGPT. Nature Communications 15",
        "Laurer (2022). DeBERTa-v3-large-mnli-fever-anli-ling-wanli. Hugging Face",
        "McNemar (1947). Correlated proportions. Psychometrika 12(2)",
        "Sculley et al. (2015). Hidden technical debt in ML systems. NeurIPS 28",
        "Tang et al. (2024). MiniCheck. EMNLP",
        "Walonoski et al. (2018). Synthea. JAMIA 25(3)",
        "Wilson (1927). Probable inference. JASA 22(158)",
        "Yue et al. (2023). Attribution evaluation by LLMs. Findings of EMNLP",
    ]
    md.card(s, X0 + 6.25, TOP, W - 6.25, BODY_H, "References", refs, body_size=11, head_size=15)


def main() -> None:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(md.SLIDE_W), Inches(md.SLIDE_H)
    for build in (slide_title, slide_overview, slide_glance, slide_data, slide_partitions, slide_controlled,
                  slide_rules, slide_slices, slide_labeling):
        build(prs)
    for c in (F1, F2, F3):
        add_card(prs, c)
    slide_person(prs)
    slide_roles(prs)
    slide_changes(prs, CHANGES_1, 1)
    slide_changes(prs, CHANGES_2, 2)
    slide_since(prs)
    slide_records(prs)
    cp = prs.core_properties
    cp.title = "PolicyLens: Experiment Cards (Architecture and Tooling Seminar)"
    cp.author = cp.last_modified_by = "Team Policy Lens"
    cp.subject = "CS6170 AI Capstone, experiment cards"
    cp.comments = ""
    cp.revision = 1
    cp.created = cp.modified = datetime(2026, 10, 29, 12, 0, 0)
    prs.save(OUT)
    notes = sum(1 for sl in prs.slides if sl.has_notes_slide)
    print(f"wrote {OUT} ({len(prs.slides)} slides; {notes} with speaker notes)")


if __name__ == "__main__":
    main()
