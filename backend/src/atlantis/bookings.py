"""Validate a website booking and shape the stored record.

This module does not talk to AWS. The Lambda handler and the local server
both call it, then decide where the record goes.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SYDNEY = ZoneInfo("Australia/Sydney")

SUCCESS_MESSAGE = "Thanks. We have your details and will be in touch to confirm a time."
SAVE_FAILED_MESSAGE = "We could not save that booking. Please try again."
UNREADABLE_MESSAGE = "That booking could not be read."
TOO_LARGE_MESSAGE = "That booking is too large."

MAX_BODY_BYTES = 8_000
MAX_COMMENT_CHARS = 500
MAX_COMMENTS = 20
FIELDS = ("phone", "email", "suburb", "company_website")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BOOKING_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z#[0-9a-f]{32}$")
STATUSES = ("open", "complete")


class BookingRejected(Exception):
    """The visitor can correct this and try again."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def parse_body(raw: str, content_type: str) -> dict[str, str]:
    """Read a JSON object or a form body into the known fields."""
    if "application/json" in content_type.lower():
        return _parse_json(raw)
    return _parse_form(raw)


def accept_booking(fields: dict[str, str], now: datetime | None = None) -> dict[str, str] | None:
    """Return the item to store, or None when the honeypot caught a bot."""
    if fields.get("company_website", "").strip():
        return None

    phone = _clean(fields.get("phone", ""), 40)
    email = _clean(fields.get("email", ""), 254).lower()
    if not phone or not email:
        raise BookingRejected("Enter a phone number and an email address.")

    digits = re.sub(r"\D", "", phone)
    if not 8 <= len(digits) <= 15:
        raise BookingRejected("Enter a phone number we can call.")
    if not EMAIL_RE.match(email):
        raise BookingRejected("Enter an email address we can reply to.")

    suburb = _clean(fields.get("suburb", ""), 80)

    created = _utc(now)
    booking_id = uuid.uuid4().hex
    stamp = created.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    item = {
        "pk": "BOOKING",
        "sk": f"{stamp}#{booking_id}",
        "email": email,
        "phone": phone,
        "phone_digits": digits,
        "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "open",
        "comments": "[]",
    }
    if suburb:
        item["suburb"] = suburb
    return item


def describe_booking(booking: dict[str, str]) -> dict[str, object]:
    """Fields the admin list may show. Times are in Sydney."""
    created = datetime.strptime(booking["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    local = created.astimezone(SYDNEY)
    status = booking.get("status") or "open"
    if status not in STATUSES:
        status = "open"
    return {
        "id": booking.get("sk", ""),
        "received": local.strftime("%d %b %Y %H:%M %Z"),
        "phone": booking["phone"],
        "email": booking["email"],
        "suburb": booking.get("suburb", ""),
        "status": status,
        "comments": [
            {"at": _sydney_text(entry["at"]), "text": entry["text"]}
            for entry in _stored_comments(booking.get("comments", ""))
        ],
    }


def accept_update(raw: str) -> dict[str, str]:
    """Validate an admin note or status change. Does not read the stored booking."""
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError as error:
        raise BookingRejected(UNREADABLE_MESSAGE) from error
    if not isinstance(data, dict):
        raise BookingRejected(UNREADABLE_MESSAGE)

    booking_id = data.get("id", "")
    if not isinstance(booking_id, str) or not BOOKING_ID_RE.match(booking_id):
        raise BookingRejected("That booking was not found.")

    change = {"id": booking_id}
    if "status" in data and data.get("status") not in ("", None):
        status = data.get("status")
        if not isinstance(status, str) or status not in STATUSES:
            raise BookingRejected("That booking could not be updated.")
        change["status"] = status
    if "comment" in data and data.get("comment") not in ("", None):
        comment = data.get("comment")
        if not isinstance(comment, str):
            raise BookingRejected(UNREADABLE_MESSAGE)
        change["comment"] = _clean(comment, MAX_COMMENT_CHARS, "Enter a shorter note.")
        if not change["comment"]:
            del change["comment"]
    if "status" not in change and "comment" not in change:
        raise BookingRejected("Choose a status or enter a note.")
    return change


def next_booking_state(item: dict[str, str], change: dict[str, str], now: datetime | None = None) -> dict[str, str]:
    """Return the status and comment list to store on an existing booking."""
    comments = _stored_comments(item.get("comments", ""))
    if "comment" in change:
        if len(comments) >= MAX_COMMENTS:
            raise BookingRejected("That booking already has 20 notes.")
        comments.append({"at": _utc(now).strftime("%Y-%m-%dT%H:%M:%SZ"), "text": change["comment"]})
    status = change.get("status", item.get("status") or "open")
    if status not in STATUSES:
        raise BookingRejected("That booking could not be updated.")
    return {"status": status, "comments": json.dumps(comments, ensure_ascii=True)}


def alert_text(booking: dict[str, str]) -> str:
    """Plain-text admin alert. Times are shown in Sydney."""
    created = datetime.strptime(booking["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    local = created.astimezone(SYDNEY)
    lines = [
        "New website booking.",
        "",
        f"Phone: {booking['phone']}",
        f"Email: {booking['email']}",
    ]
    if booking.get("suburb"):
        lines.append(f"Suburb: {booking['suburb']}")
    lines.extend(["", f"Received: {local.strftime('%d %b %Y %H:%M %Z')}"])
    return "\n".join(lines)


def browser_page(message: str) -> str:
    """A tiny result page for a browser that posted the form without script."""
    safe = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        "<!DOCTYPE html><html lang=\"en-AU\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>Atlantis Water Filtration</title></head><body>"
        f"<p>{safe}</p><p><a href=\"/\">Back to home</a></p></body></html>"
    )


def _stored_comments(raw: str) -> list[dict[str, str]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    comments = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        text = entry.get("text")
        stamp = entry.get("at")
        if isinstance(text, str) and text and isinstance(stamp, str) and stamp:
            comments.append({"at": stamp, "text": text})
    return comments


def _sydney_text(stamp: str) -> str:
    try:
        created = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return stamp
    return created.astimezone(SYDNEY).strftime("%d %b %Y %H:%M %Z")


def _parse_json(raw: str) -> dict[str, str]:
    import json

    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError as error:
        raise BookingRejected(UNREADABLE_MESSAGE) from error
    if not isinstance(data, dict):
        raise BookingRejected(UNREADABLE_MESSAGE)
    return {key: _as_text(data.get(key, "")) for key in FIELDS}


def _parse_form(raw: str) -> dict[str, str]:
    from urllib.parse import parse_qs

    try:
        parsed = parse_qs(raw, keep_blank_values=True, strict_parsing=False, encoding="utf-8", errors="strict")
    except ValueError as error:
        raise BookingRejected(UNREADABLE_MESSAGE) from error
    return {key: (parsed.get(key) or [""])[0] for key in FIELDS}


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BookingRejected(UNREADABLE_MESSAGE)
    return str(value)


def _clean(value: str, limit: int, limit_message: str = "One of the fields is too long.") -> str:
    if any(ord(character) < 32 for character in value):
        raise BookingRejected(UNREADABLE_MESSAGE)
    text = " ".join(value.split())
    if len(text) > limit:
        raise BookingRejected(limit_message)
    return text


def _utc(now: datetime | None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)
