from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from policylens.schemas._base import StrictModel
from policylens.schemas.documents import Document


class PARequest(StrictModel):
    """One case: a synthetic patient's MRI request with every document in their chart."""

    case_id: str = Field(min_length=1)
    patient_id: str = Field(min_length=1)
    pool: Literal["gold", "silver", "adversarial"]
    split: Literal["dev", "holdout"]
    procedure: Literal["lumbar_spine_mri"]  # internal code; no CPT descriptors (AMA license)
    requested_on: date
    documents: list[Document] = Field(min_length=1)
    generator: dict[str, str]  # model ID, prompt version, seed

    def document(self, document_id: str) -> Document:
        for d in self.documents:
            if d.document_id == document_id:
                return d
        raise KeyError(document_id)

    @model_validator(mode="after")
    def _documents_belong_here(self):
        ids = [d.document_id for d in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("document ids must be unique within a case")
        for d in self.documents:
            if d.kind == "policy":
                raise ValueError("a case holds chart documents, not the policy")
            if d.case_id != self.case_id:
                raise ValueError(f"{d.document_id} belongs to case {d.case_id}, not {self.case_id}")
        return self
