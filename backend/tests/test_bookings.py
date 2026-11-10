from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest
from botocore.exceptions import ClientError

from atlantis.bookings import (
    SUCCESS_MESSAGE,
    BookingRejected,
    accept_booking,
    accept_update,
    alert_text,
    describe_booking,
    next_booking_state,
    parse_body,
)
from atlantis.static_site import make_server

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend" / "lambda" / "booking"))

import booking_handler  # noqa: E402


NOW = datetime(2026, 11, 10, 0, 30, tzinfo=timezone.utc)


def _fields(**overrides: str) -> dict[str, str]:
    fields = {
        "phone": "0412 345 678",
        "email": "Visitor@Example.com",
        "suburb": "Newtown",
        "company_website": "",
    }
    fields.update(overrides)
    return fields


def test_valid_booking_shapes_the_item() -> None:
    item = accept_booking(_fields(), now=NOW)
    assert item is not None
    assert item["pk"] == "BOOKING"
    assert item["sk"].startswith("2026-11-10T00:30:00.000000Z#")
    assert item["email"] == "visitor@example.com"
    assert item["phone"] == "0412 345 678"
    assert item["phone_digits"] == "0412345678"
    assert item["suburb"] == "Newtown"
    assert item["status"] == "open"
    assert item["comments"] == "[]"
    assert "water_source" not in item
    assert "preferred_time" not in item
    assert "ip" not in item


def test_blank_optional_fields_are_omitted() -> None:
    item = accept_booking(_fields(suburb="  "), now=NOW)
    assert item is not None
    assert "suburb" not in item


def test_honeypot_is_not_stored() -> None:
    assert accept_booking(_fields(company_website="https://spam.example")) is None


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"phone": "", "email": ""}, "Enter a phone number and an email address."),
        ({"phone": "123"}, "Enter a phone number we can call."),
        ({"phone": "1" * 16}, "Enter a phone number we can call."),
        ({"email": "not-an-email"}, "Enter an email address we can reply to."),
        ({"suburb": "x" * 81}, "One of the fields is too long."),
        ({"phone": "0412\n345 678"}, "That booking could not be read."),
    ],
)
def test_invalid_bookings_are_rejected(overrides: dict[str, str], message: str) -> None:
    with pytest.raises(BookingRejected) as error:
        accept_booking(_fields(**overrides), now=NOW)
    assert error.value.message == message
    assert "0412" not in error.value.message
    assert "example.com" not in error.value.message


def test_alert_uses_sydney_time() -> None:
    item = accept_booking(_fields(), now=NOW)
    assert item is not None
    text = alert_text(item)
    assert "Phone: 0412 345 678" in text
    assert "Email: visitor@example.com" in text
    assert "10 Nov 2026 11:30" in text


def test_json_and_form_bodies_parse() -> None:
    raw = json.dumps({"phone": "0291234567", "email": "a@b.co", "extra": "ignored"})
    assert parse_body(raw, "application/json")["phone"] == "0291234567"
    form = "phone=0291234567&email=a%40b.co&company_website="
    assert parse_body(form, "application/x-www-form-urlencoded")["email"] == "a@b.co"


class _Table:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def put_item(self, **kwargs):  # noqa: ANN003
        self.items.append(kwargs)


class _Mail:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[dict] = []
        self.fail = fail

    def send_email(self, **kwargs):  # noqa: ANN003
        if self.fail:
            raise ClientError({"Error": {"Code": "MessageRejected", "Message": "no"}}, "SendEmail")
        self.calls.append(kwargs)


def _event(body: dict) -> dict:
    return {
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }


def test_handler_stores_and_alerts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    monkeypatch.setenv("NOTIFY_EMAIL", "admin@example.com")
    table = _Table()
    mail = _Mail()
    result = booking_handler.handle(_event(_fields()), table=table, mailer=mail, now=NOW)
    assert result["statusCode"] == 201
    body = json.loads(result["body"])
    assert body["message"] == SUCCESS_MESSAGE
    assert "visitor@example.com" not in result["body"]
    assert table.items[0]["TableName"] == "atlantis-filtration-bookings"
    assert table.items[0]["Item"]["email"] == {"S": "visitor@example.com"}
    assert mail.calls[0]["Source"] == "admin@example.com"
    assert mail.calls[0]["Destination"]["ToAddresses"] == ["admin@example.com"]


