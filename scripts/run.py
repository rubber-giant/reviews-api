import getpass
import subprocess
import sys
import time
from pathlib import Path

from dotenv import dotenv_values, set_key

ENV_PATH = Path(".env")
EXAMPLE_PATH = Path(".env.example")


def ensure_api_key(env_path: Path = ENV_PATH) -> str:
    existing = (dotenv_values(env_path).get("OPENAI_API_KEY") or "").strip()
    if existing:
        return existing

    if not env_path.exists():
        env_path.write_text(
            EXAMPLE_PATH.read_text() if EXAMPLE_PATH.exists() else ""
        )

    while True:
        key = getpass.getpass("OpenAI API key (saved to .env): ").strip()
        if key:
            break
        print("API key cannot be empty. Try again.")

    set_key(str(env_path), "OPENAI_API_KEY", key, quote_mode="never")
    print(f"Saved OPENAI_API_KEY to {env_path}")
    return key


def main() -> None:
    ensure_api_key()
    commands = [
        [sys.executable, "-m", "uvicorn", "app.main:app", "--reload"],
        [sys.executable, "-m", "celery", "-A", "app.celery_app:celery_app",
         "worker", "--loglevel=info"],
    ]
    procs = [subprocess.Popen(cmd) for cmd in commands]
    try:
        while any(proc.poll() is None for proc in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()
        for proc in procs:
            proc.wait()


if __name__ == "__main__":
    main()
