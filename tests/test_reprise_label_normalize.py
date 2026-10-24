"""normalize_label_line : ** et __ uniquement sur l'étiquette, pas la valeur."""
from __future__ import annotations

from test_reprise import load_reprise_module, make_case, run_reprise, write_livrable


def write_reprise_body(case, nom: str, body: str) -> None:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"{nom}.md").write_text(body, encoding="utf-8")


def test_livrable_preserves_double_underscore_in_path(tmp_path):
    mod = load_reprise_module()
    case = make_case(tmp_path)
    write_livrable(case, "output/my__file.md", ["A", "B", "C", "D"])
    write_reprise_body(case, "m", "Livrable : output/my__file.md\nStatut : en cours\n")
    r = mod.collect(case)[0]
    assert r.livrable == "output/my__file.md"


def test_prochaine_etape_preserves_dunder_init(tmp_path):
    mod = load_reprise_module()
    case = make_case(tmp_path)
    write_livrable(case, "output/p.md", ["A", "B", "C", "D"])
    prochaine = "voir __init__.py"
    write_reprise_body(
        case,
        "p",
        "\n".join(
            [
                "Livrable : output/p.md",
                "Statut : en cours",
                f"Prochaine étape : {prochaine}",
            ]
        )
        + "\n",
    )
    r = mod.collect(case)[0]
    assert r.prochaine == prochaine
    out = run_reprise(case, "--list")
    assert prochaine in out.stdout


def test_bold_livrable_label_backtick_path(tmp_path):
    mod = load_reprise_module()
    case = make_case(tmp_path)
    write_livrable(case, "output/a_b.md", ["A", "B", "C", "D"])
    write_reprise_body(
        case,
        "ab",
        "- **Livrable :** `output/a_b.md`\nStatut : en cours\n",
    )
    r = mod.collect(case)[0]
    assert r.livrable == "output/a_b.md"
