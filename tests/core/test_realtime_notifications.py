import pytest
import quart

from unittest import mock
from datetime import datetime, timedelta

from bson import ObjectId
from newsroom.push.tasks import notify_new_agenda_item, notify_new_wire_item
from newsroom.push.notifications import NotificationManager
from newsroom.topics import get_topics_with_subscribers_async
from newsroom.utils import get_user_dict_async, get_company_dict_async
from superdesk.utc import utcnow

from newsroom.users import UsersService
from newsroom.companies import CompanyServiceAsync
from newsroom.notifications import NotificationsService
from newsroom.tests.fixtures import COMPANY_1_ID, PUBLIC_USER_ID, PRODUCTS
from newsroom.tests.users import ADMIN_USER_ID
from tests.core.utils import create_entries_for, update_entries_for, find_one_by_id


async def test_realtime_notifications_wire(app, mocker):
    user = await UsersService().find_by_id(PUBLIC_USER_ID)

    navigations = [
        {
            "_id": ObjectId(),
            "name": "Food",
            "product_type": "wire",
            "is_enabled": True,
        },
        {
            "_id": ObjectId(),
            "name": "Sport",
            "product_type": "wire",
            "is_enabled": True,
        },
    ]

    await create_entries_for("navigations", navigations)

    for product in PRODUCTS:
        if "*" in product["query"]:
            # we want only products which will filter out everything
            continue
        updates = {"navigations": [navigations[0]["_id"]]}
        await update_entries_for("products", product["_id"], updates, product)

    await create_entries_for(
        "topics",
        [
            {
                # "_id": ObjectId(),
                "user": user.id,
                "label": "Cheesy Stuff",
                "query": "cheese",
                "topic_type": "wire",
                "subscribers": [
                    {
                        "user_id": user.id,
                        "notification_type": "real-time",
                    },
                ],
            },
            {
                # "_id": ObjectId(),
                "user": user.id,
                "label": "Onions",
                "query": "onions",
                "topic_type": "wire",
                "subscribers": [
                    {
                        "user_id": user.id,
                        "notification_type": "real-time",
                    },
                ],
            },
            {
                # "_id": ObjectId(),
                "user": user.id,
                "label": "Company products",
                "query": "*:*",
                "topic_type": "wire",
                "subscribers": [
                    {
                        "user_id": user.id,
                        "notification_type": "real-time",
                    },
                ],
                "navigation": [navigations[0]["_id"]],
            },
        ],
    )

    await create_entries_for(
        "items",
        [
            {
                "_id": "topic1_item1",
                "type": "text",
                "slugline": "That's the test slugline cheese",
                "headline": "Demo Article",
                "body_html": "Story that involves cheese and onions",
                "versioncreated": utcnow(),
                "nextversion": "update",
            },
            {
                "_id": "item_other",
                "type": "text",
                "slugline": "other",
                "headline": "other",
                "body_html": "other",
                "versioncreated": utcnow(),
            },
        ],
    )

    push_mock = mocker.patch("newsroom.notifications.utils.push_notification")
    with app.mail.record_messages() as outbox:
        assert not quart.request
        await notify_new_wire_item("topic1_item1")
        await notify_new_wire_item("item_other")

    push_mock.assert_called_once()
    assert push_mock.call_args[0][0] == "new_notifications"
    assert str(user.id) in push_mock.call_args[1]["counts"].keys()

    notification = await NotificationsService().find_one(user=user.id)
    assert notification.action == "topic_matches"
    assert notification.item == "topic1_item1"
    assert notification.resource == "wire"
    assert notification.user == user.id

    # Only 1 email should have been sent (not 3)
    assert len(outbox) == 1
    assert "http://localhost:5050/wire?item=topic1_item1" in outbox[0].body

    # test notification after removing company products
    company_service = CompanyServiceAsync()
    company = await company_service.find_by_id(user.company)
    await company_service.update(company.id, {"products": []})

    with app.mail.record_messages() as outbox:
        await notify_new_wire_item("topic1_item1")

    assert len(outbox) == 0


