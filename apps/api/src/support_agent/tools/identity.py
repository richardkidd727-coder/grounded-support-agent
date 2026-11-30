"""verify_identity - the gate in front of every account-specific tool."""

from __future__ import annotations

import re
import secrets
from datetime import timedelta
from typing import Annotated, Any, Self

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from support_agent.crm import repository as repo
from support_agent.crm.policy import (
    ACCOUNT_LOCK_FAILURES,
    ACCOUNT_LOCK_WINDOW,
    MAX_VERIFICATION_ATTEMPTS,
)
from support_agent.tools.base import ErrorKind, Tool, ToolContext, ToolError, ToolInput, ToolOutput

INVOICE_ID_PATTERN = r"(?i)^INV-\d{4}-\d{5}$"
# Models like to typeset ids with non-breaking or en dashes; customers paste them back.
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")


def _letters_and_digits(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


_DIGIT_WORDS = {
    word: str(i)
    for i, word in enumerate(
        ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    )
}


def number_was_given(number: str, customer_text: str) -> bool:
    """Did the customer say this number (card digits, invoice digits)? Spoken digit words count
    ("four two four two"), and spaces or dashes between digits are ignored ("INV 2026 10107")."""
    text = re.sub(
        r"\b(zero|one|two|three|four|five|six|seven|eight|nine)\b",
        lambda m: _DIGIT_WORDS[m[1].lower()],
        customer_text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"(?<=\d)[\s-]+(?=\d)", "", text)
    return re.search(rf"(?<!\d){re.escape(number)}(?!\d)", text) is not None


def email_was_given(email: str, customer_text: str) -> bool:
    """Did the customer say every part of this email (name, domain, ending)?

    Part by part, not as one phrase: people dictate an email in pieces and correct themselves
    ("Carla with C like circle", then "Lumen Health, that example"), and speech recognition
    garbles the joining words ("add sign"). Letters and digits only, so "Lumen Health" matches
    lumenhealth. But "something about Alice with Norsepik" never says northpeak or example.
    """
    said = _letters_and_digits(customer_text)
    parts = [p for p in re.split(r"[^a-z0-9]+", email.lower()) if p]
    return bool(parts) and all(part in said for part in parts)


# Speech recognition drops or replaces the dashes: "INV202610107", "INV 2026 10107".
_LOOSE_INVOICE_ID = re.compile(r"(?i)^\s*INV[\s-]*(\d{4})[\s-]*(\d{5})\s*$")


def normalize_invoice_id(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    value = value.translate(_DASHES)
    loose = _LOOSE_INVOICE_ID.match(value)
    return f"INV-{loose[1]}-{loose[2]}" if loose else value.strip().upper()


InvoiceId = Annotated[
    str, BeforeValidator(normalize_invoice_id), StringConstraints(pattern=INVOICE_ID_PATTERN)
]


class VerifyIdentityInput(ToolInput):
    email: str = Field(
        min_length=3,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+$",
        description="The email address the customer signs in with.",
    )
    card_last4: str | None = Field(
        default=None, pattern=r"^\d{4}$", description="Last 4 digits of the card on file."
    )
    invoice_id: InvoiceId | None = Field(
        default=None,
        description="An invoice number from the last 12 months (format INV-YYYY-NNNNN).",
    )

    @model_validator(mode="after")
    def _at_least_one_factor(self) -> Self:
        if self.card_last4 is None and self.invoice_id is None:
            raise ValueError("provide card_last4 or invoice_id (or both)")
        return self


class VerifyIdentityOutput(ToolOutput):
    verified: bool
    customer_name: str | None = None
    attempts_remaining: int
    message: str


class VerifyIdentity(Tool[VerifyIdentityInput, VerifyIdentityOutput]):
    name = "verify_identity"
    label = "Verifying identity..."
    description = (
        "Verify who the customer is. Required before discussing account details, looking up the "
        "account, issuing refunds or changing account fields. Needs the sign-in email plus a "
        "second factor: the last 4 digits of the card on file and/or an invoice number from the "
        "last 12 months (every factor given must match). Never ask for full card numbers, "
        "passwords or 2FA codes. After 3 failed attempts in a conversation, or repeated failures "
        "for the same email, verification is locked and you must create an escalation ticket "
        "(category security)."
    )
    input_model = VerifyIdentityInput
    output_model = VerifyIdentityOutput

    async def run(self, args: VerifyIdentityInput, ctx: ToolContext) -> VerifyIdentityOutput:
        auth = ctx.auth
        if auth.customer_id is not None:
            # One conversation, one account. Seen live: verified as Carla, the customer asked
            # about "another user" and the agent verified Frank in the same conversation, so its
            # next actions - refunds included - silently applied to a different account.
            async with ctx.deps.db.engine.connect() as conn:
                current = await repo.get_customer(conn, auth.customer_id)
            if current is not None and current.email == args.email.strip().lower():
                return VerifyIdentityOutput(
                    verified=True,
                    customer_name=current.name,
                    attempts_remaining=MAX_VERIFICATION_ATTEMPTS - auth.failed_attempts,
                    message=f"Already verified as {current.name}.",
                )
            raise ToolError(
                ErrorKind.INVALID_ARGUMENTS,
                f"This conversation is verified as {auth.customer_name}, and one conversation "
                "handles one account. Ask the customer to start a new conversation to get help "
                "with another account.",
            )
        if auth.failed_attempts >= MAX_VERIFICATION_ATTEMPTS:
            raise ToolError(
                ErrorKind.VERIFICATION_LOCKED,
                "Identity verification is locked after 3 failed attempts in this conversation. "
                "Do not try again. Create an escalation ticket with category security.",
            )

        if ctx.customer_text is not None:
            # Every detail has to come from the customer; a refusal is not a failed attempt.
            # Seen live: from "something about Alice with Norsepik" plus her card digits, the
            # model filled in alice@northpeak.example itself, and that verified. And with only
            # an invoice number given, the model sent card digits "1234" that nobody said,
            # spending one of the real customer's attempts.
            said = ctx.customer_text
            if not email_was_given(args.email, said):
                raise ToolError(
                    ErrorKind.INVALID_ARGUMENTS,
                    "The customer has not said this email address. Do not guess, complete or "
                    "correct an email: ask the customer for their full sign-in email.",
                )
            for detail, digits in (
                ("card digits", args.card_last4),
                ("invoice number", re.sub(r"\D", "", args.invoice_id or "") or None),
            ):
                if digits is not None and not number_was_given(digits, said):
                    raise ToolError(
                        ErrorKind.INVALID_ARGUMENTS,
                        f"The customer has not given these {detail}. Never make up a "
                        f"verification detail: use only what the customer said, or ask them.",
                    )
        now = ctx.clock()
        key = repo.email_key(args.email)
        async with ctx.deps.db.engine.begin() as conn:
            await repo.lock_verification(conn, key)
            failures = await repo.recent_verification_failures(
                conn, key, since=now - ACCOUNT_LOCK_WINDOW
            )
            if failures >= ACCOUNT_LOCK_FAILURES:
                # Checked before the factors, so even correct details are refused: otherwise
                # guessing would simply continue. Emails with no account lock the same way.
                raise ToolError(
                    ErrorKind.VERIFICATION_LOCKED,
                    "Identity verification for these details is temporarily locked after "
                    "repeated failed attempts. Do not try again. Create an escalation ticket "
                    "with category security; a human agent will verify the customer.",
                )
            customer = await repo.find_customer_by_email(conn, args.email)
            matched = False
            if customer is not None:
                # Every factor supplied must match: giving more can only make it stricter.
                matched = True
                if args.card_last4 is not None:
                    matched = customer.card_last4 is not None and secrets.compare_digest(
                        customer.card_last4, args.card_last4
                    )
                if matched and args.invoice_id is not None:
                    matched = await repo.invoice_belongs_to(
                        conn, args.invoice_id, customer.id, since=now - timedelta(days=365)
                    )
            if customer is None or not matched:
                await repo.record_verification_failure(conn, key, ctx.session_id, now)
            else:
                await repo.clear_verification_failures(conn, key)

        if customer is None or not matched:
            auth.failed_attempts += 1
            remaining = MAX_VERIFICATION_ATTEMPTS - auth.failed_attempts
            # Same message whether or not the email exists: never confirm account existence.
            message = "The details provided do not match our records."
            if remaining == 0:
                message += " Verification is now locked: create an escalation ticket (security)."
            return VerifyIdentityOutput(
                verified=False, attempts_remaining=remaining, message=message
            )

        auth.customer_id = customer.id
        auth.customer_name = customer.name
        auth.tier = customer.tier
        return VerifyIdentityOutput(
            verified=True,
            customer_name=customer.name,
            attempts_remaining=MAX_VERIFICATION_ATTEMPTS - auth.failed_attempts,
            message=f"Identity verified for {customer.name}.",
        )
