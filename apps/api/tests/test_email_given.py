"""verify_identity only accepts an email the customer actually gave (see tools/identity.py)."""

import pytest

from support_agent.tools.identity import email_was_given, normalize_invoice_id


@pytest.mark.parametrize(
    ("email", "said"),
    [
        ("alice@northpeak.example", "My email is alice@northpeak.example, card 4242"),
        # spoken forms, as speech recognition wrote them in production
        ("bob@chenlabs.example", "It was 1881. bob at sign chenlabs.example was an email."),
        ("bob@chenlabs.example", "Bob at sign Chen Labs dot example."),
        ("alice@northpeak.example", "okay it's alice at sign north peak dot example"),
        ("alice@northpeak.example", "Alice at northpeak dot example"),
        ("first_last@corp.example", "first underscore last at corp dot example"),
        # production: "at sign" heard as "add sign"
        ("carla@lumenhealth.example", "Carla with C like circle, add sign, lumenhealth.example."),
        # production: dictated in pieces over several messages, with corrections
        (
            "carla@lumenhealth.example",
            "Oh, Carla, we'd see. And it's going to be Lumen Health, that example.\n"
            "No, no, no. Karla Witsi, not Kay.\n"
            "Bro, no, Carla with C like circle.",
        ),
    ],
)
def test_emails_the_customer_said(email: str, said: str) -> None:
    assert email_was_given(email, said)


@pytest.mark.parametrize(
    "said",
    [
        # production: only a hint and the card digits; the model filled in the rest
        "Actually, I don't remember my email, but it was something about Alice with Norsepik. "
        "And actually, four digits would be 4242.",
        "I'm Alice from Northpeak, card 4242",
        "alice",
        "",
    ],
)
def test_names_and_hints_are_not_an_email(said: str) -> None:
    assert not email_was_given("alice@northpeak.example", said)


@pytest.mark.parametrize(
    "spoken",
    # non-breaking hyphens on purpose: models typeset ids that way and customers paste them back
    ["INV202610107", "inv 2026 10107", "INV-2026-10107", "INV‑2026‑10107", " INV 2026-10107 "],  # noqa: RUF001
)
def test_invoice_numbers_without_dashes_are_understood(spoken: str) -> None:
    assert normalize_invoice_id(spoken) == "INV-2026-10107"
