"""Which messages must be answered from a fresh policy search (see agent/policy_questions.py)."""

import pytest

from support_agent.agent.policy_questions import needs_policy_search


@pytest.mark.parametrize(
    "text",
    [
        # from production voice sessions
        "If I don't want a full refund, what are the other options?",
        "Okay, can you explain to me what's going on with the refund policy?",
        "How long does a refund take?",
        "Is there a way to downgrade instead of cancelling?",
        "What happens to my data if I cancel?",
        "What's the difference between the Pro and Business plans?",
    ],
)
def test_policy_questions_require_a_search(text: str) -> None:
    assert needs_policy_search(text)


@pytest.mark.parametrize(
    "text",
    [
        "Hey, can you help me with the refund?",  # a request: the model asks for details
        "I was charged $45 but stopped using Driftwood, can I get a refund? My email is a@b.co",
        "Yes, please refund that amount.",
        "It was 1881. bob at sign chenlabs.example was an email.",
        "I'd like a full refund of my annual plan.",
        "What is my plan?",  # about the account, not the rules
        "Can I talk to a human?",
        "hi",
    ],
)
def test_requests_and_small_talk_are_left_to_the_model(text: str) -> None:
    assert not needs_policy_search(text)
