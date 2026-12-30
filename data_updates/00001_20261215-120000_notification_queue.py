# -*- coding: utf-8; -*-
# This file is part of Superdesk.
# For the full copyright and license information, please see the
# AUTHORS and LICENSE files distributed with this source code, or
# at https://www.sourcefabric.org/superdesk/license
#
# Author  : ZeroOps
# Creation: 2026-12-15 12:00

from motor.motor_asyncio import AsyncIOMotorCollection, AsyncIOMotorDatabase
from superdesk.commands.data_updates import BaseDataUpdate


class DataUpdate(BaseDataUpdate):
    """Merges duplicate notification queue records per user, then makes the ``user_id`` index unique"""

    resource = "notification_queue"
    use_async_resources = True

    async def forwards(self, collection: AsyncIOMotorCollection, database: AsyncIOMotorDatabase) -> None:
        duplicates = collection.aggregate(
            [
                {"$group": {"_id": "$user", "ids": {"$push": "$_id"}, "count": {"$sum": 1}}},
                {"$match": {"count": {"$gt": 1}}},
            ]
        )

        async for group in duplicates:
            queues = await collection.find({"_id": {"$in": group["ids"]}}).sort("_created", 1).to_list(None)
            keep = queues[0]
            topics: dict = {}

            for queue in queues:
                for topic in queue.get("topics") or []:
                    merged = topics.get(topic["topic_id"])
                    if merged is None:
                        topics[topic["topic_id"]] = dict(topic, items=list(topic.get("items") or []))
                        continue
                    for item in topic.get("items") or []:
                        if item not in merged["items"]:
                            merged["items"].append(item)
                    if topic.get("last_item_arrived") and (
                        not merged.get("last_item_arrived") or topic["last_item_arrived"] > merged["last_item_arrived"]
                    ):
                        merged["last_item_arrived"] = topic["last_item_arrived"]

            await collection.update_one({"_id": keep["_id"]}, {"$set": {"topics": list(topics.values())}})
            await collection.delete_many({"_id": {"$in": [queue["_id"] for queue in queues[1:]]}})

        index_info = await collection.index_information()
        if "user_id" in index_info and not index_info["user_id"].get("unique"):
            await collection.drop_index("user_id")
        await collection.create_index([("user", 1)], name="user_id", unique=True, background=True)

    async def backwards(self, collection: AsyncIOMotorCollection, database: AsyncIOMotorDatabase) -> None:
        pass
