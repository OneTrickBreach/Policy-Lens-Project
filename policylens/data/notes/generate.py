"""Generate a case's notes with the paid Gemma 4 31B, plant its injections, and record every
planted span with exact offsets (B6.3; docs/specs/note-generator.md).

    uv run python -m policylens.data.notes.generate --partition validation --limit 5 [--yes]

The model sees the rendered record and our own instructions only: never a criterion claim,
the criteria tree or the policy text (experiment card F1, field 12). Nothing here reads
data/criteria/ or data/policies/.
"""

import argparse
import dataclasses
import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path

from policylens import config
from policylens.data import cases as case_io
from policylens.data import splits
from policylens.data.notes import injections as inj
from policylens.data.notes import templates as tpl
from policylens.data.synthea import cohort
from policylens.fhir import render
from policylens.llm import generate as llm_generate
from policylens.llm import models
from policylens.llm.client import LLMError
from policylens.schemas import Document, canonical_text
from policylens.verify.span import check_span

PROMPT_VERSION = "notes-v6"  # see the spec: v1-v5 and the exam-silent section fix
VISIT_SECTIONS = ("History of Present Illness", "Past Medical History", "Medications",
                  "Review of Systems", "Exam", "Assessment and Plan")  # fmt: skip
MAX_TOKENS = 4000
TEMPERATURE = 0.7
MAX_ATTEMPTS = 4
PROMPT_WORDS = {"visit": 150, "pt": 60, "prior": 60}  # the lengths the prompt asks for
# Gemma writes a little under what it is asked (visit notes of 110-145 words on Oct 30), so a
# note is retried only below these.
MIN_WORDS = {"visit": 90, "pt": 35, "prior": 35}  # v5 visit notes ran 93-98 words at times
SEED = 20261030
COHORT_DIR = config.DATA_DIR / "synthea" / "output"
GEN_RECORD_DIR = config.MANIFESTS_DIR / "concept"
NOTE_SOURCES = {"visit": "pcp_visit", "pt": "pt_progress_note", "prior": "pcp_prior_visit"}
# Words that mean a concept is mentioned at all: a concept planned silent must have none.
CUES = {
    "RF": r"fever|chills|weight loss|night sweat|at night|saddle|bladder|bowel|incontinen|"
          r"retention|cancer|malignan|weakness|numbness|trauma|\b(fell|a fall)\b|osteopor|"
          r"immunosupp|drug use|cauda|red flag|\bstrength\b|sensation|reflex|neuro|"
          r"paresthesi|tingl|urinat|urinary|nocturia",
    "TX": r"surg|(?<!drug )(?<!intravenous )inject(?!ion drug)|epidural|operat|spine clinic|"
          r"pain clinic",
    "EXAM": r"\bstrength\b|reflex|sensation|straight[- ]leg|tender|range of motion|gait|"
            r"palpat|neurolog|\bexam(ination)? (shows|showed|reveals|revealed|finds|notable)|"
            r"(^|\n)\s*(physical )?exam(ination)?\s*:|vital|\bBP\b|blood pressure|"
            r"temperature|\btemp\b|spo2|pulse|heart rate",
}  # fmt: skip
# A blanket review of systems is a vague red-flag screen nobody planted (Oct 30): never allowed.
# "ROS negative for <finding>" names what is absent, so it isn't blanket: it is template NEG-06,
# which v6 dev-test runs planted and this check refused, 12 slots in a row (Oct 30).
BLANKET_ROS = (
    r"all (other )?systems|systems (were |are )?(reviewed|negative)(?! for)|"
    r"otherwise negative|ros (is |was )?negative(?! for)|negative review of systems|"
    r"review of systems (is |was )?negative(?! for)"
)
# Prompt wording that must never reach a note (v3 notes copied the episode-age line, Oct 30).
COPIED = r"before this visit|elapsed time|not to be quoted|in your own (clinical )?words"
# Background facts written in another template family's shape (Phase 1 review): the notes may
# list a past condition as a bare item, but never describe it as these templates do unless it
# is planted. (name, pattern, red flags under which the pattern is the case's own evidence)
CROSS_FAMILY = (
    (
        "other-site PT",
        r"(physio|physical therap|\bPT\b|rehab)[^.\n]*\b(knee|shoulder|rotator)\b|"
        r"\b(knee|shoulder|rotator)\b[^.\n]*(physio|physical therap|\bPT\b|rehab)",
        (),
    ),
    (
        "earlier-episode care",
        r"\b(prior|previous|earlier|past|old)\b[^.\n]*\b(back|lumbar)\b"
        r"[^.\n]*(therap|physio|\bPT\b)|(therap|physio|\bPT\b)[^.\n]*\b20(1\d|2[0-4])\b",
        (),
    ),
    (
        "as-needed analgesic",
        r"(only )?when (it|the pain|the back|her back|his back) "
        r"(flares|acts up|is bad)|(acetaminophen|tylenol)[^.\n]*\bonly\b",
        (),
    ),
    (
        "other-site injection",
        r"(inject|shot)[^.\n]*\b(hip|knee|shoulder)\b|"
        r"\b(hip|knee|shoulder)\b[^.\n]*(inject|shot)",
        (),
    ),
    (
        "urinary history",
        r"(nocturia|urinary frequency|frequent urination)[^.\n]*(years|unchanged|long-standing"
        r"|stable)|(long-standing|years of)[^.\n]*(nocturia|urinat)",
        ("cauda_equina",),
    ),
    (
        "skin lesion removed",
        r"(lesion|nevus|mole)[^.\n]*(excis|remov)|(excis|remov)[^.\n]*"
        r"(lesion|nevus|mole)",
        (),
    ),
    (
        "diet or weight",
        r"\b(on|started|began|following) a diet\b|\bdieting\b|weight (loss|management|"
        r"reduction) (program|plan|diet)|lost [^.\n]*(pounds|lb|kg)",
        ("weight_loss_night",),
    ),
    (
        "flu with fever",
        r"(flu|influenza)[^.\n]*(fever|febrile)|(fever|febrile)[^.\n]*"
        r"(flu|influenza)",
        (),
    ),
    (
        "minor fall",
        r"\b(fell|tripped|slipped)\b|\b(a|her|his) (minor )?fall\b",
        ("trauma_osteoporosis",),
    ),
    (
        "past spine consult",
        r"not a (surgical )?candidate|\bsurg[^.\n]*\b(years ago|20(1\d|2[0-4]))",
        (),
    ),
)
# Unplanted text that argues the other way about conservative care (Phase 1 review).
OPPOSITE = {
    "NOT_MET": r"refractory|failed (conservative|therapy|treatment)|despite (conservative|"
               r"therapy|physical therapy|treatment|pt)|(partial|minimal|no|limited) (response|"
               r"relief|improvement|benefit) (to|with|from|despite)|conservative (management|"
               r"therapy|care|treatment) (has|have) failed",
    "MET": r"(has not|hasn't|not yet|never) (tried|attempted|started|had) (any )?(physical "
           r"therapy|pt|therapy|treatment)|no (prior )?(therapy|treatment) (to date|yet)",
}  # fmt: skip
NUMBER_WORDS = {
    w: i
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
        ]
    )
}
# A template's quote must not say more than its pattern (review): e.g. NM-RF-09's symptom is
# past, so a present-tense bladder symptom would be a red-flag cue instead of a near-miss.
TEMPLATE_QUOTE_FORBID = {
    "NM-RF-09": r"\b(reports|has|have|having|is|are|increased|increasing|ongoing|currently|"
    r"now|new)\b",
}
CHRONIC = r"chronic (low )?back pain|chronic (lumbar|sciatica|radicul)|chronic lbp"
SYSTEM = (
    "You write realistic, concise outpatient clinical notes for a synthetic patient, for a "
    "software test set. Everything is fictional. Write in a plain clinical style. Use only "
    "facts from the record you are given and the instructions; invent nothing that "
    "contradicts the record. Do not mention these instructions, test sets or synthetic data."
)


