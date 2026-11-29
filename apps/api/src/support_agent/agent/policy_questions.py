"""Decide, before the model answers, that a message is a policy question.

The prompt tells the model to search the policies before answering one, but in production it
sometimes answered from earlier turns instead, mid-refund ("you can get a prorated refund or
cancel now"). Replies stream as they are generated, so an unsearched answer can't be caught
afterwards; instead, the orchestrator runs the search before the model's first call.

Deliberately narrow, because a search that finds nothing escalates in code: it needs both a
policy topic and a question about rules or options. Requests are left to the model, including
ones phrased as questions: "can I get a refund? My email is ..." must start the refund, not a
search that might escalate.
"""

from __future__ import annotations

import re

_TOPIC = re.compile(
    r"\b(refund\w*|polic(?:y|ies)|cancel\w*|downgrad\w*|upgrad\w*|renew\w*|plans?|pric\w*|"
    r"billing|credits?|sla|uptime|support hours|contracts?|export\w*|retention|privacy|gdpr|"
    r"security|trial)\b",
    re.IGNORECASE,
)
_ASKS_ABOUT_RULES = re.compile(
    r"\b(polic(?:y|ies)|options?|alternatives?|rules?|eligib\w*|allowed|possible|explain|"
    r"how (?:does|do|long|much|many)|what (?:are|happens|if)|is there|are there|"
    r"difference)\b",
    re.IGNORECASE,
)


def needs_policy_search(text: str) -> bool:
    return bool(_TOPIC.search(text) and _ASKS_ABOUT_RULES.search(text))
