from __future__ import annotations

import os
from typing import Annotated, Literal, Union
from uuid import uuid4

import infrai
from pydantic import BaseModel, Field

QUEUE_NAME = os.environ.get("INFRAI_QUEUE", "property-notifications")


class RecipientGroups(BaseModel):
    assigned_manager_ids: list[str] = Field(default_factory=list)
    maintenance_subscriber_ids: list[str] = Field(default_factory=list)
    document_subscriber_ids: list[str] = Field(default_factory=list)
    inspection_subscriber_ids: list[str] = Field(default_factory=list)


class NotificationBase(BaseModel):
    kind: str
    property_id: str
    unit_id: str
    recipient_groups: RecipientGroups


class MaintenanceRequest(NotificationBase):
    kind: Literal["maintenance_request"]
    request_id: str
    title: str
    severity: Literal["low", "medium", "high"]


class TenantDocument(NotificationBase):
    kind: Literal["tenant_document"]
    document_id: str
    document_name: str
    document_type: Literal["lease", "notice", "invoice"]


class InspectionReminder(NotificationBase):
    kind: Literal["inspection_reminder"]
    inspection_id: str
    scheduled_for: str
    reminder_window: Literal["24h", "72h"]


PropertyNotification = Annotated[
    Union[MaintenanceRequest, TenantDocument, InspectionReminder],
    Field(discriminator="kind"),
]


class FanoutMessage(BaseModel):
    dedupe_key: str
    subscriber_id: str
    audience: str
    payload: dict


class PublishSummary(BaseModel):
    published_count: int
    subscriber_ids: list[str]


class PropertyNotificationEnvelope(BaseModel):
    notification: PropertyNotification


def build_fanout_messages(notification: PropertyNotification) -> list[FanoutMessage]:
    pairs: list[tuple[str, str]] = []

    if notification.kind == "maintenance_request":
        pairs.extend((subscriber_id, "assigned_manager") for subscriber_id in notification.recipient_groups.assigned_manager_ids)
        pairs.extend((subscriber_id, "maintenance_team") for subscriber_id in notification.recipient_groups.maintenance_subscriber_ids)
    elif notification.kind == "tenant_document":
        pairs.extend((subscriber_id, "document_team") for subscriber_id in notification.recipient_groups.document_subscriber_ids)
    elif notification.kind == "inspection_reminder":
        pairs.extend((subscriber_id, "inspection_team") for subscriber_id in notification.recipient_groups.inspection_subscriber_ids)
        pairs.extend((subscriber_id, "assigned_manager") for subscriber_id in notification.recipient_groups.assigned_manager_ids)

    seen: set[tuple[str, str]] = set()
    messages: list[FanoutMessage] = []
    for subscriber_id, audience in pairs:
        key = (subscriber_id, audience)
        if key in seen:
            continue
        seen.add(key)
        dedupe_key = f"{notification.kind}:{notification.property_id}:{notification.unit_id}:{subscriber_id}:{audience}"
        payload = {
            "message_id": str(uuid4()),
            "event_type": "property.notification",
            "notification_kind": notification.kind,
            "property_id": notification.property_id,
            "unit_id": notification.unit_id,
            "subscriber_id": subscriber_id,
            "audience": audience,
            "notification": notification.model_dump(),
            "dedupe_key": dedupe_key,
        }
        messages.append(
            FanoutMessage(
                dedupe_key=dedupe_key,
                subscriber_id=subscriber_id,
                audience=audience,
                payload=payload,
            )
        )
    return messages


def publish_fanout(notification: PropertyNotification) -> PublishSummary:
    messages = build_fanout_messages(notification)
    published_to: list[str] = []
    for message in messages:
        infrai.queue.publish(queue=QUEUE_NAME, payload=message.payload)
        published_to.append(message.subscriber_id)
    return PublishSummary(published_count=len(messages), subscriber_ids=published_to)


def sample_notification() -> MaintenanceRequest:
    return MaintenanceRequest(
        kind="maintenance_request",
        property_id="prop_123",
        unit_id="unit_4b",
        request_id="mr_001",
        title="Leaking sink",
        severity="high",
        recipient_groups=RecipientGroups(
            assigned_manager_ids=["mgr_9"],
            maintenance_subscriber_ids=["ops_2"],
        ),
    )


if __name__ == "__main__":
    summary = publish_fanout(sample_notification())
    print(f"published {summary.published_count} messages to {', '.join(summary.subscriber_ids)}")