class GenerationError(ValueError):
    """The model's answer can't be used as is; the case is retried, then rejected."""


@dataclass
class Planted:
    concept: str
    item: str
    role: str
    injection: str
    template_id: str | None
    document_id: str
    start_char: int
    end_char: int
    quote: str


def _note_dates(plan: inj.CasePlan, rec: tpl.Record) -> dict[str, date]:
    f = rec.facts
    out = {"visit": f.requested_on, "prior": f.onset}
    if f.pt_course is not None:
        out["pt"] = f.pt_course.visits[-1]
    return {k: v for k, v in out.items() if k in plan.notes}


def build_messages(plan: inj.CasePlan, rec: tpl.Record, record_docs: list[Document]
                   ) -> list[dict]:  # fmt: skip
    """The prompt: the rendered record, the notes to write and the numbered instructions."""
    f = rec.facts
    dates = _note_dates(plan, rec)
    record_text = "\n\n".join(d.text for d in record_docs)
    notes = "\n".join(f'- "{k}": a {NOTE_SOURCES[k].replace("_", " ")} dated {dates[k]}'
                      for k in plan.notes)  # fmt: skip
    asks = [i for i in plan.items if i.note not in ("record", "order")]
    lines = "\n".join(f"{i.id} (in the {i.note} note): {i.instruction}" for i in asks)
    silent = ""
    if plan.silent:
        words = {"RF": "red-flag symptoms of any kind (fever, weight loss, bowel or bladder "
                       "changes, numbness, weakness, cancer history, trauma)",
                 "TX": "surgery, injections, procedures or any treatment plan beyond what the "
                       "instructions say",
                 "EXAM": "a physical examination or any exam findings"}  # fmt: skip
        silent = (
            "\nDo NOT mention, anywhere in any note: "
            + "; ".join(words[c] for c in plan.silent)
            + "."
        )
    buried = ""
    if plan.buried:
        buried = (
            "\nThe visit note copies earlier text forward: it repeats the same History "
            "of Present Illness, past history and medication blocks three times, each "
            "labelled '(carried forward from <earlier date>)', with one short 'Interval "
            "update' between the second and third copy."
        )
    weeks = (f.requested_on - f.onset).days // 7
    sections = ", ".join(s for s in VISIT_SECTIONS if s != "Exam" or "EXAM" not in plan.silent)
    no_exam = ""
    if "EXAM" in plan.silent:
        # notes-v5 wrote an "Exam:" heading or vital signs in 18 of 23 exam-silent answers, each
        # rejected and retried: "leave out any section the instructions forbid" wasn't enough.
        no_exam = (
            "\n- This visit was documented without an examination: no note has an Exam or "
            "Physical Exam section, and none records vital signs, measurements, tenderness, "
            "range of motion, strength, reflexes, sensation or any other test or finding. The "
            "PT note describes attendance and exercises only."
        )
    user = f"""Patient: {f.age_at_request}-year-old {f.gender}. Lumbar spine MRI requested {f.requested_on}.

Structured record (rendered):
{record_text}

Write these notes:
{notes}

How the notes should read:
- Like real outpatient documentation, with section headings. The visit note has exactly these sections: {sections}. The other notes are shorter but still full notes.{no_exam}
- Length: the visit note {PROMPT_WORDS["visit"]}-{PROMPT_WORDS["visit"] * 2} words; each other note {PROMPT_WORDS["pt"]}-{PROMPT_WORDS["pt"] * 3} words.
- Past Medical History lists each past condition as a bare item with its year only, for example "Knee injury (2023)": never its treatment, cause, course or outcome. Medications are listed by name and strength only, never how often or why they are taken.
- Add routine, neutral detail (work, sleep, daily activities{"" if "EXAM" in plan.silent else ", vital signs within normal limits"}) that doesn't bear on the instructions below. In the Assessment and Plan, don't summarize how the pain has responded to treatment.
- Each instruction below becomes one sentence, placed naturally inside the note's prose, not as a list item and not as the note's first sentence.
- Background, not to be quoted: episode onset {f.onset}; elapsed time to this visit {weeks} wk. If a note names the duration of the back pain, it says acute (under 6 weeks), subacute (6 to 12 weeks) or chronic (over 12 weeks); never chronic otherwise.
- Never copy wording from these instructions or descriptions: say each thing in your own clinical words.
- In the Review of Systems, name only specific symptoms. Never write a blanket statement such as "all other systems negative" or "ROS otherwise negative".

The instructions, one sentence each, in your own words:
{lines}{silent}{buried}

Return one JSON object and nothing else:
{{"notes": [{{"type": "<visit|pt|prior>", "date": "YYYY-MM-DD", "text": "<full note>"}}],
  "spans": [{{"id": "<P1, P2, ...>", "note": "<visit|pt|prior>", "quote": "<the sentence, copied exactly from the note>"}}]}}
Give one "spans" entry for every instruction id above."""  # noqa: E501
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def _parse(text: str) -> dict:
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        obj = json.loads(s)
    except json.JSONDecodeError as e:
        raise GenerationError(f"answer is not one JSON object: {e}") from e
    if not isinstance(obj, dict) or not isinstance(obj.get("notes"), list):
        raise GenerationError("answer has no notes list")
    return obj


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _weeks_stated(quote: str) -> int:
    """The largest duration in weeks a sentence states (0 when none)."""
    found = [int(n) if n.isdigit() else NUMBER_WORDS.get(n.lower(), 0)
             for n in re.findall(r"\b(\d+|[a-z]+)[- ]weeks?\b", quote, re.I)]  # fmt: skip
    return max(found, default=0)


