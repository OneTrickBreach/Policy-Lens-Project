from pydantic import ConfigDict, Field, StrictInt, model_validator

from policylens.schemas._base import StrictModel


class SourceSpan(StrictModel):
    """A verbatim quote at code-point offsets into a document's stored text (D-016).

    Build one with `Document.span()`. `model_copy(update=...)` skips validation, so never
    use it to move a span.
    """

    model_config = ConfigDict(frozen=True)

    document_id: str = Field(min_length=1)
    start_char: StrictInt = Field(ge=0)  # strict: True and "0" are not offsets
    end_char: StrictInt
    quote: str

    @model_validator(mode="after")
    def _offsets_fit_quote(self):
        if self.end_char <= self.start_char:
            raise ValueError("end_char must be greater than start_char")
        if len(self.quote) != self.end_char - self.start_char:
            raise ValueError("len(quote) must equal end_char - start_char")
        return self
