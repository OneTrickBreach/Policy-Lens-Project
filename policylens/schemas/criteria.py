from collections.abc import Iterator
from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import Field, model_validator

from policylens.schemas._base import StrictModel
from policylens.schemas.spans import SourceSpan


class CriterionType(StrEnum):
    OBJECTIVE = "objective"  # checkable from structured data or explicit text
    TEMPORAL = "temporal"  # needs duration/date reasoning
    JUDGMENT = "judgment"  # needs clinical judgment → always escalates
    UNRESOLVABLE = "unresolvable"  # policy text too vague → always escalates


class Criterion(StrictModel):
    id: str = Field(min_length=1)  # e.g. "C4.conservative_mgmt"
    text: str = Field(min_length=1)  # verbatim policy text
    policy_source: SourceSpan
    operator: Literal["AND", "OR", "LEAF"]
    type: CriterionType | None  # leaves only; None on AND/OR
    claim: str | None  # leaves only; human-verified hypothesis for stage 2
    children: list["Criterion"] = Field(default_factory=list)

    @model_validator(mode="after")
    def _shape(self):
        if self.operator == "LEAF":
            if self.children:
                raise ValueError(f"{self.id}: a LEAF has no children")
            if self.type is None or not self.claim:
                raise ValueError(f"{self.id}: a LEAF needs a type and a claim")
        else:
            if len(self.children) < 2:
                raise ValueError(f"{self.id}: {self.operator} needs at least 2 children")
            if self.type is not None or self.claim is not None:
                raise ValueError(f"{self.id}: type and claim belong on leaves only")
        return self

    def walk(self) -> Iterator["Criterion"]:
        """This node and every node below it, depth first."""
        yield self
        for child in self.children:
            yield from child.walk()


class NodeSignoff(StrictModel):
    criterion_id: str
    verified_by: str = Field(min_length=1)
    verified_on: date
    note: str = ""


class CriteriaTree(StrictModel):
    tree_version: str = Field(pattern=r"^v\d+$")  # "v0" draft, "v1" frozen, ...
    policy_id: Literal["LCD L34220"]
    policy_version: str
    retrieved_on: date
    policy_document_id: str = Field(pattern=r"^policy:")
    root: Criterion
    signoffs: list[NodeSignoff]  # one per node before the tree is frozen

    def nodes(self) -> list[Criterion]:
        return list(self.root.walk())

    def leaves(self) -> list[Criterion]:
        return [n for n in self.root.walk() if n.operator == "LEAF"]

    def node(self, criterion_id: str) -> Criterion:
        for n in self.root.walk():
            if n.id == criterion_id:
                return n
        raise KeyError(criterion_id)

    def is_signed_off(self) -> bool:
        """True once every node has a sign-off: the precondition for freezing (A7.1)."""
        return {s.criterion_id for s in self.signoffs} == {n.id for n in self.root.walk()}

    @model_validator(mode="after")
    def _consistent(self):
        ids = [n.id for n in self.root.walk()]
        if len(ids) != len(set(ids)):
            raise ValueError("criterion ids must be unique across the tree")
        for n in self.root.walk():
            if n.policy_source.document_id != self.policy_document_id:
                raise ValueError(f"{n.id}: policy_source must point at the policy document")
        signed = [s.criterion_id for s in self.signoffs]
        if len(signed) != len(set(signed)):
            raise ValueError("at most one sign-off per node")
        if unknown := set(signed) - set(ids):
            raise ValueError(f"sign-offs name nodes not in the tree: {sorted(unknown)}")
        return self