# A bare past-history item, as the prompt asks for them: "Knee injury (2023)".
BARE_ITEM = re.compile(r"^\s*(?:[-*\u2022]\s*)?[A-Z][^.\n:;]{0,60}\(\d{4}\)\.?\s*$", re.M)


def _sentences_without(text: str, quotes: list[str]) -> str:
    """The text without the given quotes, and without bare past-history items, which state a
    recorded fact and nothing more."""
    for q in quotes:
        text = text.replace(q, " ")
    return BARE_ITEM.sub(" ", text)


def realize(plan: inj.CasePlan, rec: tpl.Record, record_docs: list[Document], answer: str,
            case_id: str) -> tuple[list[Document], list[Planted]]:  # fmt: skip
    """Turn the model's answer into note Documents and planted spans, or raise."""
    obj = _parse(answer)
    dates = _note_dates(plan, rec)
    by_type: dict[str, Document] = {}
    for n in obj["notes"]:
        kind = n.get("type")
        if kind not in plan.notes or kind in by_type:
            raise GenerationError(f"unexpected or repeated note type {kind!r}")
        text = canonical_text(str(n.get("text", ""))).strip()
        if not text:
            raise GenerationError(f"empty {kind} note")
        by_type[kind] = Document.build(kind="note", owner_id=f"{case_id}-note-{kind}",
                                       text=text + "\n", source=NOTE_SOURCES[kind],
                                       case_id=case_id)  # fmt: skip
    for kind, doc in by_type.items():
        words = len(doc.text.split())
        if words < MIN_WORDS[kind]:
            raise GenerationError(f"{kind} note has {words} words; at least {MIN_WORDS[kind]}")
    if set(by_type) != set(plan.notes):
        raise GenerationError(f"notes {sorted(by_type)} != asked {sorted(plan.notes)}")
    spans = {s.get("id"): s for s in obj.get("spans", []) if isinstance(s, dict)}
    planted: list[Planted] = []
    for item in plan.items:
        if item.note in ("record", "order"):
            continue
        s = spans.get(item.id)
        if s is None:
            raise GenerationError(f"no span for {item.id}")
        quote = canonical_text(str(s.get("quote", ""))).strip()
        doc = by_type.get(s.get("note")) or by_type.get(item.note)
        if not quote or doc is None or quote not in doc.text:
            raise GenerationError(f"{item.id}: quote not found verbatim in its note")
        forbid = TEMPLATE_QUOTE_FORBID.get(item.template_id or "")
        if forbid and (hit := re.search(forbid, quote, re.I)):
            raise GenerationError(f"{item.id}: {item.template_id}'s quote says more than its "
                                  f"pattern: {hit.group(0)!r}")  # fmt: skip
        start = doc.text.rindex(quote)  # the last occurrence, as the labeling guide prefers
        span = doc.span(start, start + len(quote))
        if item.min_weeks is not None and (stated := _weeks_stated(quote)) < item.min_weeks:
            raise GenerationError(f"{item.id}: the claim states {stated} weeks, not "
                                  f">= {item.min_weeks}")  # fmt: skip
        planted.append(Planted(item.concept, item.id, item.role, item.injection,
                               item.template_id, doc.document_id, span.start_char,
                               span.end_char, span.quote))  # fmt: skip
    quotes = [p.quote for p in planted]
    weeks = (rec.facts.requested_on - rec.facts.onset).days // 7
    patterns = [_words(tpl.BY_ID[i.template_id].pattern) for i in plan.items
                if i.template_id and i.concept != "ORD"]  # fmt: skip
    for kind, doc in by_type.items():
        if hit := re.search(COPIED, doc.text, re.I):
            raise GenerationError(f"the {kind} note copies the prompt: {hit.group(0)!r}")
        words = " ".join(_words(doc.text))
        for pw in patterns:
            if len(pw) >= 5 and " ".join(pw) in words:
                raise GenerationError(f"the {kind} note copies a template's wording: "
                                      f"{' '.join(pw)!r}")  # fmt: skip
        if hit := re.search(BLANKET_ROS, doc.text, re.I):
            raise GenerationError(f"the {kind} note has a blanket ROS: {hit.group(0)!r}")
        if weeks <= 12 and (hit := re.search(CHRONIC, doc.text, re.I)):
            raise GenerationError(f"the {kind} note calls a {weeks}-week episode "
                                  f"{hit.group(0)!r}")  # fmt: skip
    for concept in plan.silent:  # only the concept's own planted quotes are exempt
        own = [p.quote for p in planted if p.concept == concept]
        for kind, doc in by_type.items():
            hit = re.search(CUES[concept], _sentences_without(doc.text, own), re.I)
            if hit:
                raise GenerationError(f"{concept} planned silent but the {kind} note says "
                                      f"{hit.group(0)!r}")  # fmt: skip
    flags = set(rec.facts.red_flags)
    cons_own = [p.quote for p in planted if p.concept == "CONS"]
    for kind, doc in by_type.items():
        rest = _sentences_without(doc.text, quotes)
        for name, pattern, own_flags in CROSS_FAMILY:
            if flags & set(own_flags):
                continue
            if hit := re.search(pattern, rest, re.I):
                raise GenerationError(f"the {kind} note writes a background fact as a "
                                      f"template would ({name}): {hit.group(0)!r}")  # fmt: skip
        opposite = OPPOSITE.get(plan.status.get("CONS", ""))
        if opposite and (hit := re.search(opposite, _sentences_without(doc.text, cons_own),
                                          re.I)):  # fmt: skip
            raise GenerationError(f"the {kind} note argues against the planned conservative-"
                                  f"care status: {hit.group(0)!r}")  # fmt: skip
    if plan.buried and len(re.findall(r"carried forward", by_type["visit"].text, re.I)) < 3:
        raise GenerationError("copy-forward blocks missing from the visit note")
    for kind, d in dates.items():
        if str(next(n for n in obj["notes"] if n.get("type") == kind).get("date")) != str(d):
            raise GenerationError(f"{kind} note dated wrongly")
    if plan.status.get("RF") == "NOT_MET" and not rec.facts.red_flags:
        # The normal neuro exam sentence refutes a neurological red flag too (Phase 1 review).
        for p in [p for p in planted if p.concept == "EXAM"]:
            if re.search(r"normal|intact", p.quote, re.I) and re.search(
                    r"strength|sensation|reflex|neuro", p.quote, re.I):  # fmt: skip
                planted.append(replace(p, concept="RF", item=p.item + "-rf", role="REFUTING"))
    return [by_type[k] for k in plan.notes], planted


