#!/usr/bin/env python3
"""
agent-lab :: mcp_smoke.py

Preuve de bout en bout de la facade MCP, par un VRAI client MCP sur stdio :
handshake, liste des tools, puis le parcours complet d'une affaire.

  case_init -> doc_inventory -> doc_extract -> doc_render_pages -> doc_write_docx -> case_lint

C'est ce test qui repond a la question "le serveur repond-il vraiment ?", que
ni la lecture du code ni un import ne peuvent trancher.

Usage : python tests/mcp_smoke.py [--keep]
"""
from __future__ import annotations

import argparse
import asyncio
import shutil
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
SERVER = HOME / "mcp" / "agent_lab_doc.py"
FIXTURES = HOME / "tests" / "fixtures" / "generated" / "sources"


def text_of(result) -> str:
    parts = []
    for item in result.content:
        parts.append(getattr(item, "text", "") or "")
    return "\n".join(parts).strip()


def banner(title: str) -> None:
    print("\n" + "=" * 74)
    print(title)
    print("=" * 74)


async def run(case: Path) -> int:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
        cwd=str(case),
        env={"AGENT_LAB_HOME": str(HOME)},
    )

    failures: list[str] = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            banner(f"handshake OK - {len(names)} tools exposes")
            for tool in sorted(tools.tools, key=lambda t: t.name):
                # mcp 2.x expose input_schema, mcp 1.x exposait inputSchema.
                schema = (
                    getattr(tool, "input_schema", None)
                    or getattr(tool, "inputSchema", None)
                    or {}
                )
                required = schema.get("required", [])
                params_list = sorted(schema.get("properties", {}))
                print(f"  {tool.name}({', '.join(params_list)})")
                if required:
                    print(f"      requis : {required}")
            expected = {
                "case_init",
                "case_lint",
                "doc_check_citations",
                "doc_sources_table",
                "doc_describe_image",
                "doc_extract",
                "doc_extract_annot",
                "doc_inventory",
                "doc_render_pages",
                "doc_stage_image",
                "doc_write_docx",
                "doc_write_pdf",
                "doc_write_xlsx",
                "wiki_get",
                "wiki_search",
                "wiki_stage",
                "wiki_unstage",
                "mail_get",
                "mail_search",
                "mail_stage",
                "mail_unstage",
                "mail_export_attachment",
                "carte_search",
                "carte_get",
                "carte_stage",
                "carte_unstage",
                "carte_report",
                "carte_fts",
                "doc_open_source",
                "case_digest",
            }
            missing = expected - set(names)
            if missing:
                failures.append(f"tools absents : {sorted(missing)}")

            banner("case_init")
            print(text_of(await session.call_tool("case_init", {"case_name": "essai-mcp"})))

            # Les sources arrivent apres l'init, comme dans la vraie vie.
            for name in (
                "datasheet_2col.pdf",
                "table_borderless.pdf",
                "measures.xlsx",
                "legacy.xls",
                "report.docx",
                "scan_nocopy.pdf",
                "rapport_multipage.pdf",
            ):
                shutil.copy(FIXTURES / name, case / "sources" / name)

            banner("doc_inventory")
            out = text_of(await session.call_tool("doc_inventory", {}))
            print(out)
            if "NEEDS_OCR" not in out:
                failures.append("doc_inventory ne signale pas le fichier scanne")

            banner("doc_extract")
            out = text_of(await session.call_tool("doc_extract", {}))
            print(out)
            # On inspecte les lignes de fichiers, pas le texte de rappel, qui
            # mentionne lui-meme 'method=vlm'.
            routes = {
                line.split(" -> ")[0].removeprefix("- "): line
                for line in out.splitlines()
                if line.startswith("- ") and " -> " in line
            }
            if "layout=1" not in routes.get("table_borderless.pdf", ""):
                failures.append("le tableau sans filets n'a pas ete route en layout")
            if "native=1" not in routes.get("datasheet_2col.pdf", ""):
                failures.append("la page deux colonnes n'a pas ete routee en native")
            if "NEEDS_OCR" not in routes.get("scan_nocopy.pdf", ""):
                failures.append("le scan n'est pas signale NEEDS_OCR")
            if any("vlm=" in line for line in routes.values()):
                failures.append("un appel VLM a eu lieu alors que vlm='off'")

            banner("doc_render_pages")
            md_before = (case / "extracts" / "rapport_multipage.pdf.md").read_bytes()
            out = text_of(
                await session.call_tool(
                    "doc_render_pages",
                    {"file": "rapport_multipage.pdf", "pages": "2"},
                )
            )
            print(out)
            png = case / "extracts" / "rapport_multipage.pdf.p2.png"
            if not png.is_file():
                failures.append("doc_render_pages n'a pas ecrit le PNG")
            if (case / "extracts" / "rapport_multipage.pdf.p1.png").exists():
                failures.append("doc_render_pages a rasterise une page non demandee")
            if (case / "extracts" / "rapport_multipage.pdf.md").read_bytes() != md_before:
                failures.append("doc_render_pages a mute l'extrait Markdown")
            refuse = text_of(
                await session.call_tool(
                    "doc_render_pages",
                    {"file": "rapport_multipage.pdf", "pages": "all"},
                )
            )
            print(refuse)
            if "ECHEC" not in refuse:
                failures.append("doc_render_pages accepte pages=all")

            banner("doc_extract (second appel : idempotence)")
            out = text_of(await session.call_tool("doc_extract", {}))
            print(out)
            if "inchang" not in out:
                failures.append("doc_extract n'est pas idempotent via MCP")

            banner("doc_write_docx")
            note = case / "output" / "synthese.md"
            note.write_text(
                "# Synthese\n\nResponsivite max **0,612 A/W** a 905 nm.\n\n"
                "| Lambda | R |\n|---|---|\n| 905 | 0,612 |\n",
                encoding="utf-8",
            )
            print(
                text_of(
                    await session.call_tool(
                        "doc_write_docx",
                        {
                            "markdown_path": "output/synthese.md",
                            "out_path": "output/synthese.docx",
                        },
                    )
                )
            )
            if not (case / "output" / "synthese.docx").is_file():
                failures.append("doc_write_docx n'a pas produit de fichier")

            banner("doc_write_xlsx (erreur volontaire : entree absente)")
            out = text_of(
                await session.call_tool(
                    "doc_write_xlsx",
                    {"data_path": "extracts/inexistant.json", "out_path": "output/x.xlsx"},
                )
            )
            print(out)
            if "ECHEC" not in out or "N'ecris PAS" not in out:
                failures.append("le contrat d'echec n'est pas remonte au modele")

            banner("case_lint")
            out = text_of(await session.call_tool("case_lint", {}))
            print(out)
            if "PROPRE" not in out:
                failures.append("case_lint devrait juger cette affaire propre")

            banner("case_lint apres pollution volontaire")
            (case / "parse_pdf.py").write_text(
                "import pymupdf\nprint('parser interdit')\n", encoding="utf-8"
            )
            out = text_of(await session.call_tool("case_lint", {}))
            print(out)
            if "POLLUEE" not in out:
                failures.append("case_lint n'a pas detecte le parser injecte")
            (case / "parse_pdf.py").unlink()

    banner("RESULTAT")
    if failures:
        for item in failures:
            print("ECHEC :", item)
        return 1
    print("Tous les controles MCP sont passes.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keep", action="store_true", help="conserver l'affaire de test")
    args = ap.parse_args(argv)

    if not FIXTURES.is_dir():
        print(
            "Fixtures absentes. Lancer d'abord :\n"
            "  python tests/fixtures/make_fixtures.py",
            file=sys.stderr,
        )
        return 3

    case = HOME / "tests" / "fixtures" / "generated" / "cases" / "affaire_mcp"
    if case.exists():
        shutil.rmtree(case)
    case.mkdir(parents=True)
    try:
        return asyncio.run(run(case))
    finally:
        if not args.keep:
            shutil.rmtree(case, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
