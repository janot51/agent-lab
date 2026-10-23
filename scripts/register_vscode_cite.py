#!/usr/bin/env python3
"""Met a jour extensions.json pour pointer vers agent-lab.cite-<version> installee."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main() -> int:
    ext_json = Path(os.environ.get("CITE_EXT_JSON", ""))
    dest = Path(os.environ.get("CITE_DEST", ""))
    ver = os.environ.get("CITE_VER", "")
    if not ext_json.is_file() or not dest.is_dir() or not ver:
        print("CITE_EXT_JSON, CITE_DEST, CITE_VER requis", file=sys.stderr)
        return 2
    data = json.loads(ext_json.read_text(encoding="utf-8"))
    data = [e for e in data if (e.get("identifier") or {}).get("id") != "agent-lab.cite"]
    posix = "/" + dest.as_posix()
    if len(posix) > 2 and posix[2] == ":":
        posix = "/" + posix[1].lower() + posix[2:]
    external = "file:///" + dest.as_posix().replace(":", "%3A", 1)
    data.append(
        {
            "identifier": {"id": "agent-lab.cite"},
            "version": ver,
            "location": {
                "$mid": 1,
                "fsPath": str(dest),
                "_sep": 1,
                "external": external,
                "path": posix,
                "scheme": "file",
            },
            "relativeLocation": "agent-lab.cite-" + ver,
        }
    )
    ext_json.write_text(json.dumps(data), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
