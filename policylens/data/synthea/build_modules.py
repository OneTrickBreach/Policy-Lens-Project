"""Build the Synthea Generic Module Framework (GMF) JSON for the LBP cohort (B6.1).

`lbp_mri.json` is the episode: an optional red-flag history, an optional prior lumbar MRI, the
LBP onset, conservative care and the MRI order. `lbp_background.json` runs alongside it and
emits the background facts the near-miss templates need. Both are written next to this file
and committed; `tests/data/test_synthea_modules.py` checks they match this builder.

The design and every rate are in docs/specs/synthea-lbp-module.md. The codes, and the
terminology server they were checked against, are listed in README.md here.

    uv run python -m policylens.data.synthea.build_modules
"""

import json
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

ONSET_START = date(2025, 10, 23)  # LCD L34220 v40 effective date: every episode falls under it
HISTORY_START = date(2023, 4, 23)  # ONSET_START - 30 months
PRIOR_MRI_START = date(2023, 10, 23)  # ONSET_START - 24 months
BACKGROUND_END = date(2025, 9, 23)  # background facts finish a month before any onset

SNOMED, LOINC, RXNORM = "SNOMED-CT", "LOINC", "RxNorm"


def code(system: str, value: str, display: str) -> dict:
    return {"system": system, "code": value, "display": display}


# Episode
LBP = code(SNOMED, "279039007", "Low back pain")
SCIATICA = code(SNOMED, "23056005", "Sciatica")
ENC_SYMPTOM = code(SNOMED, "185345009", "Encounter for symptom")
ENC_FOLLOW_UP = code(SNOMED, "185389009", "Follow-up visit")
ENC_CONSULT = code(SNOMED, "185387006", "New patient consultation")
PAIN = code(LOINC, "72514-3", "Pain severity - 0-10 verbal numeric rating [Score] - Reported")
PT_REFERRAL = code(SNOMED, "308447003", "Referral to physiotherapist")
PT_CAREPLAN = code(SNOMED, "773513001", "Physiotherapy care plan")
PT_VISIT = code(SNOMED, "91251008", "Physical therapy procedure")
HOME_EXERCISE = code(SNOMED, "229075007", "Home exercise program")
NSAIDS = (
    code(RXNORM, "197806", "ibuprofen 600 MG Oral Tablet"),
    code(RXNORM, "198014", "naproxen 500 MG Oral Tablet"),
    code(RXNORM, "311486", "meloxicam 7.5 MG Oral Tablet"),
)
SURGERY_REFERRAL = code(SNOMED, "763251001", "Referral to spinal surgeon")
INJECTION_REFERRAL = code(SNOMED, "183868005", "Referral to back pain clinic")
MRI_ORDER = code(SNOMED, "183832000", "Referral for magnetic resonance imaging")
PRIOR_MRI = code(SNOMED, "241648005", "MRI of lumbar spine")

# Red flags
CANCER_HISTORY = code(SNOMED, "266987004", "H/O: malignant neoplasm")
OSTEOPOROSIS = code(SNOMED, "64859006", "Osteoporosis")
FALL = code(SNOMED, "1912002", "Fall")
LEG_WEAKNESS = code(SNOMED, "1137412000", "Weakness of muscle of lower limb")
SADDLE_NUMBNESS = code(SNOMED, "449813001", "Numbness of saddle area")
URINE_RETENTION = code(SNOMED, "267064002", "Retention of urine")
FEVER = code(SNOMED, "386661006", "Fever")
IV_DRUG_USE = code(SNOMED, "228388006", "Intravenous drug user")
IMMUNOSUPPRESSION = code(SNOMED, "38013005", "Immunosuppression")
WEIGHT_LOSS = code(SNOMED, "422868009", "Unexplained weight loss")
NIGHT_PAIN = code(SNOMED, "36163009", "Night pain")

