from datetime import timedelta
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from superdesk.core import get_app_config
from superdesk.utc import utcnow
from superdesk.core.resources import AsyncResourceService

from newsroom.types import Notification, NotificationQueue
from newsroom.utils import get_user_dict_async


class NotificationsService(AsyncResourceService[Notification]):
    async def create_or_update(self, entries: list[dict[str, Any]]) -> list[str]:
        """
        Save the given notifications entries into the database. If the notification entry already
        exists in the database then it proceed to execute an update instead.
        Returns the IDs of the notifications that were not visible to the user before
        """

        now = utcnow()
        expired = now - timedelta(days=get_app_config("NOTIFICATIONS_TTL", 1))
        ids = []
        users = await get_user_dict_async()

        for doc in entries:
            user = users.get(ObjectId(doc["user"]))
            if user is None or not user.receive_app_notifications:
                continue

            notification_id = f"{user.id}_{doc['item']}"
            original = await self.find_by_id(notification_id)

            if original:
                updates = {
                    "_created": now,
                    "action": doc.get("action") or original.action,
                }
                if "data" in doc:
                    updates["data"] = doc["data"] or {}
                await self.update(notification_id, updates)
                # an expired notification is hidden, so updating it makes it visible again
                if original.created is None or original.created < expired:
                    ids.append(notification_id)
            else:
                creation_data = {
                    "_id": notification_id,
                    "user": user.id,
                }
                doc.update(creation_data)
                if not doc.get("data"):
                    doc.pop("data", None)
                await self.create([doc])
                ids.append(notification_id)

        return ids

    async def find_items_by_ids(self, item_ids: list[str]) -> list[Notification]:
        """
        Fetches and returns the notifications entries from database for the given list of IDs
        """
        cursor = await self.search({"_id": {"$in": item_ids}})
        return await cursor.to_list()


class NotificationQueueService(AsyncResourceService[NotificationQueue]):
    async def add_item_to_queue(self, user_id: ObjectId, section: str, topic_id: ObjectId, item: dict[str, Any]):
        """Add an item to the user's notification queue for a specific topic.

        If the queue or topic doesn't exist, create them. Then, append the item to the topic's item list.

        Args:
            user_id (ObjectId): The user's unique identifier.
            section (str): The section associated with the topic.
            topic_id (ObjectId): The topic's unique identifier.
            item (dict[str, Any]): The item to add, containing at least '_id' and 'versioncreated' keys.
        """
        new_topic = {
            "items": [item["_id"]],
            "topic_id": topic_id,
            "section": section,
            "last_item_arrived": item["versioncreated"],
        }

        # Atomic updates, so items removed by a concurrent digest run are not written back
        while True:
            result = await self.mongo_async.update_one(
                {"user": user_id, "topics.topic_id": topic_id},
                {
                    "$push": {"topics.$.items": item["_id"]},
                    "$set": {"topics.$.last_item_arrived": item["versioncreated"]},
                },
            )
            if result.matched_count:
                return

            result = await self.mongo_async.update_one(
                {"user": user_id, "topics.topic_id": {"$ne": topic_id}},
                {"$push": {"topics": new_topic}},
            )
            if result.matched_count:
                return

            if not await self.find_one(user=user_id):
                # Create a new schedule
                try:
                    await self.create([{"user": user_id, "topics": [new_topic]}])
                    return
                except DuplicateKeyError:
                    # Another worker created the queue first, add the item to that one
                    continue

    async def reset_queue(self, user_id: ObjectId):
        """Delete all notification queue entries for a user.

        Args:
            user_id (ObjectId): The user's unique identifier.
        """
        await self.delete_many({"user": user_id})

    async def remove_processed_items(self, queue: NotificationQueue):
        """Remove only the given queue's items from the stored queue, keeping anything added since it was read.

        The queue document is deleted once none of its topics have items left.

        Args:
            queue (NotificationQueue): The queue as it was read and processed.
        """
        for topic in queue.topics or []:
            if not topic.items:
                continue
            await self.mongo_async.update_one(
                {"_id": queue.id, "topics.topic_id": topic.topic_id},
                {"$pull": {"topics.$.items": {"$in": topic.items}}},
            )

        await self.mongo_async.delete_one({"_id": queue.id, "topics.items.0": {"$exists": False}})
