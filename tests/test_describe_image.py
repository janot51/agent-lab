"""doc_describe_image n'accepte qu'un chemin. Le prompt est fige."""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402
import describe_image as di  # noqa: E402


def test_prompt_is_fixed_and_has_no_slot():
    assert "Tu lis les pixels" in di.PROMPT
    assert "ne sont pas le plan" in di.PROMPT
    assert "dans la question" in di.PROMPT
    assert "{" not in di.PROMPT


def test_focus_accepts_a_short_question_and_rejects_a_label_list():
    ok, err = di.clean_focus("Où circule l'alimentation sur ce schéma ?")
    assert err == "" and "alimentation" in ok
    empty, err = di.clean_focus("")
    assert empty == "" and err == ""
    bad = (
        "which parts (DRE-EP, DEMUX, RAS, SMPS) receive power, "
        "voltages P5V, P2V5, from PSU"
    )
    _text, err = di.clean_focus(bad)
    assert "focus" in err
    prompt, err = di.build_prompt("Où circule l'alimentation sur ce schéma ?")
    assert err == "" and prompt.startswith(di.PROMPT) and "alimentation" in prompt
    assert "P5V" not in prompt


def test_tool_signature_is_path_and_optional_focus():
    params = inspect.signature(mcp.doc_describe_image).parameters
    assert set(params) == {"file", "focus", "case_dir"}


def test_question_text_is_rejected(tmp_path: Path):
    path, err = di.resolve_image(tmp_path, "Décris les alimentations P5V et SMPS\n")
    assert path is None
    assert "chemin" in err


def test_pdf_is_rejected(tmp_path: Path):
    pdf = tmp_path / "sources" / "spec.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF")
    path, err = di.resolve_image(tmp_path, "sources/spec.pdf")
    assert path is None
    assert "PNG" in err


def test_missing_png(tmp_path: Path):
    path, err = di.resolve_image(tmp_path, "extracts/absent.png")
    assert path is None
    assert err == "fichier absent"


def test_outside_case_is_rejected(tmp_path: Path):
    outside = tmp_path.parent / "ailleurs.png"
    outside.write_bytes(b"png")
    path, err = di.resolve_image(tmp_path, str(outside))
    assert path is None
    assert "affaire" in err
    outside.unlink()


def test_env_ref_is_not_sent_as_the_key(monkeypatch):
    monkeypatch.setattr(di, "env_value", lambda name: "cle-reelle" if name == "ALBERT_API_KEY" else "")
    assert di.expand_secret("{env:ALBERT_API_KEY}") == "cle-reelle"
    assert di.expand_secret("https://albert.example/v1") == "https://albert.example/v1"
    assert di.expand_secret("{env:ABSENTE}") == ""


def test_gateway_model_strips_provider_prefix(monkeypatch):
    monkeypatch.setattr(di, "env_value", lambda name: "albert/gemma-4-31b-it" if name == "MODEL_VISION" else "")
    assert di.gateway_model() == "gemma-4-31b-it"


def test_describe_posts_fixed_prompt(tmp_path: Path, monkeypatch):
    png = tmp_path / "extracts" / "page.png"
    png.parent.mkdir()
    png.write_bytes(b"\x89PNG\r\n")
    captured = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {"choices": [{"message": {"content": "- Sujet : schema"}}]}
            ).encode()

    def fake_urlopen(req, timeout=0):
        captured["body"] = json.loads(req.data.decode())
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        return Resp()

    monkeypatch.setattr(di.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        di, "provider_credentials",
        lambda name: ("https://albert.example/v1", "secret") if name == "albert" else ("", ""),
    )
    monkeypatch.setattr(di, "env_value", lambda name: {
        "LAB_GATEWAY_URL": "http://sidonie.example:8081/v1",
        "LAB_LLM_API_KEY": "",
        "MODEL_VISION": "albert/gemma-4-31b-it",
    }.get(name, ""))
    code = di.main(["--file", "extracts/page.png", "--root", str(tmp_path)])
    assert code == 0
    content = captured["body"]["messages"][0]["content"]
    assert content[0]["text"] == di.PROMPT
    assert "P5V" not in content[0]["text"]
    assert captured["body"]["model"] == "gemma-4-31b-it"
    assert "albert.example" in captured["url"]
    assert "sidonie" not in captured["url"]
    assert "secret" not in json.dumps(captured["body"])


def test_mcp_wrapper_returns_block(tmp_path: Path, monkeypatch):
    png = tmp_path / "extracts" / "page.png"
    png.parent.mkdir()
    png.write_bytes(b"\x89PNG\r\n")

    def fake_run(name, args, cwd):
        assert name == "describe_image.py"
        assert args[0] == "--file"
        assert "P5V" not in args[1]
        return 0, "- Sujet : bus\n- Elements : fleches\n", ""

    monkeypatch.setattr(mcp, "run_script", fake_run)
    monkeypatch.setattr(mcp, "resolve_case", lambda case_dir="": tmp_path)
    text = mcp.doc_describe_image(file="extracts/page.png")
    assert "Sujet" in text
    assert "NOTES.md" in text