def test_handler_alerts_every_configured_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    monkeypatch.setenv("NOTIFY_EMAIL", "first@example.com, second@example.com")
    mail = _Mail()
    result = booking_handler.handle(_event(_fields()), table=_Table(), mailer=mail, now=NOW)
    assert result["statusCode"] == 201
    assert [call["Source"] for call in mail.calls] == ["first@example.com", "first@example.com"]
    assert [call["Destination"]["ToAddresses"] for call in mail.calls] == [
        ["first@example.com"],
        ["second@example.com"],
    ]


def test_handler_rejects_without_writing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    table = _Table()
    mail = _Mail()
    result = booking_handler.handle(_event(_fields(email="nope")), table=table, mailer=mail, now=NOW)
    assert result["statusCode"] == 400
    assert table.items == []
    assert mail.calls == []


def test_honeypot_returns_success_without_writing() -> None:
    table = _Table()
    result = booking_handler.handle(
        _event(_fields(company_website="filled")),
        table=table,
        mailer=_Mail(),
        now=NOW,
    )
    assert result["statusCode"] == 200
    assert table.items == []


def test_missing_admin_address_still_saves(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    monkeypatch.delenv("NOTIFY_EMAIL", raising=False)
    table = _Table()
    mail = _Mail()
    result = booking_handler.handle(_event(_fields()), table=table, mailer=mail, now=NOW)
    assert result["statusCode"] == 201
    assert table.items
    assert mail.calls == []


def test_mail_failure_still_returns_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    monkeypatch.setenv("NOTIFY_EMAIL", "admin@example.com")
    table = _Table()
    result = booking_handler.handle(_event(_fields()), table=table, mailer=_Mail(fail=True), now=NOW)
    assert result["statusCode"] == 201
    assert table.items


def test_admin_list_requires_the_admin_group(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    item = accept_booking(_fields(), now=NOW)
    assert item is not None
    described = describe_booking(item)
    assert described["received"] == "10 Nov 2026 11:30 AEDT"
    assert "phone_digits" not in described

    class _Lister:
        def __init__(self) -> None:
            self.called = False

        def query(self, **kwargs):  # noqa: ANN003 - boto shape
            self.called = True
            assert kwargs["ScanIndexForward"] is False
            assert kwargs["ExpressionAttributeValues"] == {":pk": {"S": "BOOKING"}}
            return {"Items": [{key: {"S": value} for key, value in item.items()}]}

    denied = _Lister()
    result = booking_handler.handle(_get("visitors"), table=denied)
    assert result["statusCode"] == 401
    assert denied.called is False
    assert "0412" not in result["body"]

    allowed = _Lister()
    result = booking_handler.handle(_get("admin"), table=allowed)
    body = json.loads(result["body"])
    assert result["statusCode"] == 200
    assert body["bookings"] == [described]
    assert "phone_digits" not in result["body"]
    assert "sk" not in result["body"]

    grouped = _Lister()
    result = booking_handler.handle(_get("[admin]"), table=grouped)
    assert result["statusCode"] == 200


def test_admin_can_add_a_note_and_mark_complete(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKING_TABLE", "atlantis-filtration-bookings")
    item = accept_booking(_fields(), now=NOW)
    assert item is not None
    change = accept_update(json.dumps({"id": item["sk"], "comment": "Called back", "status": "complete"}))
    stored = next_booking_state(item, change, now=NOW)
    assert stored["status"] == "complete"
    assert json.loads(stored["comments"])[0]["text"] == "Called back"

    class _Store:
        def __init__(self) -> None:
            self.reads = 0
            self.updated = None

        def get_item(self, **kwargs):  # noqa: ANN003 - boto shape
            self.reads += 1
            if kwargs["Key"]["sk"]["S"] != item["sk"]:
                return {}
            return {"Item": {key: {"S": value} for key, value in item.items()}}

        def update_item(self, **kwargs):  # noqa: ANN003 - boto shape
            self.updated = kwargs

    denied = _Store()
    result = booking_handler.handle(_update(item["sk"], "visitors"), table=denied, now=NOW)
    assert result["statusCode"] == 401
    assert denied.reads == 0
    assert "Called" not in result["body"]

    allowed = _Store()
    result = booking_handler.handle(_update(item["sk"], "admin"), table=allowed, now=NOW)
    assert result["statusCode"] == 200
    assert allowed.updated is not None
    assert allowed.updated["ExpressionAttributeValues"][":status"] == {"S": "complete"}
    assert "Called back" not in result["body"]

    missing = _Store()
    result = booking_handler.handle(
        _update("2026-11-10T00:30:00.000000Z#" + "ab" * 16, "admin", comment="Nope"),
        table=missing,
        now=NOW,
    )
    assert result["statusCode"] == 400
    assert missing.updated is None
    assert "Nope" not in result["body"]

    with pytest.raises(BookingRejected) as error:
        accept_update(json.dumps({"id": item["sk"], "status": "cancelled"}))
    assert "cancelled" not in error.value.message

    full = dict(item)
    full["comments"] = json.dumps([{"at": "2026-11-10T00:30:00Z", "text": str(index)} for index in range(20)])
    with pytest.raises(BookingRejected) as error:
        next_booking_state(full, {"comment": "one more"}, now=NOW)
    assert error.value.message == "That booking already has 20 notes."


def _update(booking_id: str, groups: str, comment: str = "Called back") -> dict:
    return {
        "headers": {"content-type": "application/json"},
        "body": json.dumps({"id": booking_id, "comment": comment, "status": "complete"}),
        "requestContext": {
            "http": {"method": "POST", "path": "/api/bookings/update"},
            "authorizer": {"jwt": {"claims": {"cognito:groups": groups}}},
        },
    }


def _get(groups: str) -> dict:
    return {
        "requestContext": {
            "http": {"method": "GET"},
            "authorizer": {"jwt": {"claims": {"cognito:groups": groups}}},
        }
    }


def test_local_server_saves_a_booking_and_rejects_a_bad_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destination = tmp_path / "bookings.jsonl"
    monkeypatch.setenv("ATLANTIS_BOOKING_FILE", str(destination))
    server = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        payload = json.dumps(
            {"phone": "0400 000 000", "email": "booking-test@example.com", "suburb": "Newtown"}
        ).encode()
        request = Request(
            f"http://127.0.0.1:{port}/api/bookings",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=5) as response:
            body = json.loads(response.read().decode("utf-8"))
            assert response.status == 201
            assert body["message"] == SUCCESS_MESSAGE
            assert "booking-test@example.com" not in json.dumps(body)

        saved = destination.read_text(encoding="utf-8")
        assert "booking-test@example.com" in saved
        assert "0400000000" in saved

        with urlopen(f"http://127.0.0.1:{port}/api/bookings", timeout=5) as response:
            listed = json.loads(response.read().decode("utf-8"))
            assert response.status == 200
            assert listed["bookings"][0]["email"] == "booking-test@example.com"
            assert listed["bookings"][0]["suburb"] == "Newtown"
            assert listed["bookings"][0]["status"] == "open"
            assert listed["bookings"][0]["comments"] == []
            assert "phone_digits" not in listed["bookings"][0]

        update = Request(
            f"http://127.0.0.1:{port}/api/bookings/update",
            data=json.dumps(
                {"id": listed["bookings"][0]["id"], "comment": "Called back", "status": "complete"}
            ).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(update, timeout=5) as response:
            saved_update = response.read().decode("utf-8")
            assert response.status == 200
            assert "Called back" not in saved_update

        with urlopen(f"http://127.0.0.1:{port}/api/bookings", timeout=5) as response:
            again = json.loads(response.read().decode("utf-8"))
            assert again["bookings"][0]["status"] == "complete"
            assert again["bookings"][0]["comments"][0]["text"] == "Called back"

        saved = destination.read_text(encoding="utf-8")
        bad = Request(
            f"http://127.0.0.1:{port}/api/bookings",
            data=b'{"phone":"0400 000 000","email":"nope"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(bad, timeout=5)
            raise AssertionError("invalid booking was accepted")
        except HTTPError as error:
            detail = json.loads(error.read().decode("utf-8"))
            assert error.code == 400
            assert "nope" not in detail["message"]

        form = Request(
            f"http://127.0.0.1:{port}/api/bookings",
            data=urlencode({"phone": "0400 000 000", "email": "booking-test@example.com", "company_website": "http://spam.example"}).encode(),
            method="POST",
        )
        with urlopen(form, timeout=5) as response:
            page = response.read().decode("utf-8")
            assert response.status == 200
            assert SUCCESS_MESSAGE in page
            assert "booking-test@example.com" not in page
        assert saved == destination.read_text(encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
