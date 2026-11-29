"""Keep only the first message of a model reply.

gpt-oss writes its answer as one or more assistant messages, and the provider returns them joined
with nothing in between. Sometimes the model keeps going after its reply and writes the next
message too, often answering its own question: "Could you tell me the invoice number?Sure thing,
just the invoice ID...". Seen in production, it compounds: the joined text goes into the
conversation history and the model copies the pattern, until one reply holds a dozen variations.

The join is recognisable: a sentence ends and the next starts with a capital letter, with no
space between them. This filter streams text up to that point and drops the rest, so neither the
customer nor the history ever sees the extra messages.
"""

from __future__ import annotations

import re

# A sentence end after a lowercase letter, digit or dot (so "U.S.A" doesn't match), possibly
# with one space before it ("like alice@... ?Okay" was seen live), optionally closed by
# quotes/brackets, then a capital with no space in between.
_ENDS = ".!?…"  # sentence ends, including the ellipsis character
_CLOSERS = "\"'”’)\\]"  # noqa: RUF001 - curly quotes are the point
_JOIN = re.compile(f"(?<=[a-z0-9.…]) ?[{_ENDS}]+[{_CLOSERS}]*(?=[A-Z])")
# A tail that could still turn out to be a join once the next chunk arrives.
_OPEN_END = re.compile(f"(?<=[a-z0-9.…]) ?[{_ENDS}]+[{_CLOSERS}]*$")


class FirstMessageOnly:
    """Feed it streamed chunks; it returns what is safe to show now."""

    def __init__(self) -> None:
        self._text = ""
        self._shown = 0
        self.cut = False  # True once extra messages were found and dropped

    def feed(self, chunk: str) -> str:
        if self.cut:
            return ""
        self._text += chunk
        join = _JOIN.search(self._text, max(0, self._shown - 1))
        if join:
            self.cut = True
            return self._take(join.end())
        tail = _OPEN_END.search(self._text, max(0, self._shown - 1))
        return self._take(tail.start() if tail else len(self._text))

    def flush(self) -> str:
        """End of stream: release anything held back."""
        return "" if self.cut else self._take(len(self._text))

    @property
    def text(self) -> str:
        """The reply as shown: the first message only."""
        return self._text[: self._shown]

    def _take(self, end: int) -> str:
        out = self._text[self._shown : end]
        self._shown = max(self._shown, end)
        return out