# Background
ACETAMINOPHEN = code(RXNORM, "313782", "acetaminophen 325 MG Oral Tablet")
SHOULDER_INJURY = code(SNOMED, "307731004", "Injury of tendon of the rotator cuff of shoulder")
KNEE_INJURY = code(SNOMED, "125601008", "Injury of knee")
KNEE_INJECTION = code(SNOMED, "301877006", "Injection of steroid into knee joint")
HIP_INJECTION = code(SNOMED, "428906001", "Injection of steroid into hip joint")
BPH = code(SNOMED, "266569009", "Benign prostatic hyperplasia")
NOCTURIA = code(SNOMED, "139394000", "Nocturia")
UTI = code(SNOMED, "68566005", "Urinary tract infectious disease")
SKIN_LESION = code(SNOMED, "92384009", "Benign neoplasm of skin")
SKIN_EXCISION = code(SNOMED, "35646002", "Excision of lesion of skin")
WEIGHT_MANAGEMENT = code(SNOMED, "718361005", "Weight management program")
INFLUENZA = code(SNOMED, "6142004", "Influenza")
SPINE_XRAY = code(SNOMED, "1290953004", "Plain X-ray of spine and pelvis")

RED_FLAG_TYPES = (("cancer", 0.30), ("neuro_deficit", 0.25), ("cauda_equina", 0.15),
                  ("infection", 0.10), ("trauma_osteoporosis", 0.10),
                  ("weight_loss_night", 0.10))  # fmt: skip
CARE_BUCKETS = (("none", 0.10), ("under_4", 0.25), ("w4_6", 0.25), ("w6_12", 0.40))
# PT visit counts per bucket. Gaps alternate 3 and 4 days, so n visits span about 3.5(n - 1)
# days, and the renderer's weeks are floor(span / 7) (spec, "Rendering").
PT_VISITS = {
    "under_4": (2, 4, 6),  # 3 to 18 days: 0 to 2 weeks
    "w4_6": (9, 11, 13),  # 28 to 42 days: 4 to 6 weeks
    "w6_12": (15, 19, 24),  # 49 to 81 days: 7 to 11 weeks
}
RESPONSES = (("no_response", 0.75), ("partial", 0.15), ("resolved_recurred", 0.10))
# Follow-up pain scores, against an onset score fixed at 7 (spec, "Response to care").
FOLLOW_UP_PAIN = {"no_response": (6, 7), "partial": (3, 4), "resolved_recurred": (6, 7)}
TREATMENT = (("surgery", 0.30), ("injection", 0.40), ("none", 0.30))
RED_FLAG_NSAID = 0.40  # red-flag patients given an NSAID at the onset visit


# --- state helpers -------------------------------------------------------------------------


def _date(d: date) -> dict:
    return {"year": d.year, "month": d.month, "day": d.day, "hour": 0, "minute": 0,
            "second": 0, "millisecond": 0}  # fmt: skip


def on_or_after(d: date) -> dict:
    return {"condition_type": "Date", "operator": ">=", "date": _date(d)}


def attr(name: str, value, op: str = "==") -> dict:
    return {"condition_type": "Attribute", "attribute": name, "operator": op, "value": value}


def is_nil(name: str) -> dict:
    return {"condition_type": "Attribute", "attribute": name, "operator": "is nil"}


def all_of(*conditions: dict) -> dict:
    return {"condition_type": "And", "conditions": list(conditions)}


def when(*pairs: tuple[dict | None, str]) -> dict:
    """A Simple state with a conditional transition; a None condition is the fallback."""
    rows = [{"condition": c, "transition": t} if c else {"transition": t} for c, t in pairs]
    return {"type": "Simple", "conditional_transition": rows}


def pick(*pairs: tuple[float, str]) -> dict:
    """A Simple state with a distributed transition; the probabilities must sum to 1."""
    assert abs(sum(p for p, _ in pairs) - 1) < 1e-9, pairs
    return {
        "type": "Simple",
        "distributed_transition": [{"distribution": p, "transition": t} for p, t in pairs],
    }


def pick_evenly(targets: list[str]) -> dict:
    n = len(targets)
    probs = [round(1 / n, 6)] * (n - 1)
    return pick(*zip([*probs, round(1 - sum(probs), 6)], targets, strict=True))


def guard(d: date, nxt: str) -> dict:
    return {"type": "Guard", "allow": on_or_after(d), "direct_transition": nxt}


def delay(low: float, high: float, unit: str, nxt: str) -> dict:
    return {"type": "Delay", "range": {"low": low, "high": high, "unit": unit},
            "direct_transition": nxt}  # fmt: skip


def exact_delay(quantity: int, unit: str, nxt: str) -> dict:
    return {"type": "Delay", "exact": {"quantity": quantity, "unit": unit},
            "direct_transition": nxt}  # fmt: skip


