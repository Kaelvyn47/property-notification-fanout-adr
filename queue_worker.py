import json

import infrai
from property_notification_service import QUEUE_NAME


def consume_property_notifications(max_messages: int = 5) -> list[dict]:
    data = infrai.queue.consume(queue=QUEUE_NAME, max_messages=max_messages, visibility_timeout=30)
    items = data.get("items") or []
    handled: list[dict] = []

    for item in items:
        payload = item.get("payload") or {}
        if payload.get("event_type") != "property.notification":
            continue
        handled.append(payload)
        infrai.queue.ack(queue=QUEUE_NAME, message_id=item["message_id"])

    return handled


if __name__ == "__main__":
    messages = consume_property_notifications()
    print(json.dumps(messages, indent=2))
