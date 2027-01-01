"""Background worker: consumes ai.review.requested and runs each review.

A separate process from the API (`pnpm dev` starts both). The offset is
committed only after the review is saved, so a crash mid-review means Kafka
delivers it again and it's redone.
"""

import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer

from app.config import settings
from app.db import create_tables
from app.kafka import AI_REVIEW_REQUESTED
from app.review import run_review

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-service.worker")


async def main() -> None:
    s = settings()
    await create_tables()
    delay = 2
    while True:
        consumer = AIOKafkaConsumer(
            AI_REVIEW_REQUESTED,
            bootstrap_servers=s.brokers,
            client_id=f"{s.kafka_client_id}-worker",
            group_id=s.kafka_group_id,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
            # A review can take a couple of minutes.
            max_poll_interval_ms=15 * 60 * 1000,
        )
        try:
            await consumer.start()
            log.info("Waiting for %s", AI_REVIEW_REQUESTED)
            delay = 2
            async for message in consumer:
                try:
                    review_id = json.loads(message.value)["reviewId"]
                except (ValueError, KeyError, TypeError):
                    log.error("Dropping malformed message at offset %s", message.offset)
                else:
                    log.info("Reviewing %s", review_id)
                    await run_review(review_id)
                await consumer.commit()
        except Exception:
            log.exception("Consumer failed; retrying in %ss", delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)
        finally:
            await consumer.stop()


if __name__ == "__main__":
    asyncio.run(main())