def encounter(c: dict, nxt: str, reason: str | None = None) -> dict:
    s = {"type": "Encounter", "encounter_class": "ambulatory", "telemedicine_possibility": "none",
         "codes": [c], "direct_transition": nxt}  # fmt: skip
    if reason:
        s["reason"] = reason
    return s


def end(nxt: str) -> dict:
    return {"type": "EncounterEnd", "direct_transition": nxt}


def onset(c: dict, target: str, nxt: str, attribute: str | None = None) -> dict:
    s = {"type": "ConditionOnset", "target_encounter": target, "codes": [c],
         "direct_transition": nxt}  # fmt: skip
    if attribute:
        s["assign_to_attribute"] = attribute
    return s


def condition_end(attribute: str, nxt: str) -> dict:
    return {"type": "ConditionEnd", "referenced_by_attribute": attribute, "direct_transition": nxt}


def procedure(c: dict, nxt: str, reason: str | None = None) -> dict:
    s = {"type": "Procedure", "codes": [c], "direct_transition": nxt}
    if reason:
        s["reason"] = reason
    return s


def pain(nxt: str, low: int, high: int | None = None) -> dict:
    s = {"type": "Observation", "category": "survey", "unit": "{score}", "codes": [PAIN],
         "direct_transition": nxt}  # fmt: skip
    s.update(
        {"exact": {"quantity": low}} if high is None else {"range": {"low": low, "high": high}}
    )
    return s


def set_attr(name: str, value, nxt: str) -> dict:
    return {"type": "SetAttribute", "attribute": name, "value": value, "direct_transition": nxt}


def medication(c: dict, nxt: str, attribute: str, reason: str | None = None,
               as_needed: bool = False) -> dict:  # fmt: skip
    s = {"type": "MedicationOrder", "codes": [c], "assign_to_attribute": attribute,
         "direct_transition": nxt}  # fmt: skip
    s["prescription"] = (
        {"as_needed": True}
        if as_needed
        else {"dosage": {"amount": 1, "frequency": 2, "period": 1, "unit": "days"}}
    )
    if reason:
        s["reason"] = reason
    return s


def careplan(c: dict, activities: list[dict], attribute: str, nxt: str,
             reason: str | None = None) -> dict:  # fmt: skip
    s = {"type": "CarePlanStart", "codes": [c], "activities": activities,
         "assign_to_attribute": attribute, "direct_transition": nxt}  # fmt: skip
    if reason:
        s["reason"] = reason
    return s


# --- the episode ---------------------------------------------------------------------------


