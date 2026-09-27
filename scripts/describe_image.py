#!/usr/bin/env python3
"""
agent-lab :: describe_image.py

Decrit un PNG deja sur disque. Le prompt est fige ici : l'appelant ne peut
pas passer une question, des tensions, des noms de blocs ou un resume.
C'est voulu. Un `task` vers l'agent vision laisse le pere ecrire ce texte,
et le modele qui voit le retrouve sur l'image.

Usage
-----
  describe_image.py --file extracts/spec.pdf.p4.png --root .

Codes de sortie
---------------
  0 ok
  2 usage (pas une image, chemin hors affaire, texte a la place d'un chemin)
  3 fichier absent
  4 gateway ou modele absent
  5 gateway en erreur
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

VERSION = "1.0.0"
MAX_BYTES = 20 * 1024 * 1024
SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
PROMPT = (
    "Tu lis les pixels d'une figure de dossier technique. "
    "Tu ne connais pas le dossier. "
    "Tu écris en français, pour quelqu'un qui ne voit pas l'image : "
    "tout ce qui est écrit ou dessiné, aucun commentaire.\n\n"
    "Les quatre lignes suivantes disent où regarder. "
    "Elles ne sont pas le plan de ta réponse. "
    "Une figure peut en mélanger plusieurs.\n"
    "- Schéma ou synoptique : chaque bloc, sa forme, son libellé, le texte dedans ; "
    "chaque flèche, son origine, sa destination, son libellé, son sens.\n"
    "- Graphique : le type de tracé, les titres d'axes, les unités écrites, "
    "chaque courbe ou série, la légende.\n"
    "- Tableau : les en-têtes, puis chaque cellule lisible avec sa ligne et sa colonne.\n"
    "- Capture : les zones et le texte lisible.\n\n"
    "Recopie chaque libellé tel qu'il est écrit, abréviation comprise. "
    "Une forme ou un trait se décrit sans nom si aucun nom n'est écrit. "
    "N'ajoute aucun nom, aucun chiffre, aucune unité, aucune légende absents de la figure. "
    "Un mot qui n'est pas sur l'image est absent, même s'il apparaît dans la question. "
    "Texte illisible : [illisible]. Tu ne le devines pas.\n\n"
    "Rends exactement ces lignes, dans cet ordre. "
    "Une ligne sans objet sur la figure se termine par « aucune ».\n"
    "- Sujet :\n"
    "- Éléments :\n"
    "- Liaisons :\n"
    "- Texte lu :\n"
    "- Tableaux / axes :\n"
    "- Zone : une position (haut, bas, gauche, droite) où un texte est illisible, ou « aucune »\n"
    "- Doutes :"
)
FOCUS_INTRO = (
    "\n\nQuestion, pour orienter le regard seulement. "
    "Ses mots ne sont pas des libellés : "
    "tu ne les recopies que s'ils sont écrits sur l'image.\n"
)


def home_dir() -> Path:
    return Path(os.environ.get("AGENT_LAB_HOME") or Path(__file__).resolve().parent.parent)


def env_value(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    dotenv = home_dir() / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if stripped.startswith(name + "="):
                found = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                if found:
                    return found
    return ""


def gateway_model() -> str:
    """ID envoye a l'API. `albert/gemma-4-31b-it` devient `gemma-4-31b-it`."""
    _base, _key, model, _source = vision_target()
    return model


def expand_secret(value: str) -> str:
    """Kilo stocke souvent `{env:NOM}` a la place du secret. On resout NOM."""
    match = re.fullmatch(r"\{env:([A-Za-z0-9_]+)\}", (value or "").strip())
    if not match:
        return value or ""
    return env_value(match.group(1))


def provider_credentials(name: str) -> tuple[str, str]:
    """baseURL et apiKey du provider Kilo. Pas le gateway Sidonie."""
    path = Path.home() / ".config" / "kilo" / "kilo.jsonc"
    if not path.is_file():
        return "", ""
    config_dir = Path(__file__).resolve().parent.parent / "config"
    if str(config_dir) not in sys.path:
        sys.path.insert(0, str(config_dir))
    import detect_kilo

    data = json.loads(detect_kilo.strip_jsonc(path.read_text(encoding="utf-8")))
    opts = ((data.get("provider") or {}).get(name) or {}).get("options") or {}
    base = expand_secret(opts.get("baseURL") or "").rstrip("/")
    key = expand_secret(opts.get("apiKey") or "")
    return base, key


