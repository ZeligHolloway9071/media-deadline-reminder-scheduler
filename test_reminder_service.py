from datetime import datetime, timezone

from reminder_service import decide_reminder


def test_deadline_inside_window_sends_creator_reminder():
    item = {
        "asset_id": "asset-42",
        "creator_id": "creator-7",
        "delivery_deadline": "2026-10-24T12:00:00+00:00",
    }

    result = decide_reminder(item, datetime(2026, 10, 23, 18, 0, tzinfo=timezone.utc))

    assert result.should_remind is True
    assert result.asset_id == "asset-42"
    assert result.reason == "deadline is within the reminder window"
