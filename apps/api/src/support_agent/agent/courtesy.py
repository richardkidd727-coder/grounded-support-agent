"""Thanks and goodbyes are answered without a model call.

Seen live: "Thanks, I appreciate it" got "I'm sorry, but I can't help with that." three times,
the stock refusal of the fallback model (gpt-oss-20b), which read the off-topic rule too
broadly. A thank-you also shouldn't spend a model call when the free tier allows about three a
minute. So a message that is only thanks or a goodbye gets a fixed, warm reply from code.

Deliberately narrow: anything with a question, a request or a "but" goes to the model, so
"thanks, but I still need a refund" is handled normally.
"""

from __future__ import annotations

import re

from support_agent.events.schema import Mode

_COURTESY = re.compile(
    r"\b(thanks?|thank you|thx|cheers|appreciate|bye|goodbye|good night|have a (?:good|nice))\b",
    re.IGNORECASE,
)
_MORE_THAN_COURTESY = re.compile(
    r"\?|\b(but|however|although|still|need|want|can|could|would|will you|please|help me|how|"
    r"what|why|when|where|which|refund|cancel|invoice|charge|account|email|card|ticket)\b",
    re.IGNORECASE,
)
_MAX_WORDS = 12


def is_courtesy(text: str) -> bool:
    words = text.split()
    return (
        0 < len(words) <= _MAX_WORDS
        and bool(_COURTESY.search(text))
        and not _MORE_THAN_COURTESY.search(text)
    )


def courtesy_reply(text: str, mode: Mode) -> str:
    if re.search(r"\b(bye|goodbye|good night|have a (?:good|nice))\b", text, re.IGNORECASE):
        return "Thanks for contacting Driftwood. Have a great day!"
    if mode == "voice":
        return "You're welcome! Is there anything else I can help you with?"
    return "You're welcome! Is there anything else I can help with?"
