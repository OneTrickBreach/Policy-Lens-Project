"""A Da Vinci PAS-shaped prior authorization response (D-006, A9.1): a FHIR R4 ClaimResponse.

It follows the PAS IG's ClaimResponse profile (v2.2.1) where a reader in health IT looks: the
fixed `status`, `use` and adjudication category, and the item's review action, which the IG
carries in its `extension-reviewAction` extension, whose `reviewActionCode` holds an X12 306
code. Field names are FHIR's, so the JSON is FHIR's. It is PAS-shaped, not a conformant PAS
bundle (D-051).

There are two review actions, A1 (certified in total) and A4 (pended). There is no A3 (not
certified), nor any other adverse action, and there never will be (D-001): a request that isn't
approved is pended for a person. Only these two X12 codes and short labels are used; no X12
code list is copied (D-051).
"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from policylens.schemas._base import StrictModel

# X12 306 action codes. There is no A3 (not certified): never add one (D-001).
ReviewAction = Literal["A1", "A4"]
REVIEW_ACTION_LABELS: dict[str, str] = {"A1": "Certified in total", "A4": "Pended"}

REVIEW_ACTION_URL = "http://hl7.org/fhir/us/davinci-pas/StructureDefinition/extension-reviewAction"
REVIEW_ACTION_CODE_URL = (
    "http://hl7.org/fhir/us/davinci-pas/StructureDefinition/extension-reviewActionCode"
)
X12_306 = "https://codesystem.x12.org/005010/306"
ADJUDICATION = "http://terminology.hl7.org/CodeSystem/adjudication"


class Coding(StrictModel):
    system: str = Field(min_length=1)
    code: str = Field(min_length=1)
    display: str | None = None


class CodeableConcept(StrictModel):
    coding: list[Coding] = Field(min_length=1)


class Reference(StrictModel):
    reference: str | None = None
    display: str | None = None


class Identifier(StrictModel):
    system: str = Field(min_length=1)
    value: str = Field(min_length=1)


class ReviewActionCoding(StrictModel):
    system: Literal["https://codesystem.x12.org/005010/306"]
    code: ReviewAction
    display: str = Field(min_length=1)


class ReviewActionConcept(StrictModel):
    coding: list[ReviewActionCoding] = Field(min_length=1, max_length=1)


class ReviewActionCode(StrictModel):
    url: Literal[
        "http://hl7.org/fhir/us/davinci-pas/StructureDefinition/extension-reviewActionCode"
    ]
    valueCodeableConcept: ReviewActionConcept


class ReviewActionExtension(StrictModel):
    url: Literal["http://hl7.org/fhir/us/davinci-pas/StructureDefinition/extension-reviewAction"]
    extension: list[ReviewActionCode] = Field(min_length=1, max_length=1)


class AdjudicationCategoryCoding(StrictModel):
    system: Literal["http://terminology.hl7.org/CodeSystem/adjudication"]
    code: Literal["submitted"]  # fixed by the PAS profile: adjudicated as submitted


class AdjudicationCategory(StrictModel):
    coding: list[AdjudicationCategoryCoding] = Field(min_length=1, max_length=1)


class Adjudication(StrictModel):
    extension: list[ReviewActionExtension] = Field(min_length=1, max_length=1)
    category: AdjudicationCategory


class ResponseItem(StrictModel):
    itemSequence: int = Field(ge=1)
    adjudication: list[Adjudication] = Field(min_length=1)


class ProcessNote(StrictModel):
    number: int = Field(ge=1)
    type: Literal["display"]
    text: str = Field(min_length=1)


class PasClaimResponse(StrictModel):
    """One case's response. `outcome` is `complete` even when the item is pended: the PAS
    profile allows only complete, error or partial, and the item's review action says pended."""

    resourceType: Literal["ClaimResponse"]
    identifier: list[Identifier] = Field(min_length=1)
    status: Literal["active"]
    type: CodeableConcept
    use: Literal["preauthorization"]
    patient: Reference
    created: datetime
    insurer: Reference
    request: Reference
    outcome: Literal["complete"]
    disposition: str = Field(min_length=1)
    item: list[ResponseItem] = Field(min_length=1)
    processNote: list[ProcessNote] = Field(default_factory=list)

    def review_actions(self) -> list[str]:
        """Every review action code in the response, item by item."""
        return [
            coding.code
            for item in self.item
            for adjudication in item.adjudication
            for review in adjudication.extension
            for code in review.extension
            for coding in code.valueCodeableConcept.coding
        ]
