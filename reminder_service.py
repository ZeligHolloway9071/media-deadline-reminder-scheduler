"""Schedule creator reminders for media delivery deadlines."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, TypedDict

import requests


class DeadlineInput(TypedDict):
    asset_id: str
    creator_id: str
    delivery_deadline: str


@dataclass(frozen=True)
class ReminderDecision:
    asset_id: str
    creator_id: str
    should_remind: bool
    reason: str


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.status = status
        self.detail = detail


class InfraiClient:
    def __init__(self, key: str | None = None, session: requests.Session | None = None) -> None:
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.session = session or requests.Session()
        self.base_url = "https://api.infrai.cc"

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        headers["X-Idempotency-Key"] = str(uuid.uuid4())
        for attempt in range(4):
            response = self.session.request(method=method, url=f"{self.base_url}{path}", json=body, headers=headers, timeout=30)
            envelope = response.json()
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                status = response.status_code
                if status == 429 and attempt < 3:
                    retry_after = response.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay)
                    continue
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            if response.status_code >= 500:
                raise requests.HTTPError(f"Infrai transport failure: {response.status_code}")
            return envelope.get("data") or {}
        raise requests.HTTPError("Infrai request retry budget exhausted")

    def create_cron(self, cron_expr: str, task: str) -> dict[str, Any]:
        return self._request("POST", "/v1/cron/create", {"cron_expr": cron_expr, "task": task})

    def create_queue(self, name: str) -> dict[str, Any]:
        return self._request("POST", "/v1/queue/create", {"name": name})

    def publish(self, queue: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/v1/queue/publish", {"queue": queue, "payload": payload})


def decide_reminder(item: DeadlineInput, now: datetime, window_hours: int = 24) -> ReminderDecision:
    deadline = datetime.fromisoformat(item["delivery_deadline"].replace("Z", "+00:00"))
    hours_left = (deadline - now).total_seconds() / 3600
    should_remind = 0 <= hours_left <= window_hours
    reason = "deadline is within the reminder window" if should_remind else "deadline is outside the reminder window"
    return ReminderDecision(item["asset_id"], item["creator_id"], should_remind, reason)


def schedule_reminder(item: DeadlineInput, webhook: str, client: InfraiClient) -> str:
    decision = decide_reminder(item, datetime.now(timezone.utc))
    if not decision.should_remind:
        return decision.reason
    result = client.create_cron("0 * * * *", webhook)
    return str(result["job_id"])


def publish_delivery(item: DeadlineInput, queue: str, client: InfraiClient) -> dict[str, Any]:
    payload = {"asset_id": item["asset_id"], "creator_id": item["creator_id"], "delivery_deadline": item["delivery_deadline"]}
    return client.publish(queue, payload)


infrai = SimpleNamespace(
    cron=SimpleNamespace(create=lambda client, **kwargs: client.create_cron(**kwargs)),
    queue=SimpleNamespace(
        create=lambda client, **kwargs: client.create_queue(**kwargs),
        publish=lambda client, **kwargs: client.publish(**kwargs),
    ),
)


def main() -> None:
    item: DeadlineInput = {
        "asset_id": os.environ.get("ASSET_ID", "episode-204"),
        "creator_id": os.environ.get("CREATOR_ID", "creator-17"),
        "delivery_deadline": os.environ.get("DELIVERY_DEADLINE", "2030-06-15T18:00:00+00:00"),
    }
    client = InfraiClient()
    decision = decide_reminder(item, datetime.now(timezone.utc))
    print(json.dumps(decision.__dict__, sort_keys=True))
    if decision.should_remind:
        queue = os.environ.get("REMINDER_QUEUE", "media-deadline-reminders")
        infrai.queue.create(client, name=queue)
        print(infrai.queue.publish(client, queue=queue, payload=dict(item)))
        print(infrai.cron.create(client, cron_expr="0 * * * *", task=os.environ["REMINDER_WEBHOOK_URL"]))


if __name__ == "__main__":
    main()