@pytest.mark.skip(reason="Will fix this when Agenda resource is upgraded to async")
async def test_realtime_notifications_agenda(app, mocker):
    await create_entries_for(
        "topics",
        [
            {
                "_id": ObjectId(),
                "user": ADMIN_USER_ID,
                "label": "Cheesy Stuff",
                "query": "cheese",
                "topic_type": "agenda",
                "subscribers": [
                    {
                        "user_id": ADMIN_USER_ID,
                        "notification_type": "real-time",
                    },
                ],
                "filter": {
                    "language": ["en"],
                },
            },
            {
                "_id": ObjectId(),
                "user": ADMIN_USER_ID,
                "label": "Onions",
                "query": "onions",
                "topic_type": "agenda",
                "subscribers": [
                    {
                        "user_id": ADMIN_USER_ID,
                        "notification_type": "real-time",
                    },
                ],
            },
            {
                "_id": ObjectId(),
                "user": PUBLIC_USER_ID,
                "label": "Test",
                "query": "cheese",
                "topic_type": "agenda",
                "subscribers": [
                    {
                        "user_id": PUBLIC_USER_ID,
                        "notification_type": "real-time",
                    },
                ],
            },
            {
                "_id": ObjectId(),
                "user": ADMIN_USER_ID,
                "label": "Should not match anything",
                "query": None,
                "topic_type": "agenda",
                "subscribers": [
                    {
                        "user_id": ADMIN_USER_ID,
                        "notification_type": "real-time",
                    },
                ],
                "filter": {
                    "language": ["foo"],
                },
            },
        ],
    )

    topic_id = ObjectId()

    await create_entries_for(
        "products",
        [
            {
                "_id": topic_id,
                "name": "agenda product",
                "query": "*:*",
                "is_enabled": True,
                "product_type": "agenda",
            },
        ],
    )

    company = await find_one_by_id("companies", COMPANY_1_ID)
    assert company
    await update_entries_for(
        "companies", company["_id"], {"products": [{"_id": topic_id, "seats": 0, "section": "agenda"}]}, company
    )

    await create_entries_for(
        "agenda",
        [
            {
                "_id": "event_id_1",
                "type": "agenda",
                "versioncreated": utcnow(),
                "name": "cheese event",
                "language": "en",
                "dates": {
                    "start": utcnow(),
                    "end": utcnow(),
                },
            },
            {
                "_id": "event_id_2",
                "type": "agenda",
                "versioncreated": utcnow(),
                "name": "another event",
                "language": "en",
                "dates": {
                    "start": utcnow(),
                    "end": utcnow(),
                },
            },
        ],
    )

    # avoid using client to mimic celery worker
    with app.mail.record_messages() as outbox:
        assert not quart.request
        await notify_new_agenda_item("event_id_1")
        await notify_new_agenda_item("event_id_2")

    notification = await NotificationsService().find_one(user=ObjectId(ADMIN_USER_ID))
    assert notification is not None
    assert notification.action == "topic_matches"
    assert notification.item == "event_id_1"
    assert notification.resource == "agenda"
    assert str(notification.user) == ADMIN_USER_ID

    assert len(outbox) == 2
    assert "http://localhost:5050/agenda?item=event_id_1" in outbox[0].body


async def test_realtime_notifications_agenda_reccuring_event(app):
    await create_entries_for(
        "agenda",
        [
            {
                "_id": "event_id_1",
                "type": "agenda",
                "item_type": "event",
                "state": "scheduled",
                "versioncreated": utcnow(),
                "name": "cheese event",
                "dates": {
                    "start": utcnow(),
                    "end": utcnow(),
                },
                "recurrence_id": "event_id_1",
            },
            {
                "_id": "event_id_2",
                "type": "agenda",
                "item_type": "event",
                "state": "scheduled",
                "versioncreated": utcnow(),
                "name": "another event",
                "dates": {
                    "start": utcnow(),
                    "end": utcnow(),
                },
                "recurrence_id": "event_id_1",
            },
        ],
    )

    with mock.patch("newsroom.push.tasks.notifier") as notifier:
        notifier.notify_new_item = mock.AsyncMock()

        await notify_new_agenda_item("event_id_1")
        assert notifier.notify_new_item.call_count == 1

        await notify_new_agenda_item("event_id_2", is_new=True)
        assert notifier.notify_new_item.call_count == 1

        await notify_new_agenda_item("event_id_2")
        assert notifier.notify_new_item.call_count == 2


async def test_notify_new_wire_item_lock_conflict_returns_early():
    with mock.patch("newsroom.push.tasks.lock", return_value=False), mock.patch(
        "newsroom.push.tasks.notifier"
    ) as notifier:
        notifier.notify_new_item = mock.AsyncMock()

        await notify_new_wire_item("item1")

        notifier.notify_new_item.assert_not_awaited()


async def test_notify_new_agenda_item_lock_conflict_returns_early():
    with mock.patch("newsroom.push.tasks.lock", return_value=False), mock.patch(
        "newsroom.push.tasks.notifier"
    ) as notifier:
        notifier.notify_new_item = mock.AsyncMock()

        await notify_new_agenda_item("event_id_1")

        notifier.notify_new_item.assert_not_awaited()