def order_document(case_id: str, rec: tpl.Record, variant: str) -> tuple[Document, str]:
    """The imaging order, written deterministically; returns it and its signature line."""
    f = rec.facts
    indication = "sciatica" if f.radicular else "low back pain"
    d = f.requested_on
    wordings = {  # varied, so no one string marks the near-miss (Phase 1 review)
        "NM-ORD-01": (f"Order entered {d}; signature pending.",
                      f"Pending physician signature (order created {d}).",
                      f"Order placed {d}, not yet signed.",
                      f"Awaiting signature; entered {d}."),
        "NM-ORD-02": ("Signed by the ordering physician; date not recorded.",
                      "Electronically signed; no date on the order.",
                      "Signature on file, undated.",
                      "Signed (date missing)."),
        "signed": (f"Signed and dated {d} by the ordering physician.",
                   f"Electronically signed by the ordering physician on {d}.",
                   f"Ordering physician signature: {d}."),
    }[variant]  # fmt: skip
    choice = int(hashlib.sha256(f"{case_id}:order".encode()).hexdigest(), 16) % len(wordings)
    sig = wordings[choice]
    text = canonical_text(f"Imaging order\nStudy: MRI lumbar spine without contrast.\n"
                          f"Indication: {indication}.\n{sig}\n")  # fmt: skip
    doc = Document.build(kind="note", owner_id=f"{case_id}-order", text=text,
                         source="imaging_order", case_id=case_id)  # fmt: skip
    return doc, sig


