#!/usr/bin/env python3
"""
Crée une issue sur GitHub sans gh : token via `git credential fill`.

Usage
-----
  python scripts/create_github_issue.py --title "..." --body-file issue.md
  python scripts/create_github_issue.py --title "..." --body "texte court" --label bug
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request

DEFAULT_REPO = "janot51/agent-lab"


def _github_token() -> str:
    inp = "protocol=https\nhost=github.com\n\n"
    out = subprocess.run(
        ["git", "credential", "fill"],
        input=inp,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    creds = {}
    for line in out.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            creds[k] = v
    token = creds.get("password") or creds.get("token")
    if not token:
        sys.exit("aucun token GitHub via git credential (git auth / credential manager)")
    return token


def create_issue(repo: str, title: str, body: str, labels: list[str]) -> dict:
    token = _github_token()
    payload: dict = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-lab/create_github_issue",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        sys.exit(f"API GitHub {e.code}: {detail}")


def main() -> None:
    p = argparse.ArgumentParser(description="Créer une issue GitHub (sans gh CLI).")
    p.add_argument("--repo", default=DEFAULT_REPO, help=f"défaut : {DEFAULT_REPO}")
    p.add_argument("--title", required=True)
    p.add_argument("--body", default="", help="corps Markdown")
    p.add_argument("--body-file", type=argparse.FileType("r", encoding="utf-8"))
    p.add_argument("--label", action="append", default=[], dest="labels")
    args = p.parse_args()
    body = args.body
    if args.body_file:
        body = args.body_file.read()
    if not body.strip():
        sys.exit("corps vide : --body ou --body-file requis")
    data = create_issue(args.repo, args.title, body, args.labels)
    print(data["html_url"])
    print(f"#{data['number']}", file=sys.stderr)


if __name__ == "__main__":
    main()
