"""The filter that keeps only the first message of a model reply (see agent/reply_filter.py)."""

import pytest

from support_agent.agent.reply_filter import FirstMessageOnly

# From a production voice turn: the model asked, then answered its own question.
GLUED = (
    "Got it. Could you tell me the invoice number you'd like refunded?Sure thing, just the "
    "invoice ID (like INV-2026-12345) and the exact amount you want refunded."
)


def stream(chunks: list[str]) -> tuple[str, FirstMessageOnly]:
    f = FirstMessageOnly()
    shown = "".join(f.feed(c) for c in chunks) + f.flush()
    return shown, f


def every_split(text: str) -> list[list[str]]:
    return [[text[:i], text[i:]] for i in range(1, len(text))]


def test_a_glued_second_message_is_dropped() -> None:
    shown, f = stream([GLUED])
    assert shown == "Got it. Could you tell me the invoice number you'd like refunded?"
    assert f.cut and f.text == shown


@pytest.mark.parametrize("chunks", every_split(GLUED))
def test_the_join_is_found_wherever_the_chunks_split(chunks: list[str]) -> None:
    shown, _ = stream(chunks)
    assert shown.endswith("refunded?") and "Sure" not in shown


def test_text_before_the_join_streams_without_waiting() -> None:
    f = FirstMessageOnly()
    assert f.feed("Got it. Could you tell me") == "Got it. Could you tell me"
    assert f.feed(" the invoice number?") == " the invoice number"  # "?" held: a join may follow
    assert f.feed(" Thanks") == "? Thanks"  # a space: not a join


@pytest.mark.parametrize(
    "text",
    [
        "Your refund of $45.50 is on its way. Anything else?",
        "We're based in the U.S.A and support every region.",
        "Email bob@chenlabs.example or call us.",
        "Version 3.5 fixed it! Try again.",
        "Thanks.\n\nNext, open Settings.",
        "Done.",
        "Okay… let me check.",
    ],
)
def test_ordinary_text_is_untouched(text: str) -> None:
    for chunks in [[text], *every_split(text)]:
        shown, f = stream(chunks)
        assert shown == text and not f.cut


def test_nothing_is_shown_after_the_cut() -> None:
    f = FirstMessageOnly()
    f.feed("Which invoice?Sure. ")
    assert f.feed("Whenever you're ready.") == "" and f.flush() == ""


SPACED = "Could you tell me the full email, like alice@... ?Okay, please provide the full email."


@pytest.mark.parametrize("chunks", [[SPACED], *every_split(SPACED)])
def test_a_join_after_a_space_is_found_too(chunks: list[str]) -> None:
    shown, f = stream(chunks)
    assert shown == "Could you tell me the full email, like alice@... ?" and f.cut


# Every form seen live: the end can follow a bracket, a space, or mix in closing quotes.
@pytest.mark.parametrize(
    ("text", "kept"),
    [
        (
            "Could you confirm the exact email, in the format name@domain.com (or .net, .org, "
            "etc.)?Sure thing, just let me know the full email address.",
            "Could you confirm the exact email, in the format name@domain.com (or .net, .org, "
            "etc.)?",
        ),
        (
            "See (Refund Policy > Pro plan).Next, pick an invoice.",
            "See (Refund Policy > Pro plan).",
        ),
        ('You said "yes."Then I asked again.', 'You said "yes."'),
    ],
)
def test_every_join_form_seen_live_is_cut(text: str, kept: str) -> None:
    for chunks in [[text], *every_split(text)]:
        shown, f = stream(chunks)
        assert shown == kept and f.cut
