#!/usr/bin/env python3
"""Démarre zotero-mcp-server avec certifi plus les racines Windows.

À lancer avec le Python de `.venv-zotero`. L'environnement est posé avant
l'import : requests et httpx lisent le bundle au moment de l'appel.
"""

from __future__ import annotations

import os
import runpy
import sys

from web_trust import write_requests_bundle


def main() -> None:
    try:
        bundle = write_requests_bundle()
    except OSError:
        bundle = None
    if bundle is not None:
        os.environ["REQUESTS_CA_BUNDLE"] = str(bundle)
        os.environ["SSL_CERT_FILE"] = str(bundle)
        os.environ["CURL_CA_BUNDLE"] = str(bundle)
    from zotero_find_file import ensure_plugin
    from zotero_find_file import install as install_find_file
    from zotero_linked_url import install

    install()
    install_find_file()
    ensure_plugin()
    sys.argv = [sys.argv[0], "serve", "--transport", "stdio"]
    runpy.run_module("zotero_mcp.cli", run_name="__main__")


if __name__ == "__main__":
    main()
