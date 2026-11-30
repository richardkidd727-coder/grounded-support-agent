"""Output guard: catch reference numbers the model invented.

Observed live with two different models: told to escalate, the model *said* it had opened a
ticket and quoted a plausible id ("Ticket ID: INC-20231126-0012") without ever calling the tool.
The customer would wait for a ticket that does not exist. Prompting reduces this but cannot
guarantee it, so the final reply is checked: any ticket/case reference that no tool produced in
this conversation is treated as invented (the orchestrator then opens a real ticket and corrects
the reply).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# Hyphen variants models like to typeset ids with (non-breaking, en/em dash, minus).
_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2212"
_DASH_CLASS = "-" + _DASHES
_NORMALISE = str.maketrans(dict.fromkeys(_DASHES, "-"))

# A reference = letters, a dash, then digits/letters - e.g. TCK-123456, INC-2023-0012, CASE-42A.
_ID = rf"[A-Z]{{2,6}}[{_DASH_CLASS}][0-9][0-9A-Z{_DASH_CLASS}]{{1,}}"
# ...that the reply presents as a ticket/case/reference, or that uses our own ticket prefix.
_CLAIMED = re.compile(
    rf"(?i:\b(?:ticket|case|reference|incident|request)\b)[^\n]{{0,40}}?\b({_ID})"
)
_OUR_FORMAT = re.compile(rf"\bTCK[{_DASH_CLASS}]\d+\b")


def normalise(ref: str) -> str:
    return ref.translate(_NORMALISE).upper().rstrip(".-")


_ANY_ID = re.compile(rf"\b{_ID}")
_INVOICE = re.compile(r"^INV-")  # invoices are the customer's data, never a reference we issue


def references_in(text: str) -> set[str]:
    found = {m.group(1) for m in _CLAIMED.finditer(text)} | set(_OUR_FORMAT.findall(text))
    return {normalise(r) for r in found if not _INVOICE.match(normalise(r))}


def invented_references(reply: str, evidence: Iterable[str]) -> list[str]:
    """References cited in `reply` that appear nowhere in `evidence` (tool results, history).

    Any id-shaped token in the evidence counts as known, however it was phrased there. Seen live:
    "the refund request for invoice INV-2026-10107" read as a claimed reference, and the invoice
    (which the customer gave and the account profile listed) was "corrected" as invented.
    """
    known = set()
    for item in evidence:
        known |= {normalise(r) for r in _ANY_ID.findall(item)}
    return sorted(r for r in references_in(reply) if r not in known)


# The reply says it will open, or has opened, a ticket / escalation.
# Narrow on purpose: "let me submit this refund" must not open a ticket.
# Models often write a curly apostrophe (U+2019) in "I'll", so both kinds are accepted.
_PROMISE = re.compile(
    r"(?i)\b(?:i['’]ll|i will|let me|i['’]m going to|i am going to|i['’]m|i am)\s+(?:now\s+)?"  # noqa: RUF001
    r"(?:(?:open|opening|create|creating|raise|raising|file|filing)\b[^.!?\n]{0,40}?"
    r"\b(?:ticket|case|escalation)\b|(?:escalate|escalating)\b)"
)
_CLAIM = re.compile(
    r"(?i)\b(?:i['’]ve|i have|i)\s+(?:just\s+)?"  # noqa: RUF001
    r"(?:(?:opened|created|raised|filed)\b[^.!?\n]{0,40}?\b(?:ticket|case|escalation)\b"
    r"|escalated\b)"
)


def promises_a_ticket(reply: str, *, ticket_seen_before: bool) -> bool:
    """Does the reply promise a ticket ("I'll open an escalation ticket"), or claim one when
    none exists yet in the conversation? Seen live: "I'll open an escalation ticket so our team
    can locate the invoice" with no tool call - the customer would wait for nothing."""
    if _PROMISE.search(reply):
        return True
    return bool(_CLAIM.search(reply)) and not ticket_seen_before
