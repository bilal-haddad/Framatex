from types import SimpleNamespace

from email.message import EmailMessage

from app import gmail_api


def settings():
    return SimpleNamespace(gmail_client_id="client", gmail_client_secret="secret",
                           gmail_refresh_token="refresh", from_address="demo@example.test",
                           smtp_timeout=5)


def test_gmail_api_refreshes_oauth_and_submits_rfc822(monkeypatch):
    calls = []

    class Response:
        status_code = 200
        def __init__(self, body): self.body = body
        def json(self): return self.body

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return Response({"access_token": "access"} if "oauth2" in url else {"id": "gmail-message-1"})

    gmail_api.clear_token(); monkeypatch.setattr(gmail_api.requests, "post", post)
    message = EmailMessage(); message["From"] = "demo@example.test"; message["To"] = "dest@example.test"; message.set_content("test")
    assert gmail_api.send(message, settings()) == "gmail-message-1"
    assert calls[0][0] == gmail_api.TOKEN_URL and calls[1][0] == gmail_api.SEND_URL
    assert calls[1][1]["json"]["raw"]
    assert calls[1][1]["headers"]["Authorization"] == "Bearer access"


def test_gmail_api_does_not_send_without_double_opt_in(monkeypatch):
    monkeypatch.setenv("FRAMATEX_GMAIL_CLIENT_ID", "")
    assert not gmail_api.configured(SimpleNamespace(gmail_client_id="", gmail_client_secret="refresh",
                                                    gmail_refresh_token="token", from_address="a@example.test"))


def _row(**extra):
    base = dict(from_name="FRAMATEX", from_address="demo@example.test", to_json='["to@example.test"]',
                cc_json='["cc@example.test"]', bcc_json='["hidden@example.test"]', subject="Objet",
                smtp_message_id="<id@example.test>", id="row-1", text_body="Bonjour", html_body="<p>Bonjour</p>",
                signature="")
    base.update(extra)
    return SimpleNamespace(**base)


def test_gmail_api_raw_message_carries_bcc_recipients(monkeypatch):
    import base64
    from email import message_from_bytes
    from app.email_worker import _mime
    sent = []

    class Response:
        status_code = 200
        def __init__(self, body): self.body = body
        def json(self): return self.body

    def post(url, **kwargs):
        sent.append(kwargs)
        return Response({"access_token": "access"} if "oauth2" in url else {"id": "gmail-message-2"})

    gmail_api.clear_token(); monkeypatch.setattr(gmail_api.requests, "post", post)
    gmail_api.send(_mime(_row(), []), settings())
    raw = sent[1]["json"]["raw"]
    parsed = message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    assert parsed["To"] == "to@example.test" and parsed["Cc"] == "cc@example.test"
    assert parsed["Bcc"] == "hidden@example.test"


def test_smtp_transmission_never_exposes_bcc_header():
    import smtplib
    from app.email_worker import _mime
    captured = {}

    class FakeSMTP(smtplib.SMTP):
        def ehlo_or_helo_if_needed(self): self.esmtp_features = {}
        def sendmail(self, from_addr, to_addrs, msg, *args, **kwargs):
            captured.update(to=list(to_addrs), data=msg); return {}

    FakeSMTP().send_message(_mime(_row(), []), from_addr="demo@example.test",
                            to_addrs=["to@example.test", "cc@example.test", "hidden@example.test"])
    assert "hidden@example.test" in captured["to"]
    assert b"Bcc:" not in captured["data"] and b"hidden@example.test" not in captured["data"]
    assert _mime(_row(bcc_json="[]"), [])["Bcc"] is None