# @markers.requires_async_celery
async def test_pause_notifications(app, mocker):
    user = await find_one_by_id("users", PUBLIC_USER_ID)
    updates = {
        "notification_schedule": dict(
            pause_from=(datetime.now() - timedelta(days=1)).date().isoformat(),
            pause_to=(datetime.now() + timedelta(days=1)).date().isoformat(),
        )
    }
    await update_entries_for("users", user["_id"], updates, user)

    await create_entries_for(
        "agenda",
        [
            {
                "_id": "event_id_1",
                "type": "agenda",
                "item_type": "event",
                "state": "scheduled",
                "versioncreated": utcnow(),
                "name": "cheese event",
                "dates": {
                    "start": utcnow(),
                    "end": utcnow(),
                },
            },
        ],
    )

    await create_entries_for(
        "items",
        [
            {
                "_id": "item1",
                "type": "text",
                "slugline": "That's the test slugline cheese",
                "headline": "Demo Article",
                "body_html": "Story that involves cheese and onions",
            },
        ],
    )

    await create_entries_for(
        "topics",
        [
            {
                "_id": ObjectId(),
                "user": PUBLIC_USER_ID,
                "label": "All wire",
                "query": "*:*",
                "topic_type": "wire",
                "subscribers": [
                    {
                        "user_id": PUBLIC_USER_ID,
                        "notification_type": "real-time",
                    },
                ],
            },
            {
                "_id": ObjectId(),
                "user": PUBLIC_USER_ID,
                "label": "All agenda",
                "query": "*:*",
                "topic_type": "agenda",
                "subscribers": [
                    {
                        "user_id": PUBLIC_USER_ID,
                        "notification_type": "real-time",
                    },
                ],
            },
        ],
    )

    push_mock = mocker.patch("newsroom.notifications.push_notification")
    with app.mail.record_messages() as outbox:
        await notify_new_agenda_item("event_id_1")
        await notify_new_wire_item("item1")
        assert len(outbox) == 0
        push_mock.assert_not_called()


async def test_pause_notifications_shared_topic(app):
    user = await find_one_by_id("users", PUBLIC_USER_ID)
    updates = {
        "notification_schedule": dict(
            pause_from=(datetime.now() - timedelta(days=1)).date().isoformat(),
            pause_to=(datetime.now() + timedelta(days=1)).date().isoformat(),
        )
    }
    await update_entries_for("users", user["_id"], updates, user)

    topic_id = ObjectId()
    await create_entries_for(
        "topics",
        [
            {
                "_id": topic_id,
                "user": ObjectId(ADMIN_USER_ID),
                "label": "Shared cheese",
                "query": "cheese",
                "topic_type": "wire",
                "subscribers": [
                    {
                        "user_id": ObjectId(ADMIN_USER_ID),
                        "notification_type": "real-time",
                    },
                    {
                        "user_id": ObjectId(PUBLIC_USER_ID),
                        "notification_type": "real-time",
                    },
                ],
            },
        ],
    )

    item = {
        "_id": "shared_item",
        "type": "text",
        "slugline": "cheese",
        "headline": "Demo Article",
        "body_html": "Story that involves cheese",
        "versioncreated": utcnow(),
    }
    await create_entries_for("items", [item])

    users = await get_user_dict_async()
    companies = await get_company_dict_async()
    topics = await get_topics_with_subscribers_async("wire")

    # the topic matched through the subscriber who is not paused
    with app.mail.record_messages() as outbox:
        realtime_users = await NotificationManager().send_topic_notification_emails(
            item, topics, {topic_id}, users, companies
        )

    assert ObjectId(PUBLIC_USER_ID) not in realtime_users
    assert await NotificationsService().find_one(user=ObjectId(PUBLIC_USER_ID)) is None
    assert all(user["email"] not in message.recipients for message in outbox)


async def test_realtime_notifications_with_an_invalid_user(app, mocker):
    user = await UsersService().find_by_id(PUBLIC_USER_ID)

    await create_entries_for(
        "topics",
        [
            {
                "user": user.id,
                "label": "Cheesy Stuff",
                "query": "cheese",
                "topic_type": "wire",
                "subscribers": [
                    {
                        "user_id": user.id,
                        "notification_type": "real-time",
                    },
                ],
            },
        ],
    )

    await create_entries_for(
        "items",
        [
            {
                "_id": "cheese_item",
                "type": "text",
                "slugline": "cheese",
                "headline": "Demo Article",
                "body_html": "Story that involves cheese",
                "versioncreated": utcnow(),
            },
        ],
    )

    # an unrelated user that no longer passes validation, bypassing the service
    result = await UsersService().mongo_async.update_one(
        {"_id": ObjectId(ADMIN_USER_ID)}, {"$set": {"locale": "xx_XX"}}
    )
    assert result.modified_count == 1

    broadcast_mock = mocker.patch("newsroom.push.notifications.push_notification")
    count_mock = mocker.patch("newsroom.notifications.utils.push_notification")

    await notify_new_wire_item("cheese_item")

    # the item is still broadcast for the live Wire refresh
    assert broadcast_mock.call_args_list[0][0][0] == "new_item"

    # and the subscriber is still notified
    count_mock.assert_called_once()
    assert count_mock.call_args[0][0] == "new_notifications"

    notification = await NotificationsService().find_one(user=user.id)
    assert notification is not None
    assert notification.item == "cheese_item"
    assert notification.action == "topic_matches"
