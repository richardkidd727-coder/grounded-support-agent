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

# A sentence end, then a capital with no space in between. The end may mix in closing quotes
# and brackets and follow one space; all three forms were seen live: "10012?Got",
# "like alice@... ?Okay", "(or .net, .org, etc.)?Sure". Not after a capital, so "U.S.A" stays.
# Checked against every agent reply stored in production: it cuts the 5 joined ones, nothing else.
_ENDS = ".!?…"  # sentence ends, including the ellipsis character
_CLOSERS = "\"'”’)\\]"  # noqa: RUF001 - curly quotes are the point
_JOIN = re.compile(f"(?<![A-Z\\s]) ?[{_ENDS}][{_ENDS}{_CLOSERS}]*(?=[A-Z])")
# A tail that could still turn out to be a join once the next chunk arrives.
_OPEN_END = re.compile(f"(?<![A-Z\\s]) ?[{_ENDS}][{_ENDS}{_CLOSERS}]*$")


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


# Where a sentence ends: its punctuation (and closing quotes/brackets) then whitespace, or a
# line break.
_SENTENCE_END = re.compile(f"[{_ENDS}]+[{_CLOSERS}]*\\s+|\\n")


class HoldQuestions:
    """Don't show a question from a model step that also calls a tool.

    Seen live: one step said "Could you please state the full email address?" and, in the same
    step, verified the customer with the email they had already given; the next step showed
    their invoice. The question was moot before the customer saw it. Whether a step calls a tool
    is only known when its stream ends, so text is released a sentence at a time, and from the
    first question on it is held until then: dropped if the step called a tool, shown if not.
    Sentences take milliseconds to generate, so replies still stream.
    """

    def __init__(self) -> None:
        self._pending = ""
        self._holding = False
        self.dropped = False  # True when a question was withheld because the step used a tool

    def feed(self, text: str) -> str:
        self._pending += text
        released: list[str] = []
        while not self._holding:
            end = _SENTENCE_END.search(self._pending)
            if end is None:
                break
            sentence = self._pending[: end.end()]
            if "?" in end.group():
                self._holding = True
                break
            released.append(sentence)
            self._pending = self._pending[end.end() :]
        return "".join(released)

    def flush(self, *, called_tools: bool) -> str:
        """End of the step. Returns what is still to be shown."""
        pending, self._pending = self._pending, ""
        asks = self._holding or pending.rstrip().rstrip(_CLOSERS).endswith("?")
        if called_tools and asks:
            self.dropped = True
            return ""
        return pending
