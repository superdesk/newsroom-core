from bson import ObjectId

from newsroom.notifications import NotificationQueueService
from superdesk.utc import utcnow

from tests.core.utils import create_entries_for
from tests.fixtures import PUBLIC_USER_ID


async def test_adding_and_clearing_notification_queue():
    service = NotificationQueueService()

    # Make sure the item doesn't already exist
    assert (await service.find_one(user=PUBLIC_USER_ID)) is None

    now = utcnow()

    ids = await create_entries_for(
        "topics",
        [
            {"_id": ObjectId(), "label": "topic", "query": "weather", "user": PUBLIC_USER_ID, "topic_type": "wire"},
        ],
    )

    topic_id = ids[0]
    item1_id = ObjectId("64d9a786f87bc2ff88d04028")
    item = {
        "_id": item1_id,
        "versioncreated": now,
    }

    await service.add_item_to_queue(PUBLIC_USER_ID, "wire", topic_id, item)
    queue = await service.find_one(user=PUBLIC_USER_ID)

    assert queue is not None
    assert len(queue.topics) == 1
    assert queue.topics[0].topic_id == topic_id
    assert queue.topics[0].section == "wire"
    assert queue.topics[0].last_item_arrived == now
    assert queue.topics[0].items == [item1_id]

    now2 = utcnow()
    item2_id = ObjectId("64d9a786f87bc2ff88d04029")
    item = {
        "_id": item2_id,
        "versioncreated": now2,
    }
    await service.add_item_to_queue(PUBLIC_USER_ID, "wire", topic_id, item)
    queue = await service.find_one(user=PUBLIC_USER_ID)

    assert len(queue.topics) == 1
    assert queue.topics[0].last_item_arrived == now2
    assert queue.topics[0].items == [item1_id, item2_id]

    await service.reset_queue(PUBLIC_USER_ID)
    assert await service.find_one(user=PUBLIC_USER_ID) is None


async def test_concurrent_queue_creation_keeps_single_queue(mocker):
    service = NotificationQueueService()
    now = utcnow()
    topic_id = ObjectId()
    item1_id = ObjectId()
    item2_id = ObjectId()
    find_one = NotificationQueueService.find_one
    calls = []

    async def find_one_with_concurrent_create(*args, **kwargs):
        result = await find_one(service, *args, **kwargs)
        if not calls:
            # Another worker creates the queue after this one found none
            calls.append(True)
            await service.mongo_async.insert_one(
                {
                    "user": PUBLIC_USER_ID,
                    "topics": [
                        {"items": [item1_id], "topic_id": topic_id, "section": "wire", "last_item_arrived": now}
                    ],
                }
            )
        return result

    mocker.patch.object(NotificationQueueService, "find_one", side_effect=find_one_with_concurrent_create)
    await service.add_item_to_queue(PUBLIC_USER_ID, "wire", topic_id, {"_id": item2_id, "versioncreated": now})

    queues = await (await service.search({"user": PUBLIC_USER_ID})).to_list()
    assert len(queues) == 1
    assert queues[0].topics[0].items == [item1_id, item2_id]