def episode() -> dict:
    s: dict[str, dict] = {"Initial": {"type": "Initial", "direct_transition": "Wait_History"}}
    s["Wait_History"] = guard(HISTORY_START, "Choose_Branch")
    s["Choose_Branch"] = pick((0.20, "Branch_Red_Flag"), (0.80, "Branch_Uncomplicated"))
    s["Branch_Red_Flag"] = set_attr("lbp_branch", "red_flag", "Choose_Red_Flag")
    s["Branch_Uncomplicated"] = set_attr("lbp_branch", "uncomplicated", "Choose_Prior_MRI")
    s["Choose_Red_Flag"] = pick(*[(p, f"Red_Flag_{t}") for t, p in RED_FLAG_TYPES])
    for t, _ in RED_FLAG_TYPES:
        s[f"Red_Flag_{t}"] = set_attr("lbp_red_flag", t, "Choose_Prior_MRI")

    # The prior MRI comes first, so that it stays in [ONSET_START - 24, - 6] months and any
    # red-flag history after it still predates onset (spec, "Timing").
    s["Choose_Prior_MRI"] = pick((0.10, "Wait_Prior_MRI"), (0.90, "History_Delay"))
    s["Wait_Prior_MRI"] = guard(PRIOR_MRI_START, "Prior_MRI_Delay")
    s["Prior_MRI_Delay"] = delay(0, 18, "months", "Prior_MRI_Encounter")
    s["Prior_MRI_Encounter"] = encounter(ENC_SYMPTOM, "Prior_MRI")
    s["Prior_MRI"] = procedure(PRIOR_MRI, "Prior_MRI_End")
    s["Prior_MRI_End"] = end("History_Delay")
    s["History_Delay"] = delay(0, 4, "months", "Route_History")
    s["Route_History"] = when((attr("lbp_red_flag", "cancer"), "Cancer_Encounter"),
                              (attr("lbp_red_flag", "trauma_osteoporosis"), "Osteo_Encounter"),
                              (None, "Wait_Onset"))  # fmt: skip
    s["Cancer_Encounter"] = encounter(ENC_SYMPTOM, "Cancer_History")
    s["Cancer_History"] = onset(CANCER_HISTORY, "Cancer_Encounter", "History_End")
    s["Osteo_Encounter"] = encounter(ENC_SYMPTOM, "Osteoporosis")
    s["Osteoporosis"] = onset(OSTEOPOROSIS, "Osteo_Encounter", "History_End")
    s["History_End"] = end("Wait_Onset")

    s["Wait_Onset"] = guard(ONSET_START, "Onset_Spread")
    s["Onset_Spread"] = delay(0, 7, "months", "Onset_Encounter")
    s["Onset_Encounter"] = encounter(ENC_SYMPTOM, "Choose_Radicular")
    s["Choose_Radicular"] = pick((0.60, "Sciatica"), (0.40, "Low_Back_Pain"))
    s["Sciatica"] = onset(SCIATICA, "Onset_Encounter", "Onset_Pain", "lbp_condition")
    s["Low_Back_Pain"] = onset(LBP, "Onset_Encounter", "Onset_Pain", "lbp_condition")
    s["Onset_Pain"] = pain("Route_Presenting", 7)
    s["Route_Presenting"] = when(
        (attr("lbp_branch", "uncomplicated"), "Onset_End"),
        (attr("lbp_red_flag", "neuro_deficit"), "RF_Leg_Weakness"),
        (attr("lbp_red_flag", "cauda_equina"), "RF_Saddle"),
        (attr("lbp_red_flag", "infection"), "RF_Infection"),
        (attr("lbp_red_flag", "trauma_osteoporosis"), "RF_Fall"),
        (attr("lbp_red_flag", "weight_loss_night"), "RF_Weight"),
        (None, "RF_Maybe_NSAID"))  # cancer: the history is the flag  # fmt: skip
    s["RF_Leg_Weakness"] = onset(LEG_WEAKNESS, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_Saddle"] = onset(SADDLE_NUMBNESS, "Onset_Encounter", "RF_Retention")
    s["RF_Retention"] = onset(URINE_RETENTION, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_Infection"] = pick((0.4, "RF_Fever"), (0.3, "RF_IV_Drugs"), (0.3, "RF_Immuno"))
    s["RF_Fever"] = onset(FEVER, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_IV_Drugs"] = onset(IV_DRUG_USE, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_Immuno"] = onset(IMMUNOSUPPRESSION, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_Fall"] = onset(FALL, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_Weight"] = pick((0.5, "RF_Weight_Loss"), (0.5, "RF_Night_Pain"))
    s["RF_Weight_Loss"] = onset(WEIGHT_LOSS, "Onset_Encounter", "RF_Maybe_NSAID")
    s["RF_Night_Pain"] = onset(NIGHT_PAIN, "Onset_Encounter", "RF_Maybe_NSAID")
    # 40% of red-flag patients get an NSAID at the onset visit, so red-flag cases are not all
    # one status pattern (Phase 1 review). It runs until the order, under 4 weeks.
    s["RF_Maybe_NSAID"] = pick(
        (RED_FLAG_NSAID, "Choose_RF_NSAID"), (1 - RED_FLAG_NSAID, "Onset_End")
    )
    s["Choose_RF_NSAID"] = pick((0.40, "RF_NSAID_0"), (0.35, "RF_NSAID_1"), (0.25, "RF_NSAID_2"))
    for i, drug in enumerate(NSAIDS):
        s[f"RF_NSAID_{i}"] = medication(drug, "Onset_End", "lbp_nsaid", "lbp_condition")
    s["Onset_End"] = end("Route_Branch")
    s["Route_Branch"] = when((attr("lbp_branch", "red_flag"), "Red_Flag_Order_Delay"),
                             (None, "Care_Delay"))  # fmt: skip
    s["Red_Flag_Order_Delay"] = delay(0, 14, "days", "Order_Encounter")

    # Conservative care: a bucket, a visit target, a response, then the visits.
    s["Care_Delay"] = delay(0, 14, "days", "Choose_Care")
    s["Choose_Care"] = pick(*[(p, f"Care_{b}") for b, p in CARE_BUCKETS])
    s["Care_none"] = pick((0.40, "Referral_Only_Encounter"), (0.60, "Follow_Up_Delay"))
    s["Referral_Only_Encounter"] = encounter(ENC_SYMPTOM, "Referral_Only", "lbp_condition")
    s["Referral_Only"] = procedure(PT_REFERRAL, "Referral_Only_End", "lbp_condition")
    s["Referral_Only_End"] = end("Follow_Up_Delay")
    for bucket, counts in PT_VISITS.items():
        s[f"Care_{bucket}"] = set_attr("lbp_care_bucket", bucket, f"Target_{bucket}")
        s[f"Target_{bucket}"] = pick_evenly([f"Target_{bucket}_{n}" for n in counts])
        for n in counts:
            s[f"Target_{bucket}_{n}"] = set_attr("lbp_pt_target", n, "Choose_Response")
    s["Choose_Response"] = pick(*[(p, f"Response_{r}") for r, p in RESPONSES])
    for r, _ in RESPONSES:
        s[f"Response_{r}"] = set_attr("lbp_response", r, "Choose_Order_Timing")
    # Order during care: 40% of the under-4-weeks bucket, half within 7 days of the first visit.
    s["Choose_Order_Timing"] = when((attr("lbp_care_bucket", "under_4"), "Under_4_Timing"),
                                    (None, "Care_Start_Encounter"))  # fmt: skip
    s["Under_4_Timing"] = pick((0.20, "Order_After_1"), (0.20, "Order_After_2"),
                               (0.60, "Care_Start_Encounter"))  # fmt: skip
    s["Order_After_1"] = set_attr("lbp_order_after_visit", 1, "Care_Start_Encounter")
    s["Order_After_2"] = set_attr("lbp_order_after_visit", 2, "Care_Start_Encounter")
    s["Care_Start_Encounter"] = encounter(ENC_SYMPTOM, "PT_Referral", "lbp_condition")
    s["PT_Referral"] = procedure(PT_REFERRAL, "PT_Care_Plan", "lbp_condition")
    s["PT_Care_Plan"] = careplan(PT_CAREPLAN, [PT_VISIT, HOME_EXERCISE], "lbp_pt_plan",
                                 "Choose_NSAID", "lbp_condition")  # fmt: skip
    s["Choose_NSAID"] = pick((0.40, "NSAID_0"), (0.35, "NSAID_1"), (0.25, "NSAID_2"))
    for i, drug in enumerate(NSAIDS):
        s[f"NSAID_{i}"] = medication(drug, "Care_Start_End", "lbp_nsaid", "lbp_condition")
    s["Care_Start_End"] = end("First_Gap")
    s["First_Gap"] = set_attr("lbp_next_gap", 3, "PT_Visit_Encounter")
    s["PT_Visit_Encounter"] = encounter(ENC_FOLLOW_UP, "PT_Visit", "lbp_condition")
    s["PT_Visit"] = procedure(PT_VISIT, "Count_Visit", "lbp_condition")
    s["Count_Visit"] = {"type": "Counter", "attribute": "lbp_pt_visits", "action": "increment",
                        "direct_transition": "Mid_Course"}  # fmt: skip
    s["Mid_Course"] = when((all_of(attr("lbp_pt_visits", 2),
                                   attr("lbp_response", "resolved_recurred")), "Mid_Pain"),
                           (None, "PT_Visit_End"))  # fmt: skip
    s["Mid_Pain"] = pain("PT_Visit_End", 1, 2)
    s["PT_Visit_End"] = end("After_Visit")
    stop_order = [(all_of(attr("lbp_order_after_visit", k), attr("lbp_pt_visits", k)),
                   "Order_During_Care") for k in (1, 2)]  # fmt: skip
    stop_done = [(all_of(attr("lbp_pt_target", n), attr("lbp_pt_visits", n)), "Care_Complete")
                 for counts in PT_VISITS.values() for n in counts]  # fmt: skip
    s["After_Visit"] = when(*stop_order, *stop_done, (None, "Next_Gap"))
    s["Next_Gap"] = when((attr("lbp_next_gap", 3), "Gap_3"), (None, "Gap_4"))
    s["Gap_3"] = exact_delay(3, "days", "Set_Gap_4")
    s["Set_Gap_4"] = set_attr("lbp_next_gap", 4, "PT_Visit_Encounter")
    s["Gap_4"] = exact_delay(4, "days", "Set_Gap_3")
    s["Set_Gap_3"] = set_attr("lbp_next_gap", 3, "PT_Visit_Encounter")

    s["Care_Complete"] = encounter(ENC_FOLLOW_UP, "End_PT_Plan", "lbp_condition")
    s["End_PT_Plan"] = {"type": "CarePlanEnd", "referenced_by_attribute": "lbp_pt_plan",
                        "direct_transition": "End_NSAID"}  # fmt: skip
    s["End_NSAID"] = {"type": "MedicationEnd", "referenced_by_attribute": "lbp_nsaid",
                      "direct_transition": "Care_Complete_End"}  # fmt: skip
    s["Care_Complete_End"] = end("Follow_Up_Delay")
    s["Order_During_Care"] = set_attr("lbp_same_day_order", True, "Follow_Up_Encounter")

    # Follow-up: pain score (with care), the treatment decision, then the order.
    s["Follow_Up_Delay"] = delay(0, 3, "weeks", "Follow_Up_Encounter")
    s["Follow_Up_Encounter"] = encounter(ENC_FOLLOW_UP, "Follow_Up_Pain", "lbp_condition")
    s["Follow_Up_Pain"] = when(
        (is_nil("lbp_response"), "Choose_Treatment"),
        *[(attr("lbp_response", r), f"Pain_{r}") for r, _ in RESPONSES],
    )
    for r, scores in FOLLOW_UP_PAIN.items():
        s[f"Pain_{r}"] = pick_evenly([f"Pain_{r}_{v}" for v in scores])
        for v in scores:
            s[f"Pain_{r}_{v}"] = pain("Choose_Treatment", v)
    s["Choose_Treatment"] = pick(*[(p, f"Treatment_{t}") for t, p in TREATMENT])
    s["Treatment_surgery"] = procedure(SURGERY_REFERRAL, "Same_Day_Order", "lbp_condition")
    s["Treatment_injection"] = procedure(INJECTION_REFERRAL, "Same_Day_Order", "lbp_condition")
    s["Treatment_none"] = {"type": "Simple", "direct_transition": "Same_Day_Order"}
    s["Same_Day_Order"] = when((attr("lbp_same_day_order", True), "MRI_Order"),
                               (None, "Follow_Up_End"))  # fmt: skip
    s["Follow_Up_End"] = end("Order_Delay")
    s["Order_Delay"] = delay(0, 7, "days", "Order_Encounter")
    s["Order_Encounter"] = encounter(ENC_SYMPTOM, "MRI_Order", "lbp_condition")
    s["MRI_Order"] = procedure(MRI_ORDER, "Order_End", "lbp_condition")
    s["Order_End"] = end("Terminal")
    s["Terminal"] = {"type": "Terminal"}
    return s


# --- background facts ----------------------------------------------------------------------

# (name, rate, states builder). Each fact runs in turn, a few weeks apart, between
# HISTORY_START and BACKGROUND_END; the rates are the spec's "Background facts" table.


def _fact_states(name: str, rate: float, body: dict[str, dict], first: str, nxt: str,
                 condition: dict | None = None) -> dict[str, dict]:  # fmt: skip
    """`Maybe_<name>` runs `body` (entered at `first`, leaving to `Done_<name>`) with
    probability `rate`, after a short delay; otherwise it goes straight on to `nxt`."""
    states = {f"Maybe_{name}": pick((rate, f"Delay_{name}"), (1 - rate, nxt))}
    if condition is not None:
        states = {f"Maybe_{name}": when((condition, f"Roll_{name}"), (None, nxt)),
                  f"Roll_{name}": pick((rate, f"Delay_{name}"), (1 - rate, nxt))}  # fmt: skip
    states[f"Delay_{name}"] = delay(0, 2, "months", first)
    states.update(body)
    states[f"Done_{name}"] = {"type": "Simple", "direct_transition": nxt}
    return states


def background() -> dict:
    facts: list[tuple[str, float, dict | None, str, dict[str, dict]]] = []

    def add(name, rate, first, body, condition=None):
        facts.append((name, rate, condition, first, body))

    add("PRN", 0.30, "PRN_Enc", {
        "PRN_Enc": encounter(ENC_SYMPTOM, "PRN_Med"),
        "PRN_Med": medication(ACETAMINOPHEN, "PRN_End", "bg_prn", as_needed=True),
        "PRN_End": end("Done_PRN")})  # fmt: skip
    add("Other_PT", 0.10, "Other_PT_Enc", {
        "Other_PT_Enc": encounter(ENC_SYMPTOM, "Other_PT_Site"),
        "Other_PT_Site": pick((0.5, "Other_PT_Shoulder"), (0.5, "Other_PT_Knee")),
        "Other_PT_Shoulder": onset(SHOULDER_INJURY, "Other_PT_Enc", "Other_PT_Plan", "bg_injury"),
        "Other_PT_Knee": onset(KNEE_INJURY, "Other_PT_Enc", "Other_PT_Plan", "bg_injury"),
        "Other_PT_Plan": careplan(PT_CAREPLAN, [PT_VISIT], "bg_pt_plan", "Other_PT_Visit",
                                  "bg_injury"),
        "Other_PT_Visit": procedure(PT_VISIT, "Other_PT_End", "bg_injury"),
        "Other_PT_End": end("Other_PT_Gap"),
        "Other_PT_Gap": exact_delay(4, "weeks", "Other_PT_Close_Enc"),
        "Other_PT_Close_Enc": encounter(ENC_FOLLOW_UP, "Other_PT_Last", "bg_injury"),
        "Other_PT_Last": procedure(PT_VISIT, "Other_PT_Close", "bg_injury"),
        "Other_PT_Close": {"type": "CarePlanEnd", "referenced_by_attribute": "bg_pt_plan",
                           "direct_transition": "Other_PT_Heal"},
        "Other_PT_Heal": condition_end("bg_injury", "Other_PT_Close_End"),
        "Other_PT_Close_End": end("Done_Other_PT")})  # fmt: skip
    add("Joint_Injection", 0.10, "Joint_Enc", {
        "Joint_Enc": encounter(ENC_SYMPTOM, "Joint_Site"),
        "Joint_Site": pick((0.5, "Joint_Knee"), (0.5, "Joint_Hip")),
        "Joint_Knee": procedure(KNEE_INJECTION, "Joint_End"),
        "Joint_Hip": procedure(HIP_INJECTION, "Joint_End"),
        "Joint_End": end("Done_Joint_Injection")})  # fmt: skip
    add("Earlier_Back", 0.10, "Earlier_Enc", {
        "Earlier_Enc": encounter(ENC_SYMPTOM, "Earlier_LBP"),
        "Earlier_LBP": onset(LBP, "Earlier_Enc", "Earlier_PT", "bg_earlier_lbp"),
        "Earlier_PT": procedure(PT_VISIT, "Earlier_End", "bg_earlier_lbp"),
        "Earlier_End": end("Earlier_Heal_Delay"),
        "Earlier_Heal_Delay": exact_delay(6, "weeks", "Earlier_Heal_Enc"),
        "Earlier_Heal_Enc": encounter(ENC_FOLLOW_UP, "Earlier_Heal"),
        "Earlier_Heal": condition_end("bg_earlier_lbp", "Earlier_Heal_End"),
        "Earlier_Heal_End": end("Done_Earlier_Back")})  # fmt: skip
    add("Past_Consult", 0.05, "Consult_Enc", {
        "Consult_Enc": encounter(ENC_CONSULT, "Consult_Referral"),
        "Consult_Referral": procedure(SURGERY_REFERRAL, "Consult_End"),
        "Consult_End": end("Done_Past_Consult")})  # fmt: skip
    add("BPH", 0.15, "BPH_Enc", {
        "BPH_Enc": encounter(ENC_SYMPTOM, "BPH_Dx"),
        "BPH_Dx": onset(BPH, "BPH_Enc", "BPH_Nocturia"),
        "BPH_Nocturia": onset(NOCTURIA, "BPH_Enc", "BPH_End"),
        "BPH_End": end("Done_BPH")},
        condition={"condition_type": "Gender", "gender": "M"})  # fmt: skip
    add("UTI", 0.08, "UTI_Enc", {
        "UTI_Enc": encounter(ENC_SYMPTOM, "UTI_Dx"),
        "UTI_Dx": onset(UTI, "UTI_Enc", "UTI_End", "bg_uti"),
        "UTI_End": end("UTI_Delay"),
        "UTI_Delay": exact_delay(10, "days", "UTI_Heal_Enc"),
        "UTI_Heal_Enc": encounter(ENC_FOLLOW_UP, "UTI_Heal"),
        "UTI_Heal": condition_end("bg_uti", "UTI_Heal_End"),
        "UTI_Heal_End": end("Done_UTI")})  # fmt: skip
    add("Skin_Lesion", 0.10, "Skin_Enc", {
        "Skin_Enc": encounter(ENC_SYMPTOM, "Skin_Dx"),
        "Skin_Dx": onset(SKIN_LESION, "Skin_Enc", "Skin_Excision", "bg_skin"),
        "Skin_Excision": procedure(SKIN_EXCISION, "Skin_Heal", "bg_skin"),
        "Skin_Heal": condition_end("bg_skin", "Skin_End"),
        "Skin_End": end("Done_Skin_Lesion")})  # fmt: skip
    add("Weight_Mgmt", 0.05, "Weight_Enc", {
        "Weight_Enc": encounter(ENC_SYMPTOM, "Weight_Plan"),
        "Weight_Plan": careplan(WEIGHT_MANAGEMENT, [WEIGHT_MANAGEMENT], "bg_weight",
                                "Weight_End"),
        "Weight_End": end("Done_Weight_Mgmt")})  # fmt: skip
    add("Influenza", 0.10, "Flu_Enc", {
        "Flu_Enc": encounter(ENC_SYMPTOM, "Flu_Dx"),
        "Flu_Dx": onset(INFLUENZA, "Flu_Enc", "Flu_End", "bg_flu"),
        "Flu_End": end("Flu_Delay"),
        "Flu_Delay": exact_delay(2, "weeks", "Flu_Heal_Enc"),
        "Flu_Heal_Enc": encounter(ENC_FOLLOW_UP, "Flu_Heal"),
        "Flu_Heal": condition_end("bg_flu", "Flu_Heal_End"),
        "Flu_Heal_End": end("Done_Influenza")})  # fmt: skip
    # A minor fall only on the uncomplicated branch, never with osteoporosis (no red flag).
    add("Minor_Fall", 0.08, "Fall_Enc", {
        "Fall_Enc": encounter(ENC_SYMPTOM, "Fall_Dx"),
        "Fall_Dx": onset(FALL, "Fall_Enc", "Fall_Xray", "bg_fall"),
        "Fall_Xray": procedure(SPINE_XRAY, "Fall_Heal", "bg_fall"),
        "Fall_Heal": condition_end("bg_fall", "Fall_End"),
        "Fall_End": end("Done_Minor_Fall")},
        condition=attr("lbp_branch", "uncomplicated"))  # fmt: skip

    s: dict[str, dict] = {"Initial": {"type": "Initial", "direct_transition": "Wait_History"}}
    s["Wait_History"] = guard(HISTORY_START, "Wait_Branch")
    # lbp_mri sets lbp_branch at HISTORY_START; wait a week so the fall check can read it.
    s["Wait_Branch"] = exact_delay(1, "weeks", f"Maybe_{facts[0][0]}")
    for i, (name, rate, condition, first, body) in enumerate(facts):
        nxt = f"Maybe_{facts[i + 1][0]}" if i + 1 < len(facts) else "Terminal"
        s.update(_fact_states(name, rate, body, first, nxt, condition))
    s["Terminal"] = {"type": "Terminal"}
    return s


def modules() -> dict[str, dict]:
    return {
        "lbp_mri": {"name": "lbp_mri", "gmf_version": 2, "remarks": [
            "PolicyLens LBP episode (B6.1); built by build_modules.py, do not edit by hand."],
            "states": episode()},
        "lbp_background": {"name": "lbp_background", "gmf_version": 2, "remarks": [
            "PolicyLens background facts (B6.1); built by build_modules.py, do not edit."],
            "states": background()},
    }  # fmt: skip


def render(module: dict) -> str:
    return json.dumps(module, indent=1, sort_keys=False) + "\n"


def write(out: Path = HERE) -> list[Path]:
    paths = []
    for name, module in modules().items():
        p = out / f"{name}.json"
        p.write_text(render(module), encoding="utf-8", newline="\n")
        paths.append(p)
    return paths


if __name__ == "__main__":
    for p in write():
        print(p)
