"""An edited text, with the map from its old offsets to its new ones (PLAN.md §7.1, D-016).

An edit is a list of pieces in the new text's order:
- `Keep(start, end)` copies `old[start:end]`;
- `Insert(text)` adds characters that weren't there.

What no piece keeps is dropped. A piece may move, so sections can be reordered, but no old
character is kept twice.

A span of the old text maps when:
- its first and last characters are kept;
- the new text between them holds only characters kept from inside the span, in their order,
  and inserted ones.

So a typo inside a quote moves its end but keeps the quote whole. A quote whose halves are
moved apart, or that would take in text from elsewhere, is refused (`Unmappable`), never
guessed at.
"""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Keep:
    start: int
    end: int


@dataclass(frozen=True)
class Insert:
    text: str


Piece = Keep | Insert


class Unmappable(ValueError):
    """A span of the old text that has no span in the new text."""


@dataclass(frozen=True)
class EditMap:
    old: str
    new: str
    old_of_new: tuple[int, ...]  # per new character: the old index it was kept from, or -1
    new_of_old: tuple[int, ...]  # per old character: its new index, or -1 when dropped

    @classmethod
    def build(cls, old: str, pieces: Sequence[Piece]) -> "EditMap":
        parts: list[str] = []
        old_of_new: list[int] = []
        new_of_old = [-1] * len(old)
        for p in pieces:
            if isinstance(p, Keep):
                if not 0 <= p.start <= p.end <= len(old):
                    raise ValueError(f"Keep({p.start}, {p.end}) is outside a text of {len(old)}")
                for i in range(p.start, p.end):
                    if new_of_old[i] != -1:
                        raise ValueError(f"old character {i} is kept twice")
                    new_of_old[i] = len(old_of_new) + i - p.start
                parts.append(old[p.start : p.end])
                old_of_new.extend(range(p.start, p.end))
            elif isinstance(p, Insert):
                parts.append(p.text)
                old_of_new.extend([-1] * len(p.text))
            else:
                raise TypeError(f"a piece is Keep or Insert, not {type(p).__name__}")
        return cls(old, "".join(parts), tuple(old_of_new), tuple(new_of_old))

    @classmethod
    def identity(cls, text: str) -> "EditMap":
        return cls.build(text, [Keep(0, len(text))])

    @property
    def changed(self) -> bool:
        return self.new != self.old

    def span(self, start: int, end: int) -> tuple[int, int]:
        """The new `(start, end)` of the old `text[start:end]`."""
        if not 0 <= start < end <= len(self.old):
            raise ValueError(f"offsets {start}:{end} fall outside a text of {len(self.old)}")
        a, b = self.new_of_old[start], self.new_of_old[end - 1]
        if a < 0 or b < 0:
            raise Unmappable(f"{start}:{end}: its first or last character was edited")
        if b < a:
            raise Unmappable(f"{start}:{end}: its ends were moved apart")
        last = start - 1
        for j in range(a, b + 1):
            i = self.old_of_new[j]
            if i == -1:
                continue
            if not start <= i < end or i <= last:
                raise Unmappable(f"{start}:{end}: the new text between its ends isn't its own")
            last = i
        return a, b + 1
