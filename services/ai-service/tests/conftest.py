import os

# Settings the app reads at import; the tests never connect to anything.
os.environ.setdefault("INTERNAL_SERVICE_SECRET", "test-secret-test-secret-test-secret-00")
os.environ.setdefault("AI_DATABASE_URL", "postgresql+asyncpg://localhost/nexora_ai_test")
os.environ.setdefault("BEDROCK_REGION", "us-east-1")
