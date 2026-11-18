import os
import sys
from pathlib import Path

import pytest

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


def test_native_dll_dirs_include_onnx_capi_when_present():
    capi = Path(sys.prefix) / "Lib" / "site-packages" / "onnxruntime" / "capi"
    if os.name != "nt":
        pytest.skip("DLL search Windows")
    if not capi.is_dir():
        pytest.skip("onnxruntime absent")
    dirs = {path.resolve() for path in lab_env.native_dll_dirs()}
    assert capi.resolve() in dirs


def test_venv_sitecustomize_source_calls_prepare():
    text = (HOME / "scripts" / "venv_sitecustomize.py").read_text(encoding="utf-8")
    assert "prepare_native_dll_search" in text
    assert "lab_env.py" in text


def test_prepare_native_dll_search_prefixes_copied_env():
    marker = "C:\\Windows\\system32"
    env = {"PATH": marker}
    lab_env.prepare_native_dll_search(env)
    dirs = lab_env.native_dll_dirs() if os.name == "nt" else []
    if not dirs:
        assert env["PATH"] == marker
        return
    assert env["PATH"].endswith(marker)
    assert env["PATH"] != marker
    first = env["PATH"]
    lab_env.prepare_native_dll_search(env)
    assert env["PATH"] == first