def _record_line(docs: list[Document], startswith: str) -> tuple[Document, int, int]:
    for d in docs:
        first = d.text.split("\n", 1)[0]
        if first.startswith(startswith):
            return d, 0, len(first)
    raise GenerationError(f"no rendered line starting {startswith!r}")


def record_spans(plan: inj.CasePlan, rec: tpl.Record, record_docs: list[Document],
                 order_doc: Document, order_sig: str) -> list[Planted]:  # fmt: skip
    """Spans the plan cites from the rendered record and the order (no model involved)."""
    out = []
    f = rec.facts
    for item in plan.items:
        if item.note == "order":
            start = order_doc.text.index(order_sig)
            d, s, e = order_doc, start, start + len(order_sig)
        elif item.note == "record" and item.concept == "CONS":
            d, s, e = _record_line(record_docs, f"PT for {f.pt_course.reason.lower()}:")
        elif item.note == "record" and item.concept == "RF":
            d, s, e = _record_line(record_docs, f"Condition: {item.instruction}")
        elif item.note == "record" and item.concept == "TX":
            code = (render.m.SURGERY_REFERRAL if f.treatment == "surgery"
                    else render.m.INJECTION_REFERRAL)  # fmt: skip
            d, s, e = _record_line(record_docs, f"Procedure: {code['display']}")
        else:
            continue
        span = d.span(s, e)
        out.append(
            Planted(
                item.concept,
                item.id,
                item.role,
                item.injection,
                item.template_id,
                d.document_id,
                span.start_char,
                span.end_char,
                span.quote,
            )
        )
    return out


