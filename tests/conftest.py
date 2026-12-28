import os
import tempfile

TEST_DIR = tempfile.mkdtemp(prefix="reviews-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DIR}/test.db"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["OPENAI_API_KEY"] = "test-key"
