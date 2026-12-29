from dotenv import dotenv_values

from scripts.run import ensure_api_key


def test_ensure_api_key_prompts_and_saves(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=sqlite:///local.db\nOPENAI_API_KEY=\n")
    monkeypatch.setattr("scripts.run.getpass.getpass", lambda _: "sk-test-123")

    assert ensure_api_key(env_file) == "sk-test-123"
    values = dotenv_values(env_file)
    assert values["OPENAI_API_KEY"] == "sk-test-123"
    assert values["DATABASE_URL"] == "sqlite:///local.db"


def test_ensure_api_key_skips_prompt_when_present(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=sk-existing\n")
    monkeypatch.setattr(
        "scripts.run.getpass.getpass", lambda _: (_ for _ in ()).throw(AssertionError)
    )

    assert ensure_api_key(env_file) == "sk-existing"


def test_ensure_api_key_retries_empty_input(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    answers = iter(["", "  ", "sk-valid"])
    monkeypatch.setattr("scripts.run.getpass.getpass", lambda _: next(answers))

    assert ensure_api_key(env_file) == "sk-valid"
    assert dotenv_values(env_file)["OPENAI_API_KEY"] == "sk-valid"


def test_ensure_api_key_creates_env_from_example(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env.example").write_text(
        "DATABASE_URL=postgresql+psycopg://localhost/reviews\nOPENAI_API_KEY=\n"
    )
    monkeypatch.setattr("scripts.run.getpass.getpass", lambda _: "sk-new")

    assert ensure_api_key() == "sk-new"
    values = dotenv_values(tmp_path / ".env")
    assert values["OPENAI_API_KEY"] == "sk-new"
    assert values["DATABASE_URL"] == "postgresql+psycopg://localhost/reviews"
