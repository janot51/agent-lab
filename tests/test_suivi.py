"""Suivi transverse de projet (scripts/suivi.py, tools/suivi_chat.py)."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
sys.path.insert(0, str(HOME / "tools"))
import suivi  # noqa: E402
import suivi_chat  # noqa: E402


def lancer(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = suivi.main(list(args))
    return code, out.getvalue(), err.getvalue()


class TestSuivi(unittest.TestCase):
    def setUp(self):
        os.environ["SUIVI_DATE"] = "2026-12-15"
        os.environ.pop("SUIVI_DOSSIER", None)
        self.tmp = Path(tempfile.mkdtemp())
        self.racine = self.tmp / "Projet Test"
        (self.racine / "2.Sujets" / "010. I2C" / "output").mkdir(parents=True)
        (self.racine / "projet.json").write_text('{"roles": {"sujets": ["2.Sujets"]}}', encoding="utf-8")
        code, out, err = lancer("init", str(self.racine))
        self.assertEqual(code, 0, err)
        self.dossier = self.racine / "0.Suivi"
        self.affaire = self.racine / "2.Sujets" / "010. I2C" / "output"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        os.environ.pop("SUIVI_DATE", None)

    def d(self, *args):
        """Commande lancée depuis un dossier d'affaire : le suivi doit être retrouvé."""
        return lancer(*args, "--depuis", str(self.affaire))

    def test_init_cree_la_structure(self):
        for nom in ("2_actions.md", "3_sujets.md", "4_matin.md", "5_par-sujet.md", "AGENTS.md",
                    "suivi.cmd", "suivi.json", "1_notes/2026-12-15.md"):
            self.assertTrue((self.dossier / nom).exists(), nom)
        reglages = json.loads((self.dossier / "suivi.json").read_text(encoding="utf-8"))
        self.assertEqual(reglages["projet"], "Projet Test")
        code, _, err = lancer("init", str(self.racine))
        self.assertEqual(code, 2)

    def test_actions_decisions_fait(self):
        self.assertEqual(self.d("sujet", "i2c", "Interface I2C", "--affaire", "2.Sujets/010. I2C")[0], 0)
        self.d("action", "envoyer l'ICD v3", "--qui", "Paul", "--sujet", "i2c", "--pour", "20/12")
        self.d("action", "relancer | SRON", "--sujet", "I2C", "--pour", "2026-12-10")
        self.d("decision", "On garde 100 kHz", "--sujet", "i2c", "--ref", "CR-45")
        texte = (self.dossier / "2_actions.md").read_text(encoding="utf-8")
        self.assertIn("- [ ] A-001 #i2c Paul : envoyer l'ICD v3 | pour 2026-12-20 | noté le 2026-12-15", texte)
        self.assertIn("A-002 #i2c relancer / SRON | pour 2026-12-10", texte)
        self.assertIn("- D-001 #i2c On garde 100 kHz | décidé le 2026-12-15 | réf CR-45", texte)
        self.assertLess(texte.index("A-002"), texte.index("## Décisions"))
        matin = (self.dossier / "4_matin.md").read_text(encoding="utf-8")
        self.assertIn("## En retard (1)", matin)
        self.assertIn("5 j de retard", matin)
        self.assertEqual(self.d("fait", "a-2")[0], 0)
        self.assertIn("| fait le 2026-12-15", (self.dossier / "2_actions.md").read_text(encoding="utf-8"))
        self.assertEqual(self.d("fait", "A-002")[0], 2)
        par = (self.dossier / "5_par-sujet.md").read_text(encoding="utf-8")
        self.assertIn("## i2c — Interface I2C", par)
        self.assertIn("(<../2.Sujets/010. I2C>)", par)

    def test_ligne_ecrite_a_la_main(self):
        p = self.dossier / "2_actions.md"
        p.write_text(p.read_text(encoding="utf-8").replace(
            "## Actions\n", "## Actions\n\n- [ ] A-007 #ep Marie : chiffrer | pour 2026-12-16 | ref RID-12\n"),
            encoding="utf-8")
        actions, _ = suivi.lire_actions(self.dossier)
        self.assertEqual(actions[0].ref, "RID-12")
        self.d("action", "autre chose")
        self.assertIn("A-008", p.read_text(encoding="utf-8"))

    def test_notes_tri(self):
        self.d("note", "Paul doit envoyer l'ICD", "--sujet", "i2c")
        self.d("note", "et vérifier le timing", "--sujet", "i2c")
        self.d("note", "appel SRON sur le planning", "--sujet", "ep")
        page = (self.dossier / "1_notes" / "2026-12-15.md").read_text(encoding="utf-8")
        self.assertEqual(sum(1 for l in page.splitlines() if l == "## i2c"), 1)
        code, out, _ = self.d("a-trier")
        self.assertIn("2 bloc(s)", out)
        emp = [l[1:11] for l in out.splitlines() if l.startswith("[")]
        self.d("trie", emp[0])
        self.assertIn("1 bloc(s)", self.d("a-trier")[1])
        self.assertEqual(self.d("trie", "zzzz")[0], 2)
        self.d("trie", "--tout")
        self.assertIn("Aucune note", self.d("a-trier")[1])
        self.assertIn("rien en attente", self.d("rappel")[1])

    def test_point_et_annuler(self):
        self.d("sujet", "ep", "Électronique de proximité")
        self.d("point", "ep", "revue passée")
        self.assertIn("  - 2026-12-15 : revue passée", (self.dossier / "3_sujets.md").read_text(encoding="utf-8"))
        self.d("action", "A annuler")
        self.assertEqual(self.d("annuler")[0], 0)
        self.assertNotIn("A annuler", (self.dossier / "2_actions.md").read_text(encoding="utf-8"))
        self.assertEqual(self.d("annuler")[0], 0)   # annule ensuite le point
        self.assertNotIn("revue passée", (self.dossier / "3_sujets.md").read_text(encoding="utf-8"))

    def test_projet_et_dates(self):
        code, out, _ = self.d("projet")
        self.assertEqual(Path(out.strip()), self.racine.resolve())
        self.assertEqual(str(suivi.lire_date("demain")), "2026-12-16")
        self.assertEqual(str(suivi.lire_date("+3")), "2026-12-18")
        self.assertEqual(str(suivi.lire_date("lundi")), "2026-12-21")
        self.assertEqual(str(suivi.lire_date("05/01")), "2027-01-05")

    def test_code_sujet_invalide(self):
        self.assertEqual(self.d("sujet", "Trade off", "x")[0], 2)

    def test_lanceur_cmd_et_competence_hermes(self):
        brut = (self.dossier / "suivi.cmd").read_bytes()
        self.assertIn(b"\r\n", brut)
        self.assertNotIn(b"\n\n", brut.replace(b"\r\n", b""))
        brut.decode("ascii")
        self.assertTrue((self.dossier / ".hermes" / "skills" / "trier-notes" / "SKILL.md").is_file())
        self.assertTrue((self.dossier / ".git").exists() or shutil.which("git") is None)

    def test_lanceur_bash(self):
        brut = (self.dossier / "suivi.sh").read_bytes()
        brut.decode("ascii")
        self.assertNotIn(b"\r", brut)
        self.assertTrue(brut.startswith(b"#!/bin/sh\n"))
        self.assertIn(b'"$@"', brut)
        # `lanceurs` les reecrit (mise a jour d'un suivi existant).
        (self.dossier / "suivi.sh").unlink()
        self.assertEqual(self.d("lanceurs")[0], 0)
        self.assertEqual((self.dossier / "suivi.sh").read_bytes(), brut)

    def test_lanceur_bash_sans_conversion_de_chemins(self):
        """Le bash d'Hermes ne convertit pas /c/... : python.exe lisait D:\\c\\...
        Rejoue avec Git Bash et MSYS_NO_PATHCONV=1."""
        import subprocess
        bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        if os.name != "nt" or not bash.is_file():
            self.skipTest("Git Bash absent")
        for home in (str(HOME), "/" + str(HOME)[0].lower() + str(HOME)[2:].replace("\\", "/")):
            env = dict(os.environ, AGENT_LAB_HOME=home, MSYS_NO_PATHCONV="1", MSYS2_ARG_CONV_EXCL="*")
            r = subprocess.run([str(bash), "./suivi.sh", "sujets"], cwd=self.dossier, env=env,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, f"{home}: {r.stderr}")
            self.assertIn("sujet", r.stdout.lower())

    def test_git_de_windowsapps_evite(self):
        from unittest import mock
        hermes = r"C:\Users\x\AppData\Local\Microsoft\WindowsApps\git.exe"
        standard = suivi.GITS_STANDARD[0]
        with mock.patch.object(suivi.shutil, "which", return_value=hermes), \
                mock.patch.object(suivi.Path, "is_file", lambda p: str(p) == standard):
            self.assertEqual(suivi.git_exe(), standard)
        with mock.patch.object(suivi.shutil, "which", return_value=hermes), \
                mock.patch.object(suivi.Path, "is_file", lambda p: False):
            self.assertEqual(suivi.git_exe(), hermes)     # rien de mieux : on garde celui-la
        with mock.patch.object(suivi.shutil, "which", return_value=r"C:\Git\cmd\git.exe"):
            self.assertEqual(suivi.git_exe(), r"C:\Git\cmd\git.exe")

    def test_le_modele_n_est_jamais_un_suivi(self):
        with self.assertRaises(suivi.Erreur):
            suivi.trouver_suivi(str(suivi.MODELE))

    def test_lanceur_hermes(self):
        self.assertEqual(suivi_chat.trouver_ou_creer(self.affaire, demander=lambda _: "n"), self.dossier)
        cmd = suivi_chat.commande_hermes("hermes", self.dossier)
        self.assertEqual(cmd[:4], ["hermes", "chat", "--in", str(self.dossier)])
        self.assertIn("suivi Projet Test", cmd)

    def test_lanceur_hermes_propose_de_creer(self):
        autre = self.tmp / "Autre"
        (autre / "sujets").mkdir(parents=True)
        (autre / "projet.json").write_text('{"roles": {"sujets": ["sujets"]}}', encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertIsNone(suivi_chat.trouver_ou_creer(autre / "sujets", demander=lambda _: "n"))
            self.assertFalse((autre / "0.Suivi").exists())
            cree = suivi_chat.trouver_ou_creer(autre / "sujets", demander=lambda _: "o")
        self.assertEqual(cree, autre / "0.Suivi")
        self.assertTrue((cree / "suivi.json").is_file())


def faire_affaire(p: Path) -> Path:
    for n in ("sources", "extracts", "output", "analysis"):
        (p / n).mkdir(parents=True, exist_ok=True)
    return p


class TestSujetsAutomatiques(unittest.TestCase):
    """Chaque affaire (layout Eliza) est un sujet, sans déclaration."""

    def setUp(self):
        os.environ["SUIVI_DATE"] = "2026-12-15"
        self.tmp = Path(tempfile.mkdtemp())
        self.racine = self.tmp / "XIFU"
        self.srr = faire_affaire(self.racine / "3.Activités" / "2026" / "130. SRR DRE")
        faire_affaire(self.racine / "3.Activités" / "2025" / "020. FPGA")
        faire_affaire(self.racine / "2.Sujets" / "020. FPGA")
        faire_affaire(self.racine / "1.Référence" / "Pas une affaire")   # role reference : ignore
        (self.racine / "projet.json").write_text(json.dumps({"roles": {
            "reference": ["1.Référence"], "sujets": ["2.Sujets"], "activites": ["3.Activités"]}}),
            encoding="utf-8")
        code, out, err = lancer("init", str(self.racine))
        self.assertEqual(code, 0, err)
        self.assertIn("3 affaire(s) détectée(s)", out)
        self.dossier = self.racine / "0.Suivi"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        os.environ.pop("SUIVI_DATE", None)

    def d(self, *args):
        return lancer(*args, "--depuis", str(self.srr))

    def test_codes_et_collisions(self):
        sujets = {s.code: s for s in suivi.lire_sujets(self.dossier)}
        self.assertEqual(len(sujets), 3)
        self.assertEqual(sujets["srr-dre"].titre, "SRR DRE")
        self.assertEqual(sujets["srr-dre"].numero, "130")
        self.assertEqual(sujets["srr-dre"].affaire, "3.Activités/2026/130. SRR DRE")
        self.assertIn("fpga", sujets)
        self.assertEqual(len([c for c in sujets if c.startswith("fpga-")]), 1)
        _, out, _ = self.d("sujets")
        self.assertIn("srr-dre", out)

    def test_meme_definition_que_le_tableau(self):
        import tableau
        projet = self.tmp / "sans_reference"
        faire_affaire(projet / "a" / "010. Un")
        faire_affaire(projet / "b" / "c" / "Deux")
        self.assertEqual(sorted(suivi.lister_affaires(projet)), sorted(tableau.list_cases(projet)))

    def test_designation_libre(self):
        for nom in ("SRR DRE", "130", "srr-dre", "#srr-dre", "srr dre"):
            self.assertEqual(suivi.resoudre_sujet(self.dossier, nom), "srr-dre", nom)
        self.d("action", "répondre aux RID", "--sujet", "SRR DRE")
        self.d("decision", "lot 2 reporté", "--sujet", "130")
        texte = (self.dossier / "2_actions.md").read_text(encoding="utf-8")
        self.assertIn("A-001 #srr-dre répondre", texte)
        self.assertIn("D-001 #srr-dre lot 2", texte)
        code, _, err = self.d("action", "truc", "--sujet", "zzz")
        self.assertEqual(code, 0)
        self.assertIn("aucun sujet ni affaire", err)

    def test_point_cree_la_section(self):
        self.d("point", "SRR DRE", "revue repoussée")
        self.d("point", "srr-dre", "date fixée")
        texte = (self.dossier / "3_sujets.md").read_text(encoding="utf-8")
        self.assertEqual(sum(1 for l in texte.splitlines() if l == "## srr-dre — SRR DRE"), 1)
        self.assertIn("- affaire : 3.Activités/2026/130. SRR DRE", texte)
        self.assertLess(texte.index("revue repoussée"), texte.index("date fixée"))
        s = next(x for x in suivi.lire_sujets(self.dossier) if x.code == "srr-dre")
        self.assertEqual(len(s.historique), 2)
        self.assertEqual(len(suivi.lire_sujets(self.dossier)), 3)   # pas de doublon

    def test_vues_et_tri(self):
        par = (self.dossier / "5_par-sujet.md").read_text(encoding="utf-8")
        self.assertIn("## Rien en cours (3)", par)
        self.d("action", "répondre", "--sujet", "srr-dre")
        par = (self.dossier / "5_par-sujet.md").read_text(encoding="utf-8")
        self.assertIn("## srr-dre — SRR DRE", par)
        self.assertIn("## Rien en cours (2)", par)
        p = self.dossier / "1_notes" / "2026-12-15.md"
        p.write_text(p.read_text(encoding="utf-8") + "## SRR DRE\nPaul envoie vendredi\n", encoding="utf-8")
        self.assertIn("→ sujet srr-dre", self.d("a-trier")[1])

    def test_liste_dans_3_sujets(self):
        p = self.dossier / "3_sujets.md"
        texte = p.read_text(encoding="utf-8")
        self.assertIn("**3 sujet(s)**", texte)
        self.assertIn("| `srr-dre` | SRR DRE | [3.Activités/2026/130. SRR DRE](<../3.Activités/2026/130. SRR DRE>) |", texte)
        self.assertEqual(len(suivi.lire_sujets(self.dossier)), 3)   # le tableau n'est pas lu comme sujet
        # Une nouvelle affaire apparait au prochain rafraichissement, l'historique est garde.
        self.d("point", "srr-dre", "revue repoussée")
        faire_affaire(self.racine / "3.Activités" / "2026" / "170. Nouvelle")
        self.d("vues")
        texte = p.read_text(encoding="utf-8")
        self.assertIn("`nouvelle`", texte)
        self.assertIn("revue repoussée", texte)
        self.assertEqual(texte.count(suivi.DEBUT_LISTE), 1)
        # Les actions ne touchent pas la liste : annuler reste possible.
        self.d("action", "a annuler", "--sujet", "srr-dre")
        self.assertEqual(self.d("annuler")[0], 0)

    def test_ancien_fichier_sans_reperes(self):
        p = self.dossier / "3_sujets.md"
        p.write_text("# État des sujets\n\nancien texte\n", encoding="utf-8")
        self.d("vues")
        texte = p.read_text(encoding="utf-8")
        self.assertLess(texte.index(suivi.DEBUT_LISTE), texte.index("ancien texte"))
        self.d("vues")
        self.assertEqual(p.read_text(encoding="utf-8"), texte)

    def test_sujet_manuel(self):
        self.assertEqual(self.d("sujet", "srr-dre", "doublon")[0], 2)
        self.assertEqual(self.d("sujet", "budget", "Budget labo")[0], 0)
        codes = [s.code for s in suivi.lire_sujets(self.dossier)]
        self.assertEqual(codes[-1], "budget")


if __name__ == "__main__":
    unittest.main()