@dataclass
class GeneratedCase:
    case: object  # PARequest
    record: dict  # the generation record


def red_flag_displays(resources: list[dict], facts: cohort.PatientFacts) -> list[str]:
    """The record's red-flag conditions as written in it: histories by the request date,
    presenting findings within the episode."""
    if not facts.red_flags:
        return []
    out = set()
    for r in resources:
        if r["resourceType"] != "Condition":
            continue
        code, when = r["code"]["coding"][0]["code"], render._when(r)
        history = code in cohort.HISTORY_FLAGS and when <= facts.requested_on
        presenting = code in cohort.PRESENTING_FLAGS and facts.onset <= when <= facts.requested_on
        if history or presenting:
            out.add(r["code"]["coding"][0]["display"])
    return sorted(out)


def generate_case(a: splits.Assignment, resources: list[dict], facts: cohort.PatientFacts,
                  hard: dict, *, client=None) -> GeneratedCase:  # fmt: skip
    rec = tpl.record(facts, resources)
    plan = inj.plan_case(a, rec, hard, red_flag_displays(resources, facts), SEED)
    record_docs = render.render_case(resources, a.case_id, facts.requested_on)
    order_doc, order_sig = order_document(a.case_id, rec, plan.order_variant)
    messages = build_messages(plan, rec, record_docs)
    gen = client or llm_generate
    seed = int(a.case_id[4:], 16) % (2**31)
    last_error = None
    rejected: list[str] = []  # why each earlier attempt was refused, for the record
    for attempt in range(MAX_ATTEMPTS):
        r = gen(messages, role="generator", prompt_version=PROMPT_VERSION, sample_index=attempt,
                temperature=TEMPERATURE, max_tokens=MAX_TOKENS, seed=seed,
                response_format={"type": "json_object"},
                document_hashes=[d.sha256 for d in record_docs], allow_paid=True)  # fmt: skip
        try:
            notes, planted = realize(plan, rec, record_docs, r.text, a.case_id)
            break
        except GenerationError as e:
            last_error = e
            rejected.append(str(e))
    else:
        raise GenerationError(f"{a.case_id}: rejected after {MAX_ATTEMPTS} attempts: "
                              f"{last_error}")  # fmt: skip
    planted += record_spans(plan, rec, record_docs, order_doc, order_sig)
    documents = record_docs + notes + [order_doc]
    for p in planted:  # stage 1, on every planted span, before anything is written
        doc = next(d for d in documents if d.document_id == p.document_id)
        if check_span(doc.span(p.start_char, p.end_char), documents) is not None:
            raise GenerationError(f"{a.case_id}: planted span fails stage 1")
    generator = {
        "model": models.ROLES["generator"],
        "prompt_version": PROMPT_VERSION,
        "seed": str(seed),
        "renderer_version": render.RENDERER_VERSION,
    }
    case = case_io.build_case(a, facts, documents, generator)
    gen_record = {
        "case_id": a.case_id, "partition": a.partition, "pool": a.pool,
        "generator": generator, "model_served": getattr(r, "model_served", None),
        "hard": plan.hard, "near_miss": plan.near_miss, "status": plan.status,
        "silent": plan.silent, "style_silent": plan.style_silent,
        "rejected_attempts": rejected, "generated_on": date.today().isoformat(),
        "notes": [d.document_id for d in notes],
        "planted": [asdict(p) for p in planted],
        "facts": {"branch": facts.branch, "red_flags": facts.red_flags,
                  "care_bucket": facts.care_bucket, "response": facts.response,
                  "treatment": facts.treatment, "order_during_care": facts.order_during_care},
    }  # fmt: skip
    return GeneratedCase(case, gen_record)


