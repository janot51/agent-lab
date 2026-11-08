"""zotero_find_file demande à Zotero le PDF, sans fetch éditeur."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


def _load():
    path = HOME / "scripts" / "zotero_find_file.py"
    spec = importlib.util.spec_from_file_location("zotero_find_file", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Response:
    def __init__(self, status: int, body: dict):
        self.status = status
        self._body = json.dumps(body).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_normalize_key_accepts_eight_characters():
    mod = _load()
    assert mod.normalize_key(" syfw789n ") == "SYFW789N"
    assert mod.normalize_key("SHORT") is None
    assert mod.normalize_key("HAS SPACE") is None
    assert mod.normalize_key("https://doi.org/10.1/x") is None


def test_interpret_states():
    mod = _load()
    assert "n'est pas lancé" in mod.interpret(0, None, key="SYFW789N")
    assert "pas chargé" in mod.interpret(404, None, key="SYFW789N")
    assert "fiche introuvable" in mod.interpret(
        404, {"error": "fiche introuvable"}, key="SYFW789N"
    )
    assert "clé d'item invalide" in mod.interpret(
        400, {"error": "clé d'item invalide"}, key="SYFW789N"
    )
    attached = mod.interpret(
        200,
        {"found": True, "title": "Full Text", "attachmentKey": "ABCD2345"},
        key="SYFW789N",
    )
    assert "a attaché" in attached and "ABCD2345" in attached
    already = mod.interpret(
        200,
        {"already": True, "title": "PDF", "attachmentKey": "ABCD2345"},
        key="SYFW789N",
    )
    assert "déjà présent" in already
    missing = mod.interpret(
        200, {"found": False, "doi": "10.1017/dsj.2024.8"}, key="SYFW789N"
    )
    assert "n'a pas trouvé" in missing and "10.1017/dsj.2024.8" in missing


def test_request_posts_the_key_and_does_not_fetch_a_publisher():
    mod = _load()
    seen: list = []

    def opener(request, timeout):
        seen.append((request.full_url, request.data, timeout))
        return _Response(
            200,
            {"found": True, "title": "Full Text", "attachmentKey": "CHILDKEY"},
        )

    msg = mod.request_find_file("fzcwel9j", opener=opener, timeout=12)
    assert "a attaché" in msg
    assert seen[0][0] == mod.FIND_FILE_URL
    assert json.loads(seen[0][1]) == {"key": "FZCWEL9J"}
    assert seen[0][2] == 12
    assert "cambridge.org" not in seen[0][0]


def test_request_reports_a_closed_zotero():
    mod = _load()

    def opener(request, timeout):
        raise mod.urllib.error.URLError("refus")

    msg = mod.request_find_file("SYFW789N", opener=opener)
    assert "n'est pas lancé" in msg


def test_request_rejects_a_bad_key_without_calling():
    mod = _load()
    called = False

    def opener(request, timeout):
        nonlocal called
        called = True
        raise AssertionError("pas d'appel")

    msg = mod.request_find_file("pas-une-cle", opener=opener)
    assert msg.startswith("Error:")
    assert called is False


def test_shipped_manifest_has_the_update_url_zotero_requires():
    manifest = json.loads(
        (HOME / "plugins" / "zotero-find-file" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    zotero = manifest["applications"]["zotero"]
    assert zotero["id"] == "agent-lab-find-file@agent-lab"
    assert zotero["update_url"].startswith("https://")
    assert zotero["strict_max_version"]


def test_profile_and_plugin_proxy(tmp_path):
    mod = _load()
    ini = tmp_path / "profiles.ini"
    ini.write_text(
        "[Profile0]\nName=default\nIsRelative=1\nPath=Profiles/abc.default\nDefault=1\n",
        encoding="utf-8",
    )
    profile = mod.profile_dir_from_ini(ini)
    assert profile == tmp_path / "Profiles" / "abc.default"
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    (plugin / "manifest.json").write_text("{}\n", encoding="utf-8")
    (plugin / "bootstrap.js").write_text("function startup() {}\n", encoding="utf-8")
    installed = mod.install_plugin(profile, plugin)
    assert installed.is_dir()
    assert (installed / "manifest.json").read_text(encoding="utf-8") == "{}\n"
    assert (installed / "bootstrap.js").is_file()
    user_js = (profile / "user.js").read_text(encoding="utf-8")
    assert "extensions.autoDisableScopes" in user_js
    assert 'user_pref("extensions.startupScanScopes", 1);' in user_js
    mod.install_plugin(profile, plugin)
    again = (profile / "user.js").read_text(encoding="utf-8")
    assert again.count("autoDisableScopes") == 1
    assert again.count("startupScanScopes") == 1
    (profile / "addonStartup.json.lz4").write_text("x", encoding="utf-8")
    (profile / "extensions.json").write_text("{}", encoding="utf-8")
    mod.clear_addon_cache(profile)
    assert not (profile / "addonStartup.json.lz4").exists()
    assert not (profile / "extensions.json").exists()


def test_install_registers_find_file_once():
    if sys.platform == "win32":
        zpy = HOME / ".venv-zotero" / "Scripts" / "python.exe"
    else:
        zpy = HOME / ".venv-zotero" / "bin" / "python"
    if not zpy.is_file():
        return
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, {str(HOME / 'scripts')!r})\n"
        "from zotero_find_file import install\n"
        "install()\n"
        "from zotero_mcp._app import mcp\n"
        "tools = [\n"
        "    t for t in mcp._local_provider._components.values()\n"
        "    if getattr(t, 'name', None) == 'zotero_find_file'\n"
        "]\n"
        "assert len(tools) == 1\n"
        "assert '403' in (tools[0].description or '')\n"
        "install()\n"
        "again = [\n"
        "    t for t in mcp._local_provider._components.values()\n"
        "    if getattr(t, 'name', None) == 'zotero_find_file'\n"
        "]\n"
        "assert len(again) == 1\n"
    )
    proc = subprocess.run(
        [str(zpy), "-c", code],
        cwd=HOME,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