def vision_target() -> tuple[str, str, str, str]:
    """URL, cle, Model ID, nom affiche dans l'erreur.

    `albert/gemma-4-31b-it` part vers le provider `albert` de kilo.jsonc.
    Un ID nu, ou `sidonie/...`, part vers LAB_GATEWAY_URL.
    """
    raw = env_value("MODEL_VISION") or env_value("LAB_MODEL_VISION")
    if "/" in raw:
        provider, model = raw.split("/", 1)
        if provider and provider != "sidonie":
            base, key = provider_credentials(provider)
            return base, key, model, provider
        return env_value("LAB_GATEWAY_URL"), env_value("LAB_LLM_API_KEY"), model, "sidonie"
    return env_value("LAB_GATEWAY_URL"), env_value("LAB_LLM_API_KEY"), raw, "LAB_GATEWAY_URL"


def resolve_image(root: Path, file: str) -> tuple[Path | None, str]:
    raw = file or ""
    if "\n" in raw or "\r" in raw or len(raw) > 400:
        return None, "file est un chemin d'image, pas une question ni un brief"
    text = raw.strip()
    if not text:
        return None, "file est un chemin d'image, pas une question ni un brief"
    path = Path(text)
    if not path.is_absolute():
        path = root / path
    try:
        path = path.resolve()
        root_resolved = root.resolve()
    except OSError as exc:
        return None, str(exc)
    if path.suffix.lower() not in SUFFIXES:
        return None, "file doit etre un PNG, JPEG, WEBP ou GIF deja rendu"
    try:
        path.relative_to(root_resolved)
    except ValueError:
        return None, "file doit rester dans le dossier d'affaire"
    if not path.is_file():
        return None, "fichier absent"
    if path.stat().st_size > MAX_BYTES:
        return None, "image trop lourde (plafond 20 Mo)"
    return path, ""


def clean_focus(focus: str) -> tuple[str, str]:
    """Une question courte. Pas de chiffre, pas de liste, pas d'exemple."""
    text = (focus or "").strip()
    if not text:
        return "", ""
    lowered = text.lower()
    if (
        "\n" in text
        or "\r" in text
        or len(text) > 120
        or len(text.split()) > 16
        or any(c.isdigit() for c in text)
        or any(c in text for c in ",;:/")
        or "par exemple" in lowered
        or "e.g" in lowered
        or "etc" in lowered
    ):
        return "", "focus : une question courte, sans chiffre, sans liste, sans exemple"
    return text, ""


def build_prompt(focus: str = "") -> tuple[str, str]:
    cleaned, err = clean_focus(focus)
    if err:
        return "", err
    if not cleaned:
        return PROMPT, ""
    return PROMPT + FOCUS_INTRO + cleaned, ""


def describe(png: bytes, base: str, key: str, model: str, prompt: str) -> str:
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 1200,
        "messages": [
            {
                "role": "user",
                "content": [
                        {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": "data:image/png;base64,"
                            + base64.b64encode(png).decode()
                        },
                    },
                ],
            }
        ],
    }
    req = urllib.request.Request(
        f"{base.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"gateway HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        host = urlparse(base).netloc or base
        raise RuntimeError(f"gateway injoignable ({host}): {exc}") from exc
    choice = (body.get("choices") or [{}])[0].get("message", {})
    return (choice.get("content") or "").strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="describe_image.py")
    ap.add_argument("--file", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--focus", default="")
    args = ap.parse_args(argv)
    root = Path(args.root)
    path, err = resolve_image(root, args.file)
    if path is None:
        code = 3 if err == "fichier absent" else 2
        print(err, file=sys.stderr)
        return code
    prompt, focus_err = build_prompt(args.focus)
    if focus_err:
        print(focus_err, file=sys.stderr)
        return 2
    base, key, model, source = vision_target()
    if not (base and model):
        print(
            f"endpoint absent pour {source}. "
            "Un ID albert/... se lit dans kilo.jsonc (provider albert). "
            "Un ID nu utilise LAB_GATEWAY_URL.",
            file=sys.stderr,
        )
        return 4
    if not key and source != "sidonie" and source != "LAB_GATEWAY_URL":
        print(
            f"cle absente pour le provider {source}. "
            "Si kilo.jsonc contient {{env:NOM}}, NOM doit etre dans "
            "l'environnement ou dans .env.",
            file=sys.stderr,
        )
        return 4
    try:
        text = describe(path.read_bytes(), base, key, model, prompt)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 5
    if not text:
        print("reponse vide", file=sys.stderr)
        return 5
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
