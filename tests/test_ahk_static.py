"""Contrôles statiques du script AutoHotkey et de install.ps1."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AHK = ROOT / "tools" / "agent-lab.ahk"
INSTALL = ROOT / "install.ps1"


def test_ahk_file_exists_and_is_v2():
    assert AHK.is_file()
    text = AHK.read_text(encoding="utf-8")
    assert "#Requires AutoHotkey v2" in text


@pytest.mark.parametrize(
    "token",
    [
        "RegWrite",
        "RegDelete",
        "HKCU",
        "HKLM",
        "CurrentVersion\\Run",
        "shell:startup",
        "A_Startup",
        "UrlDownload",
        "Download(",
        "WinHttp",
        "XMLHTTP",
        "MSXML",
        "InternetOpen",
        "ADODB",
        "WScript",
        "cmd.exe",
        "powershell",
        "pwsh",
        "RunAs",
        "FileDelete",
        "FileMove",
        "FileCopy",
        "DirDelete",
        "#Include",
        "SendTo",
    ],
)
def test_ahk_has_no_forbidden_tokens(token: str):
    text = AHK.read_text(encoding="utf-8")
    assert token.casefold() not in text.casefold()


def test_ahk_has_no_url_literals():
    text = AHK.read_text(encoding="utf-8")
    assert not re.search(r"[a-z]+://", text, flags=re.IGNORECASE)


def test_ahk_single_run_call():
    text = AHK.read_text(encoding="utf-8")
    assert len(re.findall(r"\bRun\(", text)) == 1
    assert len(re.findall(r"\bRunWait\(", text)) == 0


def test_ahk_com_objects_closed_list():
    text = AHK.read_text(encoding="utf-8")
    for match in re.finditer(r'ComObject\(\s*"([^"]+)"\s*\)', text):
        assert match.group(1) == "Shell.Application"


def test_ahk_config_block_before_functions():
    text = AHK.read_text(encoding="utf-8")
    first_fn = re.search(r"^\w+\([^)]*\)\s*\{", text, flags=re.MULTILINE)
    assert first_fn is not None
    head = text[: first_fn.start()]
    for name in ("HotkeyAdd", "HotkeyCite", "HotkeyChat", "CopyKeys"):
        assert name in head


def test_ahk_capture_uses_prev_text_not_clipboard_all():
    text = AHK.read_text(encoding="utf-8")
    start = text.index("CaptureSelectionText()")
    end = text.index("AddFromExplorer")
    block = text[start:end]
    assert "prevText" in block
    assert "return saved" not in block


def test_ahk_explorer_uses_selected_items_not_folder_items():
    text = AHK.read_text(encoding="utf-8")
    start = text.index("ExplorerContext()")
    end = text.index("WriteHandoff")
    block = text[start:end]
    assert "SelectedItems" in block
    assert ".Items()" not in block


def test_ahk_command_line_has_no_user_text():
    text = AHK.read_text(encoding="utf-8")
    start = text.index("RunHelper(")
    end = text.index("CaptureSelectionText(")
    body = text[start:end]
    forbidden = (
        "A_Clipboard",
        "itemsText",
        "selected",
        "ctx.",
        "CaptureSelectionText",
    )
    for token in forbidden:
        assert token not in body
    assert "Format(" in body
    assert "--from-file" in body
    assert "handoffPath" in body
    assert len(re.findall(r"\bRun\(", body)) == 1


def test_install_doc_uninstall_ahk_does_not_stop_running_script():
    doc = (ROOT / "docs" / "install.md").read_text(encoding="utf-8")
    assert "-UninstallAhk" in doc
    assert "ne ferme pas" in doc.casefold()


def test_docs_markdown_has_no_bel_character():
    for path in (ROOT / "docs").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "\x07" not in text, f"BEL (\\x07) dans {path.name}"


def test_ahk_startup_missing_files_uses_msgbox_not_tip_before_exit():
    text = AHK.read_text(encoding="utf-8")
    start = text.index("if (!FileExist(HelperPy)")
    end = text.index("Tip(text)", start)
    block = text[start:end]
    assert "ExitApp" in block
    assert "MsgBox(" in block
    tip_idx = block.rfind("Tip(")
    exit_idx = block.rfind("ExitApp")
    assert tip_idx == -1 or tip_idx > exit_idx
    assert block.rfind("MsgBox(") < exit_idx


def test_ahk_console_python_for_add_and_chat():
    text = AHK.read_text(encoding="utf-8")
    assert "python.exe" in text
    assert "pythonw.exe" in text
    assert re.search(r'visible\s*\?\s*PythonExe\s*:\s*PythonWExe', text)
    assert 'RunHelper("add"' in text.replace(" ", "") or 'RunHelper("add", handoff, true)' in text
    assert "RunHelper(\"cite\", handoff, false)" in text
    assert "RunHelper(\"chat\", handoff, true)" in text


def test_install_ps1_install_web_uses_npm_cmd():
    text = INSTALL.read_text(encoding="utf-8")
    assert "Get-Command npm.cmd" in text
    assert "& npm ci" not in text
    assert "npm.ps1" in text
    assert "ExecutionPolicy" in text


def test_requirements_keep_pymupdf_line_1():
    """pymupdf4llm 2.0 est un stub : sans borne haute, pip casse l'install 1.x."""
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "pymupdf4llm>=0.0.17,<2" in req
    assert "pymupdf-layout>=1.25,<2" in req
    text = INSTALL.read_text(encoding="utf-8")
    assert "--force-reinstall pymupdf pymupdf4llm" not in text
    assert "pymupdf4llm>=0.0.17,<2" in text
    assert "pip uninstall -y pymupdf-layout pymupdf4llm pymupdf" in text


