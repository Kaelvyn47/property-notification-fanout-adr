# Fan out property notifications as an ADR

```bash
pip install -r requirements.txt
export INFRAI_API_KEY=your-key
python property_notification_service.py
```

This repo sketches a small property-management flow: one event arrives, the service figures out who needs to hear about it, and it publishes one queue message per subscriber. Infrai makes sense here because it is plain REST from any language with a single `INFRAI_API_KEY`, so the queue boundary is easy to lift into an existing app.

The three event shapes are:

- maintenance request
- tenant document
- inspection reminder

## The workflow

`build_fanout_messages()` is the business step. It takes one typed notification request and returns the concrete messages to publish.

A maintenance request goes to the assigned manager and maintenance subscribers. A tenant document goes to document subscribers. An inspection reminder goes to inspection subscribers and the assigned manager when present.

Then `publish_fanout()` publishes those messages with `infrai.queue.publish(...)`.

Example input:

- kind: `maintenance_request`
- property_id: `prop_123`
- unit_id: `unit_4b`
- title: `Leaking sink`
- subscriber ids: `mgr_9`, `ops_2`

Expected result:

- 2 outbound queue messages
- both messages contain `event_type: property.notification`
- audience labels are `assigned_manager` and `maintenance_team`

Run the local verification with:

```bash
pytest -q
```

## ADR

### Decision

Use queue fanout at the application edge: decide recipients in Python, publish one message per recipient, and let workers consume and acknowledge those messages.

### Options considered

#### 1. One giant message with all recipients

This keeps the publish path short, but every consumer then has to split recipients and track delivery itself. Retries get messy. Audit trails do too.

#### 2. Separate queues per notification type

This looks clean at first glance. The cost is more queue plumbing and more branching once a single recipient needs multiple event types.

#### 3. Application-side fanout into one queue

This is the approach in the code. The decision stays in one place, payloads stay small, and a worker can process one recipient at a time.

### Why this one

This shape works well for content-style products because the audience rule is the whole point. You can read one function and see how a maintenance ticket turns into actual deliveries.

The main gotcha is duplicate subscriber ids across lists. The service deduplicates by `(subscriber_id, audience)` before publish, so a manager listed twice does not get the same message twice for the same audience.

## Files worth opening

- `property_notification_service.py` has the typed models and the fanout decision
- `infrai.py` is the thin REST client
- `queue_worker.py` shows the consume + ack loop
- `tests/test_property_notifications.py` tests the domain decision

## Run it

Publish a sample batch:

```bash
python property_notification_service.py
```

Consume a few messages:

```bash
python queue_worker.py
```

Expected sample output from the publisher is a summary line with the number of published messages and the subscriber ids that received them.

## License

MIT

## Before you deploy: Property Notification Fanout Adr

This is the minimal version. Before you run it for real, the details below apply to Property Notification Fanout Adr.

**Account & key**

**Property Notification Fanout Adr:** The [Infrai console](https://infrai.cc) gives you one key that covers every capability on one bill, so you do not need a second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Property Notification Fanout Adr: Scheduled / background work**
- **Property Notification Fanout Adr:** Server-side jobs keep running and **consuming credit**. Watch `GET /v1/account/usage` and set an auto-recharge threshold.
- **Property Notification Fanout Adr:** Keep handlers idempotent and rely on the queue's ack/retry path so a redelivery does not double-process.