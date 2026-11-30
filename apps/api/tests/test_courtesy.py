"""Thanks and goodbyes get a reply from code, no model call (see agent/courtesy.py)."""

import pytest

from support_agent.agent.courtesy import courtesy_reply, is_courtesy


@pytest.mark.parametrize(
    "text",
    [
        # production: each of these got "I'm sorry, but I can't help with that."
        "Thanks, Elder Shield.",
        "Thanks, I appreciate it.",
        "I will say thank you, I appreciate it.",
        "Thank you so much!",
        "Thanks for your help!",
        "ok thanks bye",
        "Have a good day.",
    ],
)
def test_thanks_and_goodbyes(text: str) -> None:
    assert is_courtesy(text)


@pytest.mark.parametrize(
    "text",
    [
        "Thanks, but I still need a refund.",
        "Thank you. Can you check my invoice?",
        "Thanks! What's the refund policy?",
        "thanks, please cancel my plan",
        "Why can't you help with that?",
        "Hi, I need a refund.",
        "",
        "Thanks " * 13,  # long messages go to the model
    ],
)
def test_anything_more_goes_to_the_model(text: str) -> None:
    assert not is_courtesy(text)


def test_replies() -> None:
    assert courtesy_reply("Thanks!", "voice").startswith("You're welcome!")
    assert "great day" in courtesy_reply("ok bye", "chat")
