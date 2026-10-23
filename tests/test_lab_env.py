import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))

import lab_env


def test_env_value_prefers_process_over_dotenv(tmp_path: Path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text("LAB_GATEWAY_URL=http://from-dotenv/v1\n", encoding="utf-8")
    monkeypatch.setenv("AGENT_LAB_HOME", str(tmp_path))
    monkeypatch.setenv("LAB_GATEWAY_URL", "http://from-process/v1")
    assert lab_env.env_value("LAB_GATEWAY_URL") == "http://from-process/v1"


def test_env_value_reads_dotenv_when_process_empty(tmp_path: Path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text('LAB_MODEL_VISION="Qwen-test"\n', encoding="utf-8")
    monkeypatch.setenv("AGENT_LAB_HOME", str(tmp_path))
    monkeypatch.delenv("LAB_MODEL_VISION", raising=False)
    assert lab_env.env_value("LAB_MODEL_VISION") == "Qwen-test"
