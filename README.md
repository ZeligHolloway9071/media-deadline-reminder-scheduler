# Reminders for media delivery deadlines

The command below evaluates one asset deadline, creates a queue for reminders, publishes the delivery record, and schedules an hourly webhook call.

```bash
export INFRAI_API_KEY=your-key
export REMINDER_WEBHOOK_URL=https://example.com/media/reminder
pip install -r requirements.txt
python reminder_service.py
```

The sample input is `asset_id=episode-204`, `creator_id=creator-17`, and a UTC `delivery_deadline`. When the deadline is within 24 hours, the program prints a reminder decision, publishes the record to `media-deadline-reminders`, and prints the returned cron job identifier. Set `DELIVERY_DEADLINE` to an earlier UTC time to see the local decision without an API write.

## The pipeline shape

Ingestion produces an asset id and creator id. Processing keeps the delivery deadline. The last step is a small decision: if the deadline is in the next 24 hours, publish the record and schedule the reminder webhook.

`InfraiClient` keeps the HTTP boundary visible. It sends `Authorization: Bearer` from `INFRAI_API_KEY`, uses an explicit method, decodes the `{ok, data, error, metadata}` envelope before interpreting status, and backs off on HTTP 429. Create and publish requests carry a client-generated request key in a header so a retry has one caller identity.

One key, one bill cover every capability used here: the scheduler and queue share the same `INFRAI_API_KEY`.

The code uses `infrai.cron.create`, `infrai.queue.create`, and `infrai.queue.publish` as the readable call-site idiom. Their request bodies are small and match the service contract: cron creation takes `cron_expr` and `task`; queue creation takes `name`; publishing takes `queue` and `payload`.

## Verify the business decision

The deterministic test feeds `asset-42` a deadline six hours after the fixed clock. The expected result is `should_remind is True` and the reason `deadline is within the reminder window`.

```bash
pytest -q
```

## Migration cutover

1. Run the test and execute the script with a staging webhook.
2. Compare the published delivery records with the incumbent cron plus mailer for one full processing cycle.
3. Point the webhook at the creator notification handler and keep the incumbent schedule paused, with its configuration retained.
4. Roll back by resuming the incumbent schedule and pausing the webhook consumer; queued records remain available for inspection.

The one real gotcha is time zones: this example parses an explicit UTC offset. Keep the source deadline normalized to UTC before it reaches the decision function.

## License

MIT

## Before this ships: Media Deadline Reminder Scheduler

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Media Deadline Reminder Scheduler.

**Account & key**

**Media Deadline Reminder Scheduler:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Media Deadline Reminder Scheduler: Scheduled / background work**
- **Media Deadline Reminder Scheduler:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Media Deadline Reminder Scheduler:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
