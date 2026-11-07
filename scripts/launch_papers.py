#!/usr/bin/env python3
"""Démarre paper-search-mcp avec certifi plus les racines Windows.

À lancer avec le Python de `.venv-web`. L'environnement est posé avant
l'import : requests lit REQUESTS_CA_BUNDLE au moment de l'appel.
"""

from __future__ import annotations

import os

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
    from papers_query import install

    install()
    from paper_search_mcp.server import main as serve

    serve()


if __name__ == "__main__":
    main()