def test_install_ps1_pymupdf_check_does_not_redirect_stderr():
    text = INSTALL.read_text(encoding="utf-8")
    assert 'pymupdf4llm.VERSION)" 2>&1' not in text
    assert "sys.stderr=sys.stdout" in text
    assert "foreach ($attempt in 1, 2, 3)" in text
    assert "onnxruntime" in text
    assert "Descripteur non valide" in text
    assert "venv_sitecustomize.py" in text
    assert "sitecustomize.py" in text


def test_install_ps1_declares_ahk_switches():
    text = INSTALL.read_text(encoding="utf-8")
    assert "[switch]$InstallAhk" in text
    assert "[switch]$UninstallAhk" in text


def test_install_ps1_ahk_is_opt_in():
    text = INSTALL.read_text(encoding="utf-8")
    assert "if ($InstallAhk)" in text
    assert "$InstallAhk =" not in text


def test_install_ps1_has_no_registry_or_startup_writes():
    text = INSTALL.read_text(encoding="utf-8")
    start = text.find("function Install-AgentLabAhk")
    end = text.find("function Uninstall-AgentLabAhk")
    assert start != -1 and end != -1
    uninstall_end = text.find("# --------------------------------------------------------------------------- #", end)
    block = text[start:uninstall_end]
    forbidden = [
        "CurrentVersion\\Run",
        "Set-ItemProperty",
        "New-ItemProperty",
        "reg add",
        "shell:startup",
        "GetFolderPath('Startup')",
        'GetFolderPath("Startup")',
        "HKCU",
        "HKLM",
        "Invoke-Expression",
        "Start-Process",
    ]
    for token in forbidden:
        assert token not in block


def test_install_ps1_ahk_warns_about_dsi():
    text = INSTALL.read_text(encoding="utf-8")
    assert "DSI" in text


def test_install_ps1_chat_sendto_uses_conhost():
    text = INSTALL.read_text(encoding="utf-8")
    start = text.index("function Install-AgentLabSendTo")
    end = text.index("function Uninstall-AgentLabSendTo")
    block = text[start:end]
    assert r"System32\conhost.exe" in block
    assert 'agent-lab (ouvrir le chat)' in block
    assert "-- " in block
    assert "agentlab_chat.py" in block


