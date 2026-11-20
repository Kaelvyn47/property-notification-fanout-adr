from property_notification_service import MaintenanceRequest, RecipientGroups, build_fanout_messages


def test_maintenance_request_fans_out_to_manager_and_maintenance_team_once_each():
    notification = MaintenanceRequest(
        kind="maintenance_request",
        property_id="prop_123",
        unit_id="unit_4b",
        request_id="mr_001",
        title="Leaking sink",
        severity="high",
        recipient_groups=RecipientGroups(
            assigned_manager_ids=["mgr_9", "mgr_9"],
            maintenance_subscriber_ids=["ops_2"],
        ),
    )

    messages = build_fanout_messages(notification)

    assert len(messages) == 2
    assert [message.subscriber_id for message in messages] == ["mgr_9", "ops_2"]
    assert [message.audience for message in messages] == ["assigned_manager", "maintenance_team"]
    assert all(message.payload["event_type"] == "property.notification" for message in messages)
    assert messages[0].payload["notification"]["title"] == "Leaking sink"
