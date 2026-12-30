import json

from aiokafka import AIOKafkaProducer

from app.config import settings

# ai-service API → ai-service worker: run this review in the background.
# Matches KAFKA_TOPICS.AI_REVIEW_REQUESTED in @nexora/kafka.
AI_REVIEW_REQUESTED = "ai.review.requested"


def producer() -> AIOKafkaProducer:
    s = settings()
    return AIOKafkaProducer(
        bootstrap_servers=s.brokers,
        client_id=s.kafka_client_id,
        acks="all",
        value_serializer=lambda value: json.dumps(value).encode(),
        key_serializer=lambda key: key.encode(),
    )
