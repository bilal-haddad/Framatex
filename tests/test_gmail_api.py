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
