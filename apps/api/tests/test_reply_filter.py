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


# --- questions from a step that also calls a tool -------------------------------------------

from support_agent.agent.reply_filter import HoldQuestions  # noqa: E402

# From production: the model asked for the email and verified with it in the same step.
ASK_AND_ACT = "Got it. Could you please state the full email address you use for your account?"


def hold(chunks: list[str], *, called_tools: bool) -> tuple[str, HoldQuestions]:
    h = HoldQuestions()
    shown = "".join(h.feed(c) for c in chunks) + h.flush(called_tools=called_tools)
    return shown, h


@pytest.mark.parametrize("chunks", [[ASK_AND_ACT], *every_split(ASK_AND_ACT)])
def test_a_question_is_withheld_when_the_step_calls_a_tool(chunks: list[str]) -> None:
    shown, h = hold(chunks, called_tools=True)
    assert shown == "Got it. " and h.dropped


@pytest.mark.parametrize("chunks", [[ASK_AND_ACT], *every_split(ASK_AND_ACT)])
def test_a_question_is_shown_when_the_step_only_asks(chunks: list[str]) -> None:
    shown, h = hold(chunks, called_tools=False)
    assert shown == ASK_AND_ACT and not h.dropped


def test_text_is_released_a_sentence_at_a_time() -> None:
    h = HoldQuestions()
    assert h.feed("Thanks, Bob. Your refund") == "Thanks, Bob. "
    assert h.feed(" is on its way.\n\nAnything") == "Your refund is on its way.\n\n"
    assert h.flush(called_tools=False) == "Anything"


def test_statements_before_a_tool_call_are_kept() -> None:
    shown, h = hold(["Let me check that for you."], called_tools=True)
    assert shown == "Let me check that for you." and not h.dropped


def test_everything_after_a_question_waits_for_the_end_of_the_step() -> None:
    h = HoldQuestions()
    assert h.feed("Is that right? I'll process it now. ") == ""
    assert h.flush(called_tools=True) == "" and h.dropped