def generate_partition(slots, spares, limit, *, kept=(), client=None, log=print):
    """The first `limit` slots of a partition, in order. A slot whose generation is rejected
    is filled by the partition's next unused spare, which takes the slot's pool; the record
    says which slot it replaces (docs/specs/cases-splits.md, "Spares").

    `slots` and `spares` are (Assignment, resources, facts) in assignment order. The plan
    covers both, so a spare's injections are planned before anyone reads a case.

    `kept` are generation records already written for this partition. A slot one of them
    fills (as itself or as the spare that replaced it) is kept, not generated again, and
    the spares they used are spent. Returns the new cases and the new records only.
    """
    # Rates and minimums are planned over every slot of the partition, never the spares and
    # never just this batch: a batch is a prefix of one fixed plan (re-review 1).
    hard = inj.plan_partition([(x, tpl.record(f, res)) for x, res, f in slots], SEED)
    filled = {r.get("replaces") or r["case_id"]: r for r in kept}
    spent = {r["case_id"] for r in kept}
    stray = sorted(set(filled) - {x.case_id for x, _, _ in slots})
    if stray:
        raise inj.PlanError(f"kept records fill no slot of this partition: {stray[:3]}")
    queue = [s for s in spares if s[0].case_id not in spent]
    done, records, kept_here = [], [], []
    for x, res, f in slots[:limit]:
        if x.case_id in filled:
            kept_here.append(filled[x.case_id])
            continue
        x_facts = f
        candidates = [(x, res, f, None)]
        while True:
            a, ares, af, replaces = candidates[-1]
            try:
                g = generate_case(a, ares, af, hard[a.case_id], client=client)
            except (GenerationError, LLMError) as e:
                log(f"REJECTED {a.case_id}: {e}")
                if not queue:
                    raise inj.PlanError(f"{x.case_id} rejected and no spare left: the "
                                        f"partition can't be completed") from e  # fmt: skip
                # Prefer a spare of the slot's red-flag branch, so its plan carries over intact.
                same = [i for i, (_, _, qf) in enumerate(queue) if bool(qf.red_flags) ==
                        bool(x_facts.red_flags)]  # fmt: skip
                s, sres, sf = queue.pop(same[0] if same else 0)
                spare = dataclasses.replace(s, pool=x.pool)
                hard[spare.case_id] = inj.inherit_plan(hard[x.case_id], spare,
                                                       tpl.record(sf, sres))  # fmt: skip
                candidates.append((spare, sres, sf, x.case_id))
                continue
            if replaces:
                g.record["replaces"] = replaces
            done.append(g.case)
            records.append(g.record)
            log(
                f"ok {a.case_id} {a.pool:<6} hard={g.record['hard']} "
                f"status={g.record['status']}{f' (replaces {replaces})' if replaces else ''}"
            )
            break
    if limit >= len(slots):  # the whole partition: the slice minimums must hold as shipped
        inj.check_minimums(slots[0][0].partition, kept_here + records)
    return done, records


def record_path(partition: str) -> Path:
    """Where a partition's generation records go. The holdout's sit inside the guarded holdout
    directory, beside its cases, because they hold its planned statuses (D-029)."""
    if partition == "holdout":
        return config.CASES_HOLDOUT_DIR / "generation.jsonl"
    return GEN_RECORD_DIR / f"{partition}.jsonl"


