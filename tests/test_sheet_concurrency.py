from datetime import datetime, timezone

from app.order_sheet import _same_revision


def test_sheet_revision_accepts_exact_iso_timestamp():
    actual = datetime(2026, 12, 1, 10, 30, 0, 123456, tzinfo=timezone.utc)
    assert _same_revision(actual, actual.isoformat())


def test_sheet_revision_rejects_stale_or_malformed_timestamp():
    actual = datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc)
    assert not _same_revision(actual, "2026-12-01T10:29:59+00:00")
    assert not _same_revision(actual, "not-a-revision")
    assert _same_revision(actual, None)


def test_sheet_endpoint_rejects_a_stale_browser_revision():
    from tests.test_order_sheet import H, chef

    client = chef()
    created = client.post("/api/order-sheets", headers=H, json={"name": "Concurrence recette"})
    launch_id = created.json()["id"]
    revision = client.get(f"/api/launches/{launch_id}/sheet").json()["revision"]
    changed = client.patch(f"/api/launches/{launch_id}/sheet", headers={**H, "If-Unmodified-Since": revision},
                           json={"color": "Bleu"})
    assert changed.status_code == 200
    stale = client.patch(f"/api/launches/{launch_id}/sheet", headers={**H, "If-Unmodified-Since": revision},
                         json={"color": "Rouge"})
    assert stale.status_code == 409
    assert "current_revision" in stale.json()["detail"]
