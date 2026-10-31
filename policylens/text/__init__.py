"""Offset-preserving text helpers (PLAN.md §7.1, D-016): text is built line by line, and every
line's offsets are recorded as it is appended, so they index the final text by construction."""

from policylens.text.lines import Line, TextBuilder, normalize_line

__all__ = ["Line", "TextBuilder", "normalize_line"]
