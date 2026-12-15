#!/usr/bin/env python3
"""Lance Kilo en discussion dans le dossier d'affaire (`kilo -c`)."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agentlab_cli import find_case  # noqa: E402

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))
import detect_kilo  # noqa: E402

MCP_SERVER = detect_kilo.MCP_SERVER


def kilo_config_path() -> Path:
    return Path.home() / ".config" / "kilo" / "kilo.jsonc"


def config_has_lab_mcp() -> bool:
    path = kilo_config_path()
    if not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return False
    if f'"{MCP_SERVER}"' not in text and MCP_SERVER not in text:
        return False
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return MCP_SERVER in text and '"mcp"' in text
    mcp = data.get("mcp") or {}
    server = mcp.get(MCP_SERVER) or {}
    return bool(server.get("enabled", True))


def find_kilo_exe() -> Path | None:
    override = os.environ.get("KILO_EXE", "").strip()
    if override:
        path = Path(override)
        if path.is_file():
            return path
    profile = os.environ.get("USERPROFILE") or str(Path.home())
    pattern = (
        Path(profile)
        / ".vscode"
        / "extensions"
        / "kilocode.kilo-code-*-win32-x64"
        / "bin"
        / "kilo.exe"
    )
    matches = sorted(glob.glob(str(pattern)), reverse=True)
    for match in matches:
        candidate = Path(match)
        if candidate.is_file():
            return candidate
    return None


# --------------------------------------------------------------------------
# Une seule Eliza par affaire : deux `kilo -c` reprennent la meme discussion
# et peuvent ecrire en meme temps dans NOTES.md. Un verrou par affaire, hors de
# l'affaire (%LOCALAPPDATA%\agent-lab\eliza-ouvertes), avec le processus qui la tient.

FORCER_ENV = "AGENTLAB_ELIZA_DOUBLE"


def verrous_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "state")
    return Path(base) / "agent-lab" / "eliza-ouvertes"


def verrou_path(case: Path) -> Path:
    cle = hashlib.sha1(os.path.normcase(str(case.resolve())).encode("utf-8")).hexdigest()[:16]
    return verrous_dir() / f"{cle}.json"


def processus_vivant(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def lire_verrou(case: Path) -> dict | None:
    """Le verrou de l'affaire s'il est tenu par un processus vivant, sinon None."""
    p = verrou_path(case)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        pid = int(data.get("pid", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return data if processus_vivant(pid) else None


def ecrire_verrou(case: Path, pid: int) -> None:
    p = verrou_path(case)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"pid": pid, "affaire": str(case), "depuis": time.strftime("%Y-%m-%d %H:%M")}
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def liberer_verrou(case: Path, pid: int) -> None:
    """Retire le verrou seulement s'il est encore a ce processus."""
    p = verrou_path(case)
    try:
        if int(json.loads(p.read_text(encoding="utf-8")).get("pid", 0)) == pid:
            p.unlink()
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def message_deja_ouverte(case: Path, info: dict) -> str:
    return (
        f"Eliza est déjà ouverte sur cette affaire ({case.name}), "
        f"depuis {info.get('depuis', '?')} (processus {info.get('pid')}).\n"
        "Reprends ce terminal-là : deux Eliza sur la même affaire reprennent la même "
        "discussion et peuvent écrire en même temps dans NOTES.md.\n"
        f"Pour en ouvrir une deuxième quand même : définir {FORCER_ENV}=1."
    )


def in_windows_terminal(env: dict[str, str] | None = None) -> bool:
    current = env if env is not None else os.environ
    return bool(current.get("WT_SESSION")) and not current.get("AGENTLAB_KILO_CONHOST")


def conhost_exe() -> Path | None:
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    path = Path(root) / "System32" / "conhost.exe"
    return path if path.is_file() else None


def launch_kilo(
    kilo: Path,
    case: Path,
    *,
    env: dict[str, str] | None = None,
    runner=subprocess.run,
    popen=subprocess.Popen,
) -> int:
    """Lance `kilo -c`. Sous Windows Terminal, reouvre dans le Console Host :
    WT vole Ctrl+Shift+V / Shift+Insert, le TUI ne recoit alors aucun collage."""
    args = [str(kilo), "-c"]
    current = env if env is not None else os.environ
    if os.name == "nt" and in_windows_terminal(current):
        host = conhost_exe()
        if host is not None:
            child_env = dict(current)
            child_env["AGENTLAB_KILO_CONHOST"] = "1"
            child_env.pop("WT_SESSION", None)
            proc = popen([str(host), "--", *args], cwd=str(case), env=child_env)
            # Kilo continue dans la fenetre Console Host apres notre sortie :
            # c'est elle qui tient le verrou (s'il est a nous).
            pid = getattr(proc, "pid", None)
            if isinstance(pid, int):
                verrou = verrou_path(case)
                try:
                    if int(json.loads(verrou.read_text(encoding="utf-8")).get("pid", 0)) == os.getpid():
                        ecrire_verrou(case, pid)
                except (OSError, ValueError, TypeError, AttributeError):
                    pass
            return 0
    proc = runner(args, cwd=str(case))
    return int(proc.returncode or 0)


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    start = Path(args[0]) if args else Path.cwd()
    case = find_case(start)
    if case is None:
        print(
            "Aucune affaire trouvée. Placez-vous dans un dossier qui contient "
            "sources/, extracts/, output/ et analysis/.",
            file=sys.stderr,
        )
        return 3
    if not config_has_lab_mcp():
        print(
            f"Le MCP {MCP_SERVER} n'est pas dans ~/.config/kilo/kilo.jsonc.\n"
            "Lancez .\\install.ps1 -ApplyConfig (detect_kilo --apply), "
            "puis fermez et rouvrez Kilo.",
            file=sys.stderr,
        )
        return 4
    kilo = find_kilo_exe()
    if kilo is None:
        print(
            "kilo.exe introuvable. Définissez KILO_EXE ou installez l'extension "
            "kilocode.kilo-code dans VS Code.",
            file=sys.stderr,
        )
        return 5
    detect_kilo.install_tui(kilo_config_path().parent)
    if not os.environ.get(FORCER_ENV):
        info = lire_verrou(case)
        if info is not None:
            print(message_deja_ouverte(case, info), file=sys.stderr)
            return 6
    moi = os.getpid()
    ecrire_verrou(case, moi)
    try:
        return launch_kilo(kilo, case)
    finally:
        liberer_verrou(case, moi)


if __name__ == "__main__":
    raise SystemExit(main())