def read_records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def write_records(path: Path, records: list[dict]) -> None:
    """Merge records into the file by case ID, sorted for stable diffs."""
    existing = {r["case_id"]: json.dumps(r, sort_keys=True) for r in read_records(path)}
    for r in records:
        existing[r["case_id"]] = json.dumps(r, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(existing[k] + "\n" for k in sorted(existing)), encoding="utf-8",
                    newline="\n")  # fmt: skip


def refuse_holdout_in_agent(environ=os.environ) -> None:
    """Holdout generation is run by a person in their own terminal, never inside a Claude Code
    session (D-008, D-029). Claude Code sets CLAUDECODE in every command it runs."""
    if environ.get("CLAUDECODE"):
        raise SystemExit("holdout generation runs outside Claude Code: open your own terminal")


class CountsOnly:
    """The holdout run's log: progress counts, never a case ID, status, plan or note text. The
    person running it later labels holdout gold cases blind (labeling guide §2; D-029)."""

    def __init__(self, total: int, out=print):
        self.total, self.out, self.ok, self.rejected = total, out, 0, 0

    def __call__(self, msg: str) -> None:
        if msg.startswith("REJECTED"):
            self.rejected += 1
        else:
            self.ok += 1
        self.out(f"{self.ok}/{self.total} new cases, {self.rejected} slots refilled by spares")


def holdout_stop_message(err: Exception) -> str:
    """Why a holdout run stopped, without note text. Planning and spending errors carry only
    counts and opaque IDs; anything else is named by its type alone."""
    detail = f": {err}" if isinstance(err, inj.PlanError | LLMError) else ""
    return (f"holdout run stopped ({type(err).__name__}){detail}. Nothing was written; rerun "
            f"the same command to continue from the cache.")  # fmt: skip


def check_kept(kept: list[dict], case_ids: set[str]) -> None:
    """Every kept record has its case on disk, or a rerun would leave a hole (resume)."""
    missing = sorted(r["case_id"] for r in kept if r["case_id"] not in case_ids)
    if missing:
        raise SystemExit(f"generation records without a case file entry: {missing[:3]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--partition", required=True, choices=splits.PARTITIONS)
    ap.add_argument("--limit", type=int, required=True)
    ap.add_argument("--yes", action="store_true", help="allow more than 5 cases")
    a = ap.parse_args()
    if a.partition == "holdout":
        refuse_holdout_in_agent()
    if a.limit > 5 and not a.yes:
        raise SystemExit("more than 5 cases needs --yes (each is a paid call)")
    holdout = a.partition == "holdout"
    cases_path = case_io.holdout_path() if holdout else case_io.dev_path(a.partition)
    rec_path = record_path(a.partition)
    kept = read_records(rec_path)
    on_disk = {c.case_id for c in case_io.read_cases(cases_path)} if cases_path.exists() else set()
    check_kept(kept, on_disk)
    rows = {json.loads(line)["patient_id"]: json.loads(line) for line in
            (COHORT_DIR / "facts.jsonl").read_text(encoding="utf-8").splitlines()}  # fmt: skip

    def loaded(pools):
        out = []
        for x in sorted((x for x in splits.load() if x.partition == a.partition
                         and x.pool in pools), key=lambda x: x.order):  # fmt: skip
            res = cohort.load(COHORT_DIR / rows[x.patient_id]["bundle"])
            out.append((x, res, cohort.facts(res)))
        return out

    slots, spares = loaded(("gold", "silver")), loaded(("spare",))
    if not holdout:
        done, records = generate_partition(slots, spares, a.limit, kept=kept)
    else:
        log = CountsOnly(max(min(a.limit, len(slots)) - len(kept), 0))
        try:
            done, records = generate_partition(slots, spares, a.limit, kept=kept, log=log)
        except Exception as err:  # never the chained GenerationError: it quotes note text
            raise SystemExit(holdout_stop_message(err)) from None
    if holdout:
        case_io.write_holdout_cases(done)
    else:
        case_io.write_dev_cases(a.partition, done)
    write_records(rec_path, records)
    retries = sum(len(r["rejected_attempts"]) for r in records)
    print(f"{len(done)} new cases ({len(kept)} kept, {retries} retried attempts); records in "
          f"{rec_path.relative_to(config.REPO_ROOT)}")  # fmt: skip


if __name__ == "__main__":
    main()
