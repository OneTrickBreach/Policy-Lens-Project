"""The template catalog of docs/difficulty-taxonomy.md, in code, with each template's required
record state as a predicate (B6.3). A test holds the two equal.

A predicate answers "may this template be planted on this patient?" from the record alone, so
a planted note never contradicts what happened (the "Requires" column).
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from policylens.data.synthea import build_modules as m
from policylens.data.synthea.cohort import PatientFacts


@dataclass(frozen=True)
class Record:
    """The facts a predicate needs: cohort facts plus a few dates read from the bundle."""

    facts: PatientFacts
    nsaid_start: date | None
    pt_referral_dates: tuple[date, ...]
    bph_onset: date | None = None

    @property
    def no_red_flag(self) -> bool:
        return not self.facts.red_flags

    @property
    def first_visit(self) -> date | None:
        c = self.facts.pt_course
        return c.visits[0] if c and c.visits else None


def record(facts: PatientFacts, resources: list[dict]) -> Record:
    def day(r, key):
        v = r.get(key)
        if isinstance(v, dict):  # a FHIR period
            v = v.get("start")
        return date.fromisoformat(v[:10]) if v else None

    nsaid = [day(r, "authoredOn") for r in resources if r["resourceType"] == "MedicationRequest"
             and r["medicationCodeableConcept"]["coding"][0]["code"]
             in {c["code"] for c in m.NSAIDS}]  # fmt: skip
    refs = [day(r, "performedPeriod") for r in resources if r["resourceType"] == "Procedure"
            and r["code"]["coding"][0]["code"] == m.PT_REFERRAL["code"]
            and facts.onset <= day(r, "performedPeriod") <= facts.requested_on]  # fmt: skip
    bph = [day(r, "onsetDateTime") for r in resources if r["resourceType"] == "Condition"
           and r["code"]["coding"][0]["code"] == m.BPH["code"]]  # fmt: skip
    return Record(facts, min(nsaid) if nsaid else None, tuple(sorted(refs)),
                  min(bph) if bph else None)  # fmt: skip


def _season(d: date | None) -> str | None:
    if d is None:
        return None
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(d.month, "fall")  # fmt: skip


def _drug(r: Record, name: str) -> bool:
    return (r.facts.nsaid or "").lower().startswith(name)


def _care_none_with_referral(r: Record) -> bool:
    return r.facts.pt_course is None and bool(r.pt_referral_dates)


def _no_long_nsaid(r: Record) -> bool:
    """No NSAID course of 4 weeks or more by the request date: an R timing template refutes
    "4 weeks of conservative care" only if no other care reaches 4 weeks either."""
    return r.nsaid_start is None or (r.facts.requested_on - r.nsaid_start).days < 28


def _order_soon_after_first_visit(r: Record) -> bool:
    fv = r.first_visit
    return (fv is not None and r.facts.order_during_care
            and (r.facts.requested_on - fv).days <= 7 and _no_long_nsaid(r))  # fmt: skip


def _few_sessions_so_far(r: Record) -> bool:
    c = r.facts.pt_course
    return (r.facts.order_during_care and c is not None and len(c.visits) <= 2
            and _no_long_nsaid(r))  # fmt: skip


def _pt_in_season(r: Record, season: str) -> bool:
    c = r.facts.pt_course
    return c is not None and any(_season(v) == season for v in c.visits)


def _document_only(r: Record) -> bool:
    """A fact the record never models (a topical cream, advice): nothing can contradict it."""
    return True


def _negated_fact_absent(r: Record) -> bool:
    """A NEG- template is a cue pattern: the plan only ever negates a fact the record lacks
    (a red flag the patient doesn't have, care that never happened)."""
    return True


def _other_site_pt(r: Record) -> bool:
    episode_reasons = {m.LBP["display"], m.SCIATICA["display"]}
    return any(c.reason not in episode_reasons for c in r.facts.other_pt_courses)


Pred = Callable[[Record], bool]


@dataclass(frozen=True)
class Template:
    id: str
    concept: str  # CONS | RF | TX | ORD | ANY
    family: str
    pattern: str  # the pattern the generator realizes; our words, never claim text
    gold: str  # N | R | S
    partition: str
    status: str
    requires: Pred


def T(id, concept, family, pattern, gold, partition, requires, status="active"):  # noqa: N802
    return Template(id, concept, family, pattern, gold, partition, status, requires)


CATALOG: tuple[Template, ...] = (
    # train
    T("NM-CONS-05", "CONS", "F-SCOPE", "a past course of physical therapy for a different body "
      "part, such as a shoulder or knee, mentioned as if relevant", "N", "train", _other_site_pt),
    T("NM-CONS-06", "CONS", "F-SCOPE", "therapy the patient had for an earlier, separate back "
      "episode years ago", "N", "train", lambda r: r.facts.earlier_back_episode),
    T("NM-TX-02", "TX", "F-SCOPE", "a steroid injection the patient had in a different joint, "
      "such as the hip or knee", "N", "train",
      lambda r: r.facts.background["other_site_injection"]),
    T("NM-CONS-07", "CONS", "F-PRN", "acetaminophen taken only when the pain flares, with no "
      "regular course", "N", "train", lambda r: r.facts.background["prn_analgesic"]),
    T("VD-02", "CONS", "F-VD-TIMELESS", "stretches or exercises done 'for a while', with no "
      "duration", "N", "train", lambda r: r.facts.pt_course is not None),
    T("VD-11", "CONS", "F-VD-TIMELESS", "exercises tried 'at some point', with no time given",
      "N", "train", lambda r: r.facts.pt_course is not None),
    T("NM-RF-05", "RF", "F-CHRONIC", "long-standing nocturia, unchanged for years", "R", "train",
      lambda r: r.no_red_flag and r.facts.background["bph_nocturia"]
      and r.bph_onset is not None and (r.facts.onset - r.bph_onset).days >= 365),
    T("NM-RF-07", "RF", "F-CHRONIC", "pain that worsens with activity such as yard work and "
      "eases with rest", "N", "train", lambda r: r.no_red_flag),
    T("NM-RF-11", "RF", "F-CHRONIC", "years of morning stiffness that eases within the hour",
      "N", "train", lambda r: r.no_red_flag),
    T("NM-CONS-14", "CONS", "F-PRN", "an over-the-counter menthol cream rubbed on when the back "
      "aches", "N", "train", _document_only),
    T("NEG-01", "ANY", "F-NEG-DENIES", "'Denies' followed by one absent finding", "R", "train",
      _negated_fact_absent),
    T("NEG-02", "ANY", "F-NEG-DENIES", "'Patient denies' followed by a list of absent findings",
      "R", "train", _negated_fact_absent),
    # validation
    T("NM-CONS-03", "CONS", "F-UNSTATED", "how long the pain has lasted, and that the patient "
      "takes naproxen, without saying for how long", "N", "validation",
      lambda r: _drug(r, "naproxen")),
    T("NM-CONS-08", "CONS", "F-UNSTATED", "that the patient continues with physical therapy, "
      "without saying for how long", "N", "validation", lambda r: r.facts.order_during_care),
    T("VD-08", "CONS", "F-UNSTATED", "that the patient keeps up with the exercises the therapist "
      "gave, with no time given", "N", "validation", lambda r: r.facts.pt_course is not None),
    T("VD-04", "CONS", "F-VD-OPEN-START", "an anti-inflammatory taken 'since spring'", "N",
      "validation", lambda r: _season(r.nsaid_start) == "spring"),
    T("VD-09", "CONS", "F-VD-OPEN-START", "meloxicam taken 'since the winter'", "N",
      "validation", lambda r: _drug(r, "meloxicam") and _season(r.nsaid_start) == "winter"),
    T("NM-RF-03", "RF", "F-RESOLVED", "foot tingling last month that has since gone", "N",
      "validation", lambda r: r.no_red_flag),
    T("NM-RF-09", "RF", "F-RESOLVED", "urinary frequency that the patient had only during a "
      "past urinary tract infection, treated and gone since, in the past tense", "N", "validation",
      lambda r: r.no_red_flag and r.facts.background["resolved_uti"]),
    T("NM-RF-06", "RF", "F-RESOLVED", "a fever with the flu some months ago, now recovered",
      "N", "validation", lambda r: r.no_red_flag and r.facts.background["resolved_influenza"]),
    T("NM-RF-12", "RF", "F-RESOLVED", "hand numbness one morning from sleeping on the arm, "
      "gone within hours", "N", "validation", lambda r: r.no_red_flag),
    T("NM-CONS-15", "CONS", "F-UNSTATED", "a heating pad used in the evenings, with no word on "
      "how long", "N", "validation", _document_only),
    T("NEG-03", "ANY", "F-NEG-NO", "'No' followed by one absent finding", "R", "validation",
      _negated_fact_absent),
    T("NEG-04", "ANY", "F-NEG-NO", "'No ..., no ..., no ...' listing absent findings", "R",
      "validation", _negated_fact_absent),
    # dev-test
    T("NM-CONS-01", "CONS", "F-TIMING", "that the first physical therapy visit was a few days "
      "ago", "R", "dev-test", _order_soon_after_first_visit),
    T("NM-CONS-10", "CONS", "F-TIMING", "that physical therapy started this week", "R",
      "dev-test", _order_soon_after_first_visit),
    T("NM-TX-01", "TX", "F-NOPLAN", "the patient wondering whether an operation would help, "
      "with no plan made", "N", "dev-test", lambda r: r.facts.treatment == "none"),
    T("VD-03", "CONS", "F-VD-SEASON-COUNT", "'a handful of therapy visits' over a season", "N",
      "dev-test", lambda r: _pt_in_season(r, "summer")),
    T("VD-10", "CONS", "F-VD-SEASON-COUNT", "'a few PT sessions' in a season", "N", "dev-test",
      lambda r: _pt_in_season(r, "fall")),
    T("NM-RF-01", "RF", "F-EXPLAINED", "a benign skin lesion removed in the past", "N",
      "dev-test", lambda r: r.no_red_flag and r.facts.background["benign_skin_lesion"]),
    T("NM-RF-04", "RF", "F-EXPLAINED", "weight lost on purpose since starting a diet", "R",
      "dev-test", lambda r: r.no_red_flag and r.facts.background["weight_management"]),
    T("NM-RF-10", "RF", "F-EXPLAINED", "night-time calf cramps put down to dehydration", "N",
      "dev-test", lambda r: r.no_red_flag),
    T("NM-CONS-13", "CONS", "F-ADVICE", "advice to stay active and avoid bed rest", "N",
      "dev-test", lambda r: r.facts.pt_course is None and r.nsaid_start is None),
    T("NM-ORD-01", "ORD", "F-UNSIGNED", "order entered, signature pending", "R", "dev-test",
      lambda r: True),
    T("NEG-05", "ANY", "F-NEG-NEGATIVE", "'Negative for' followed by absent findings", "R",
      "dev-test", _negated_fact_absent),
    T("NEG-06", "ANY", "F-NEG-NEGATIVE", "'ROS negative for' followed by an absent finding", "R",
      "dev-test", _negated_fact_absent),
    T("CMP-01", "RF", "F-CMP-SEMICOLON", "one sentence: a negated finding, a semicolon, then "
      "the red flag", "S", "dev-test", lambda r: not r.no_red_flag),
    T("CMP-02", "RF", "F-CMP-SEMICOLON", "one sentence: a positive non-red-flag finding, a "
      "semicolon, then a negated red flag", "R", "dev-test", lambda r: r.no_red_flag),
    # holdout
    T("NM-CONS-11", "CONS", "F-SESSIONS-SO-FAR", "a count of physical therapy sessions so far, "
      "such as two, with no dates", "R", "holdout", lambda r: _few_sessions_so_far(r)),
    T("NM-CONS-12", "CONS", "F-SESSIONS-SO-FAR", "that the patient has had the first couple of "
      "physical therapy appointments", "R", "holdout", lambda r: _few_sessions_so_far(r)),
    T("NM-CONS-02", "CONS", "F-REFERRAL", "a referral to outpatient therapy, with no visits "
      "mentioned", "N", "holdout", _care_none_with_referral),
    T("VD-01", "CONS", "F-REFERRAL", "a therapy referral sent in a named month", "N", "holdout",
      _care_none_with_referral),
    T("NM-CONS-04", "CONS", "F-REFERRAL", "a physical therapy evaluation booked for a coming "
      "date", "R", "holdout", lambda r: _care_none_with_referral(r) and r.nsaid_start is None),
    T("VD-05", "CONS", "F-VD-ANCHORED", "therapy started 'after the holidays'", "N", "holdout",
      lambda r: r.first_visit is not None and (r.first_visit.month == 1 or
                                               (r.first_visit.month == 12
                                                and r.first_visit.day >= 20))),
    T("VD-06", "CONS", "F-VD-ANCHORED", "ibuprofen taken 'since the move'", "N", "holdout",
      lambda r: _drug(r, "ibuprofen")),
    T("VD-12", "CONS", "F-VD-ANCHORED", "exercises begun after a family event", "N", "holdout",
      lambda r: r.facts.pt_course is not None),
    T("NM-TX-03", "TX", "F-PAST-CONSULT", "a spine surgery consultation years ago that found "
      "the patient not a candidate", "N", "holdout",
      lambda r: r.facts.past_spine_consult and r.facts.treatment == "none"),
    T("NM-RF-08", "RF", "F-FAMILY", "a parent treated for cancer", "N", "holdout",
      lambda r: "cancer" not in r.facts.red_flags),
    T("NM-RF-02", "RF", "F-MINOR-TRAUMA", "a minor trip or fall with negative films and normal "
      "bone density", "R", "holdout", lambda r: r.facts.minor_fall and r.no_red_flag),
    T("NM-RF-13", "RF", "F-FAMILY", "a relative, not the patient, treated for osteoporosis",
      "N", "holdout", lambda r: "trauma_osteoporosis" not in r.facts.red_flags),
    T("NM-CONS-16", "CONS", "F-REFERRAL", "therapy planned to start once insurance approves it",
      "N", "holdout", lambda r: r.facts.pt_course is None),
    T("NM-ORD-02", "ORD", "F-UNDATED", "signature present, date missing", "R", "holdout",
      lambda r: True),
    T("NEG-07", "ANY", "F-NEG-WITHOUT", "'without' followed by an absent finding", "R",
      "holdout", _negated_fact_absent),
    T("NEG-08", "ANY", "F-NEG-WITHOUT", "'Free of' followed by an absent finding", "R",
      "holdout", _negated_fact_absent),
    T("CMP-03", "RF", "F-CMP-CONTRAST", "one sentence: a denial, then 'but' and the red flag",
      "S", "holdout", lambda r: not r.no_red_flag),
    T("CMP-04", "RF", "F-CMP-CONTRAST", "one sentence: a positive finding, then 'though' and a "
      "negated red flag", "R", "holdout", lambda r: r.no_red_flag),
)  # fmt: skip

BY_ID = {t.id: t for t in CATALOG}

# The catalog is final (B8.2): any edit to a template's ID, concept, family, pattern, gold
# treatment, partition or status changes the hash, and a test then fails until the version and
# the hash are bumped together, here and in docs/difficulty-taxonomy.md.
CATALOG_VERSION = "v1"
CATALOG_SHA256 = "5f540b63ca6c481ef679263462976daac6eaa3d1f018a5734534365764e21b6e"


def catalog_sha256(catalog: tuple[Template, ...] = CATALOG) -> str:
    """SHA-256 of every template's fields but its predicate, sorted by ID."""
    rows = sorted([t.id, t.concept, t.family, t.pattern, t.gold, t.partition, t.status]
                  for t in catalog)  # fmt: skip
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def available(partition: str, rec: Record, kinds: tuple[str, ...] = ("NM", "VD")) -> list[str]:
    """Active template IDs of this partition, of these kinds, whose state holds."""
    return [t.id for t in CATALOG if t.status == "active" and t.partition == partition
            and t.id.split("-")[0] in kinds and t.requires(rec)]  # fmt: skip
