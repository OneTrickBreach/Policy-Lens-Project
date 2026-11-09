import hashlib
import unicodedata
from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from policylens.schemas._base import StrictModel
from policylens.schemas.spans import SourceSpan

DocumentKind = Literal["policy", "note", "fhir_resource"]
# Characters other tools turn into newlines or strip, which would shift every offset after them.
UNSTABLE_CHARS = {"\r": "CR", "﻿": "a byte-order mark", " ": "U+2028",
                  " ": "U+2029", "\x85": "U+0085"}  # fmt: skip


def canonical_text(raw: str) -> str:
    """Freshly made text (a generated note, a rendered resource) as a Document stores it:
    no byte-order mark, LF line endings, NFC (D-016).

    Use it before any offsets exist. Text that already has offsets into it needs an offset
    map instead (PLAN.md §7.1; Track A's policylens/text/).
    """
    text = raw.removeprefix("﻿").replace("\r\n", "\n")
    for ch in ("\r", " ", " ", "\x85"):
        text = text.replace(ch, "\n")
    return unicodedata.normalize("NFC", text)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_document_id(kind: str, owner_id: str, text: str) -> str:
    """`<kind>:<owner_id>:<first 12 hex of sha256(text)>`: any change to the text changes it."""
    return f"{kind}:{owner_id}:{sha256_text(text)[:12]}"


class Document(StrictModel):
    """A text that offsets index. `text` is NFC with LF line endings, stored once, never
    re-normalized (D-016)."""

    document_id: str
    kind: DocumentKind
    case_id: str | None  # None only for policy documents
    text: str = Field(min_length=1)
    sha256: str  # of text, UTF-8
    source: str  # policy URL, note type, or FHIR ref "Procedure/<id>"
    renderer_version: str | None  # required for fhir_resource (D-015)

    @classmethod
    def build(
        cls,
        *,
        kind: DocumentKind,
        owner_id: str,
        text: str,
        source: str,
        case_id: str | None = None,
        renderer_version: str | None = None,
    ) -> "Document":
        """Fill in `sha256` and `document_id` from the text."""
        return cls(
            document_id=make_document_id(kind, owner_id, text),
            kind=kind,
            case_id=case_id,
            text=text,
            sha256=sha256_text(text),
            source=source,
            renderer_version=renderer_version,
        )

    def span(self, start: int, end: int) -> SourceSpan:
        """The span of `text[start:end]`, quoted verbatim."""
        if not 0 <= start < end <= len(self.text):
            raise ValueError(f"offsets {start}:{end} fall outside a text of {len(self.text)} chars")
        return SourceSpan(
            document_id=self.document_id, start_char=start, end_char=end, quote=self.text[start:end]
        )

    @model_validator(mode="after")
    def _consistent(self):
        for ch, name in UNSTABLE_CHARS.items():
            if ch in self.text:
                raise ValueError(f"text must use LF line endings and hold no {name} (D-016)")
        if not unicodedata.is_normalized("NFC", self.text):
            raise ValueError("text must be NFC-normalized (D-016)")
        if self.sha256 != sha256_text(self.text):
            raise ValueError("sha256 does not match text")
        prefix, suffix = f"{self.kind}:", f":{self.sha256[:12]}"
        owner = self.document_id[len(prefix) : -len(suffix)]
        if not (
            self.document_id.startswith(prefix) and self.document_id.endswith(suffix) and owner
        ):
            raise ValueError(f"document_id must look like {prefix}<owner_id>{suffix}")
        if (self.case_id is None) != (self.kind == "policy"):
            raise ValueError("case_id is None for policy documents, and only for them")
        if self.kind == "fhir_resource" and not self.renderer_version:
            raise ValueError("fhir_resource documents need a renderer_version (D-015)")
        return self


class PolicyManifest(StrictModel):
    """`data/policies/manifest.json`: the pinned policy (PLAN.md §7.4, D-014)."""

    id: Literal["LCD L34220"]
    url: str = Field(min_length=1)
    version: str = Field(min_length=1)
    # Of the retrieved page with its per-request values (CSP nonce, request token) blanked:
    # raw page bytes never repeat between downloads (D-026, docs/specs/ingest.md).
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    # Of the policy text parsed from that page: the policy Document's `sha256`, whose first 12
    # digits every tree cites. A later download carrying this text restores the git-ignored page
    # in a fresh clone (D-038).
    policy_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    retrieved_on: date
