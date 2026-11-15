"""scripts/reprise.py --noter."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from test_reprise import load_reprise_module, make_case, run_reprise, write_livrable
from test_tableau import make_case as make_tableau_case
from test_tableau import make_project, tableau

HOME = Path(__file__).resolve().parent.parent


def noter(case: Path, nom: str, texte: str) -> subprocess.CompletedProcess[str]:
    return run_reprise(case, f"--noter={nom}", f"--texte={texte}")


def write_reprise_raw(case: Path, nom: str, body: str) -> Path:
    rep = case / "output" / "reprise"
    rep.mkdir(parents=True, exist_ok=True)
    p = rep / f"{nom}.md"
    p.write_text(body, encoding="utf-8")
    return p


def model_doc_write_reprise(nom: str) -> str:
    return (
        f"Reprise — {nom}\n"
        f"Livrable : output/{nom}.md\n"
        "Statut : en cours\n"
        "Créée : 2026-10-01\n\n"
        "Sections :\n"
        "- [x] A (2026-10-01)\n"
        "- [x] B (2026-10-01)\n\n"
        "Renvois NOTES.md :\n\n"
        "Décisions de rédaction :\n\n"
        "Sources à relire :\n\n"
        "En attente :\n\n"
        "Prochaine étape : suite\n"
    )


def test_noter_sous_etiquette_vide_du_modele(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A", "B"])
    write_reprise_raw(case, "toto", model_doc_write_reprise("toto"))
    out = noter(case, "toto", "revoir les marges")
    assert out.returncode == 0
    assert out.stdout == "Noté dans output/reprise/toto.md (A1).\n"
    lines = (case / "output/reprise/toto.md").read_text(encoding="utf-8").splitlines()
    i = lines.index("En attente :")
    assert re.search(r"^- \[ \] revoir les marges \(\d{4}-\d{2}-\d{2}\)$", lines[i + 1])
    assert "Prochaine étape : suite" in lines


def test_noter_apres_les_points_existants(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    body = (
        "Livrable : output/toto.md\nStatut : en cours\n\nEn attente :\n"
        "- [ ] a (2026-10-01)\n- [x] b (2026-10-01)\n\nProchaine étape : x\n"
    )
    write_reprise_raw(case, "toto", body)
    out = noter(case, "toto", "nouveau point")
    assert out.returncode == 0
    assert "(A2)" in out.stdout
    text = (case / "output/reprise/toto.md").read_text(encoding="utf-8")
    assert text.index("- [ ] a") < text.index("- [x] b") < text.index("nouveau point")


def test_noter_cree_etiquette_avant_prochaine_etape(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(
        case,
        "toto",
        "Livrable : output/toto.md\nStatut : en cours\n\nSections :\n- [x] A\n\n"
        "Prochaine étape : fin\n",
    )
    noter(case, "toto", "point test")
    lines = (case / "output/reprise/toto.md").read_text(encoding="utf-8").splitlines()
    p = lines.index("Prochaine étape : fin")
    assert lines[p - 1] == ""
    assert lines[p - 2].startswith("- [ ] point test")
    assert lines[p - 3] == "En attente :"
    listed = run_reprise(case, "--list").stdout
    assert "1 en attente" in listed
    assert "En attente A1 : point test" in listed


def test_noter_sans_prochaine_etape_ajoute_en_fin(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", "Livrable : output/toto.md\nStatut : en cours\n")
    noter(case, "toto", "fin de fichier")
    lines = (case / "output/reprise/toto.md").read_text(encoding="utf-8").splitlines()
    assert lines[-2] == "En attente :"
    assert lines[-1].startswith("- [ ] fin de fichier")


def test_noter_note_terminee_repasse_en_cours(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A", "B"])
    orig = (
        "Livrable : output/toto.md\nStatut : terminé\n\nSections :\n"
        "- [x] A\n- [x] B\n\nProchaine étape : rien\n"
    )
    write_reprise_raw(case, "toto", orig)
    pt = "corriger typo"
    noter(case, "toto", pt)
    text = (case / "output/reprise/toto.md").read_text(encoding="utf-8")
    assert "Statut : en cours" in text
    assert "Reprises en cours : 1" in run_reprise(case, "--list").stdout
    chk = run_reprise(case, "--check", "toto").stdout
    assert f"ÉCART : point en attente non traité ({pt})" in chk


def test_noter_cree_reprise_absente(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    out = noter(case, "toto", "premier point")
    assert out.returncode == 0
    p = case / "output/reprise/toto.md"
    assert p.is_file()
    text = p.read_text(encoding="utf-8")
    assert "Reprise — toto" in text
    assert "Sections :" in text
    assert "premier point" in text
    listed = run_reprise(case, "--list").stdout
    assert "0/0 sections, 1 en attente" in listed


def test_noter_ne_touche_ni_livrable_ni_notes(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", model_doc_write_reprise("toto"))

    def snap():
        out = {}
        for p in case.rglob("*"):
            if p.is_file() and p != case / "output/reprise/toto.md":
                out[p] = (p.stat().st_mtime_ns, p.read_bytes())
        return out

    before = snap()
    noter(case, "toto", "x")
    assert snap() == before
    assert not list((case / "output/reprise").glob(".noter-*.tmp"))


def test_noter_nom_inconnu_liste_les_notes(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/a.md", ["S"])
    write_livrable(case, "output/toto.md", ["S"])
    write_reprise_raw(case, "a", "Livrable : output/a.md\nStatut : en cours\n")
    out = noter(case, "zz", "p")
    assert out.returncode == 3
    assert "Note inconnue : zz. Notes : a, toto. Laquelle ?" in out.stdout
    assert not (case / "output/reprise/zz.md").exists()


def test_noter_nom_manquant(tmp_path: Path):
    case = make_case(tmp_path)
    out = noter(case, "", "p")
    assert out.returncode == 3
    assert out.stdout.startswith("Nom de note manquant.")


def test_noter_point_vide_refuse(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", "Livrable : output/toto.md\nStatut : en cours\n")
    out = noter(case, "toto", "   ")
    assert out.returncode == 3
    assert "Point vide" in out.stdout


def test_noter_ancre_refusee(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", "Livrable : output/toto.md\nStatut : en cours\n")
    for pt in ("revoir [../extracts/x.pdf.md#page:3]", "voir #page:2"):
        out = noter(case, "toto", pt)
        assert out.returncode == 3
        assert "Point refusé" in out.stdout


def test_noter_point_trop_long_refuse(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", "Livrable : output/toto.md\nStatut : en cours\n")
    out = noter(case, "toto", "x" * 301)
    assert out.returncode == 3


def test_noter_point_multiligne_aplati(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", model_doc_write_reprise("toto"))
    noter(case, "toto", "revoir\nla  conclusion")
    line = [
        ln
        for ln in (case / "output/reprise/toto.md").read_text(encoding="utf-8").splitlines()
        if ln.startswith("- [ ]")
    ][0]
    assert "revoir la conclusion" in line


def test_noter_point_commencant_par_tiret(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", model_doc_write_reprise("toto"))
    noter(case, "toto", "-x revoir")
    line = [
        ln
        for ln in (case / "output/reprise/toto.md").read_text(encoding="utf-8").splitlines()
        if "-x revoir" in ln
    ][0]
    assert line.startswith("- [ ] -x revoir")


def test_noter_nom_normalise(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    for nom in ("toto.md", "output/toto.md", "TOTO"):
        if (case / "output/reprise/toto.md").exists():
            (case / "output/reprise/toto.md").unlink()
        out = noter(case, nom, f"point {nom}")
        assert out.returncode == 0
        assert "output/reprise/toto.md" in out.stdout


def test_noter_idempotent(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", model_doc_write_reprise("toto"))
    noter(case, "toto", "meme")
    data1 = (case / "output/reprise/toto.md").read_bytes()
    out2 = noter(case, "toto", "meme")
    assert out2.returncode == 0
    assert "Déjà noté dans output/reprise/toto.md (A1)." in out2.stdout
    assert (case / "output/reprise/toto.md").read_bytes() == data1


def test_noter_preserve_crlf_et_bom(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    rep = case / "output/reprise/toto.md"
    rep.parent.mkdir(parents=True, exist_ok=True)
    body = "Livrable : output/toto.md\r\nStatut : en cours\r\n\r\nEn attente :\r\n\r\nProchaine étape : x\r\n"
    rep.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
    noter(case, "toto", "crlf")
    data = rep.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf")
    assert data.replace(b"\r\n", b"").count(b"\n") == 0


def test_noter_preserve_lf_sans_newline_final(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    rep = case / "output/reprise/toto.md"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text("Livrable : output/toto.md\nStatut : en cours\n\nEn attente :\n\nProchaine étape : x", encoding="utf-8")
    noter(case, "toto", "nolf")
    assert not rep.read_text(encoding="utf-8").endswith("\n")


def test_noter_ancien_format_refuse(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    (case / "output/REPRISE.md").write_text("Livrable : output/toto.md\n", encoding="utf-8")
    out = noter(case, "toto", "p")
    assert out.returncode == 3
    assert "Ancien format :" in out.stdout
    assert not (case / "output/reprise/toto.md").exists()


def test_noter_utf8_invalide_refuse(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    rep = case / "output/reprise/toto.md"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_bytes(b"\xff\xfe")
    before = rep.read_bytes()
    out = noter(case, "toto", "p")
    assert out.returncode == 3
    assert rep.read_bytes() == before


def test_noter_racine_invalide(tmp_path: Path):
    out = run_reprise(tmp_path / "nope", "--noter=x", "--texte=y")
    assert out.returncode == 2


def test_noter_statut_rich_markdown(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(
        case,
        "toto",
        "Livrable : output/toto.md\n**Statut :** terminé\n\nEn attente :\n\nProchaine étape : x\n",
    )
    noter(case, "toto", "p")
    text = (case / "output/reprise/toto.md").read_text(encoding="utf-8")
    assert "Statut : en cours" in text
    m = load_reprise_module()
    r = m.collect(case)[0]
    assert m.in_progress(r)


def test_noter_parite_js(tmp_path: Path):
    if not shutil.which("node"):
        import pytest

        pytest.skip("node absent")
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_livrable(case, "output/b.md", ["A"])
    write_livrable(case, "output/c.md", ["A"])
    noter(case, "toto", "p1")
    write_reprise_raw(case, "b", "Livrable : output/b.md\nStatut : en cours\n\nProchaine étape : x\n")
    noter(case, "b", "p2")
    body_c = "Livrable : output/c.md\r\nStatut : en cours\r\n\r\nProchaine étape : x\r\n"
    (case / "output/reprise/c.md").write_bytes(b"\xef\xbb\xbf" + body_c.encode("utf-8"))
    noter(case, "c", "p3")
    m = load_reprise_module()
    mjs = (HOME / "config/kilo-plugin/lab-draft-guard.mjs").as_uri()
    for nom in ("toto", "b", "c"):
        text = (case / "output/reprise" / f"{nom}.md").read_text(encoding="utf-8")
        f = m.parse_fields_from_text(text)
        py = {
            "k": sum(1 for c, _ in f.sections if c),
            "n": len(f.sections),
            "ouverts": sum(1 for c, _ in f.attente if not c),
            "enCours": m.fields_en_cours(f),
        }
        md = (case / "output" / "reprise" / f"{nom}.md").resolve().as_posix()
        proc = subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                f"import {{repriseCases,repriseStatutEnCours}} from '{mjs}';"
                f"const t=await import('node:fs').then(fs=>fs.readFileSync({md!r},'utf8'));"
                f"const c=repriseCases(t);"
                f"console.log(JSON.stringify({{k:c.sections.k,n:c.sections.n,ouverts:c.attenteOuverts.length,enCours:repriseStatutEnCours(t)}}));",
            ],
            capture_output=True,
            text=True,
            cwd=str(HOME),
        )
        assert proc.returncode == 0, proc.stderr
        js = json.loads(proc.stdout.strip())
        assert js == py


def test_noter_tableau(tmp_path: Path):
    project = make_project(tmp_path)
    case = make_tableau_case(project, "activites/a")
    write_livrable(case, "output/toto.md", ["S1", "S2"])
    write_reprise_raw(
        case,
        "toto",
        "Livrable : output/toto.md\nStatut : terminé\nSections :\n- [x] S1\n- [x] S2\n",
    )
    run_reprise(case, "--noter=toto", "--texte=alerte")
    out = tableau(project).stdout
    assert "rédaction en cours : toto 2/2 (1 en attente)" in out


def test_list_select_check_restent_en_lecture_seule(tmp_path: Path):
    case = make_case(tmp_path)
    write_livrable(case, "output/toto.md", ["A"])
    write_reprise_raw(case, "toto", model_doc_write_reprise("toto"))
    noter(case, "toto", "lecture seule")

    def snap():
        return {p: p.stat().st_mtime_ns for p in case.rglob("*") if p.is_file()}

    before = snap()
    run_reprise(case, "--list")
    run_reprise(case, "--check", "toto")
    assert snap() == before
    run_reprise(case, "--select", "")
    palier = case / "output" / "reprise" / "toto.palier"
    assert palier.is_file()
    assert palier.read_text(encoding="utf-8").strip() == "1"
    md_mtime = {
        p: p.stat().st_mtime_ns
        for p in case.rglob("*")
        if p.is_file() and p.suffix == ".md"
    }
    assert md_mtime == {p: n for p, n in before.items() if p.suffix == ".md"}
