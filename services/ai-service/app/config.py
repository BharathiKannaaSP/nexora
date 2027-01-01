from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

# Into os.environ, so the AWS SDK sees AWS_PROFILE from .env too.
load_dotenv()


class Settings(BaseSettings):
    """Read from the environment; the process refuses to start on bad config."""

    node_env: Literal["development", "test", "production"] = "development"
    port: int = 4007
    internal_service_secret: str = Field(min_length=32)

    # postgresql+asyncpg://user:pass@localhost:5432/nexora_ai
    ai_database_url: str
    media_service_url: str = "http://localhost:4006"

    kafka_brokers: str = "localhost:29092"
    kafka_client_id: str = "nexora-ai-service"
    kafka_group_id: str = "nexora-ai-service"

    aws_profile: str | None = None
    bedrock_region: str
    bedrock_model_id: str = "amazon.nova-2-lite-v1:0"
    # Strict review: think harder by default.
    ai_effort: Literal["low", "medium", "high"] = "high"

    max_file_bytes: int = 5 * 1024 * 1024

    @property
    def brokers(self) -> list[str]:
        return [b.strip() for b in self.kafka_brokers.split(",") if b.strip()]


@lru_cache
def settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
