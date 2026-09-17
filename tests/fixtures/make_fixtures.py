#!/usr/bin/env python3
"""
agent-lab :: make_fixtures.py

Fabrique les documents de test dans tests/fixtures/generated/.
Aucune fixture binaire n'est commitee : elles sont reproductibles par ce script.

Les fixtures reproduisent les cas qui cassent reellement une chaine d'extraction
dans un labo de caracterisation :

  datasheet_2col.pdf    deux colonnes -> piege d'ordre de lecture
  table_borderless.pdf  tableau sans filets, valeurs numeriques -> piege de colonnes
  table_ruled.pdf       tableau a filets complets -> cas facile, temoin
  scan_nocopy.pdf       page rasterisee sans couche texte -> declenche needs_ocr
  legacy.xls            classeur BIFF8 -> lecture sans LibreOffice
  measures.xlsx         classeur moderne multi-feuilles
  report.docx           document avec titres et un tableau
  deck.pptx             presentation avec notes
  data.csv              donnees tabulaires
  notes.md              markdown
  latin1.txt            texte non-UTF8 -> piege d'encodage

Usage : python tests/fixtures/make_fixtures.py [--out DIR] [--clean]
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import pymupdf

A4 = pymupdf.paper_rect("a4")
FONT = "helv"

# Tableau de responsivite : le cas metier ou une colonne decalee est une erreur
# invisible en aval. Longueur d'onde, responsivite, courant d'obscurite, NEP.
RESPONSIVITY = [
    ("Lambda (nm)", "R (A/W)", "Id (nA)", "NEP (pW/rtHz)"),
    ("405", "0.185", "0.12", "1.42"),
    ("532", "0.268", "0.15", "1.03"),
    ("633", "0.412", "0.18", "0.74"),
    ("850", "0.585", "0.31", "0.61"),
    ("905", "0.612", "0.44", "0.68"),
    ("1064", "0.487", "1.85", "1.97"),
]

LEFT_COLUMN = (
    "1. Description generale\n\n"
    "Le photodetecteur PD-2400 est une photodiode PIN en silicium a faible "
    "courant d'obscurite, concue pour la detection d'impulsions courtes dans "
    "la bande 400-1100 nm. La structure mesa passivee garantit une capacite "
    "de jonction stable sous polarisation inverse jusqu'a 20 V.\n\n"
    "2. Conditions de mesure\n\n"
    "Toutes les grandeurs sont donnees a une temperature de boitier de 25 degres "
    "Celsius, sous une polarisation inverse de 5 V, avec une charge de 50 ohms. "
    "La surface active est de 0.8 mm carre."
)

RIGHT_COLUMN = (
    "3. Remarques d'application\n\n"
    "Le temps de montee mesure a 10-90 pourcent est de 1.2 ns sous 5 V. "
    "Une polarisation superieure reduit la capacite mais augmente le courant "
    "d'obscurite d'environ un facteur deux tous les 7 V.\n\n"
    "4. Avertissement\n\n"
    "Le depassement de la puissance optique maximale de 10 mW provoque une "
    "degradation irreversible du rendement quantique. La zone de securite "
    "recommandee est de 3 mW en regime continu."
)


def _new_doc() -> pymupdf.Document:
    return pymupdf.open()


def make_two_column(path: Path) -> None:
    """Deux colonnes reelles. Un extracteur sans modele d'ordre de lecture
    entrelace les deux colonnes ligne par ligne : le texte reste lisible
    syntaxiquement mais devient faux semantiquement."""
    doc = _new_doc()
    page = doc.new_page(width=A4.width, height=A4.height)
    page.insert_textbox(
        pymupdf.Rect(50, 50, 545, 90),
        "PD-2400 - Photodiode PIN silicium\nFiche technique - revision C",
        fontsize=14,
        fontname="hebo",
    )
    page.insert_textbox(
        pymupdf.Rect(50, 110, 290, 700), LEFT_COLUMN, fontsize=9, fontname=FONT
    )
    page.insert_textbox(
        pymupdf.Rect(305, 110, 545, 700), RIGHT_COLUMN, fontsize=9, fontname=FONT
    )
    doc.save(path)
    doc.close()


def _draw_table(page, rows, x0, y0, col_w, row_h, ruled: bool) -> None:
    for r, row in enumerate(rows):
        y = y0 + r * row_h
        for c, cell in enumerate(row):
            page.insert_text(
                pymupdf.Point(x0 + c * col_w + 4, y + row_h - 5),
                cell,
                fontsize=9,
                fontname="hebo" if r == 0 else FONT,
            )
    if not ruled:
        return
    n_rows, n_cols = len(rows), len(rows[0])
    for r in range(n_rows + 1):
        y = y0 + r * row_h
        page.draw_line(
            pymupdf.Point(x0, y), pymupdf.Point(x0 + n_cols * col_w, y), width=0.6
        )
    for c in range(n_cols + 1):
        x = x0 + c * col_w
        page.draw_line(
            pymupdf.Point(x, y0), pymupdf.Point(x, y0 + n_rows * row_h), width=0.6
        )


def make_table_pdf(path: Path, ruled: bool) -> None:
    doc = _new_doc()
    page = doc.new_page(width=A4.width, height=A4.height)
    titre = "Tableau 2 - Responsivite spectrale" + (
        " (avec filets)" if ruled else " (sans filets)"
    )
    page.insert_text(
        pymupdf.Point(50, 60), titre, fontsize=12, fontname="hebo"
    )
    page.insert_text(
        pymupdf.Point(50, 80),
        "Vr = 5 V, T = 25 C, charge 50 ohms",
        fontsize=8,
        fontname=FONT,
    )
    _draw_table(page, RESPONSIVITY, x0=50, y0=100, col_w=115, row_h=22, ruled=ruled)
    page.insert_textbox(
        pymupdf.Rect(50, 290, 545, 360),
        "La responsivite maximale est obtenue a 905 nm. La chute au-dela de "
        "1000 nm traduit la limite d'absorption du silicium.",
        fontsize=9,
        fontname=FONT,
    )
    doc.save(path)
    doc.close()


def make_scan(path: Path, source: Path) -> None:
    """Rasterise un PDF existant : la couche texte disparait, donc needs_ocr."""
    src = pymupdf.open(source)
    out = _new_doc()
    for page in src:
        pix = page.get_pixmap(dpi=150)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, pixmap=pix)
    out.save(path)
    out.close()
    src.close()


def make_multipage(path: Path) -> None:
    """PDF multi-pages melangeant une page texte, une page tableau et une page
    rasterisee : sert a prouver que la methode est tracee PAR PAGE."""
    doc = _new_doc()
    p1 = doc.new_page(width=A4.width, height=A4.height)
    p1.insert_textbox(
        pymupdf.Rect(50, 60, 545, 400),
        "Rapport de caracterisation - lot 2\n\n" + LEFT_COLUMN,
        fontsize=10,
        fontname=FONT,
    )
    p2 = doc.new_page(width=A4.width, height=A4.height)
    p2.insert_text(
        pymupdf.Point(50, 60), "Annexe A - mesures", fontsize=12, fontname="hebo"
    )
    _draw_table(p2, RESPONSIVITY, x0=50, y0=90, col_w=115, row_h=22, ruled=True)
    tmp = doc.new_page(width=A4.width, height=A4.height)
    tmp.insert_textbox(
        pymupdf.Rect(50, 60, 545, 300),
        "Annexe B - releve manuscrit numerise\n\nGain de transimpedance "
        "mesure : 4.7 kV/A a 1 MHz. Bande passante a -3 dB : 32 MHz.",
        fontsize=11,
        fontname=FONT,
    )
    pix = tmp.get_pixmap(dpi=150)
    doc.delete_page(2)
    p3 = doc.new_page(width=A4.width, height=A4.height)
    p3.insert_image(p3.rect, pixmap=pix)
    doc.save(path)
    doc.close()


def make_docx(path: Path) -> None:
    from docx import Document

    d = Document()
    d.add_heading("Compte rendu d'essai", level=1)
    d.add_paragraph(
        "Essai realise le 12 septembre 2026 sur le banc de caracterisation B2."
    )
    d.add_heading("Conditions", level=2)
    d.add_paragraph("Vr = 5 V, T = 25 C, source accordable 400-1100 nm.")
    d.add_heading("Resultats", level=2)
    t = d.add_table(rows=1, cols=4)
    for i, h in enumerate(RESPONSIVITY[0]):
        t.rows[0].cells[i].text = h
    for row in RESPONSIVITY[1:]:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = v
    d.add_paragraph("Conclusion : conforme a la specification SPEC-118 rev B.")
    d.save(path)


def make_xlsx(path: Path) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "responsivite"
    for row in RESPONSIVITY:
        ws.append(list(row))
    ws2 = wb.create_sheet("conditions")
    ws2.append(["grandeur", "valeur", "unite"])
    ws2.append(["polarisation", 5, "V"])
    ws2.append(["temperature", 25, "C"])
    ws2.append(["surface active", 0.8, "mm2"])
    wb.create_sheet("vide")
    wb.save(path)


def make_xls(path: Path) -> None:
    import xlwt

    wb = xlwt.Workbook()
    ws = wb.add_sheet("legacy")
    for r, row in enumerate(RESPONSIVITY):
        for c, v in enumerate(row):
            ws.write(r, c, v)
    wb.save(str(path))


def make_pptx(path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "PD-2400 : synthese de caracterisation"
    s1.placeholders[1].text = "Labo opto - septembre 2026"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Points cles"
    tf = s2.placeholders[1].text_frame
    tf.text = "Responsivite max 0.612 A/W a 905 nm"
    for line in (
        "Courant d'obscurite 0.18 nA a 633 nm",
        "Temps de montee 1.2 ns sous 5 V",
    ):
        p = tf.add_paragraph()
        p.text = line
        p.font.size = Pt(18)
    s2.notes_slide.notes_text_frame.text = (
        "Insister sur la marge a 1064 nm : le NEP double."
    )
    box = prs.slides.add_slide(prs.slide_layouts[6]).shapes.add_textbox(
        Inches(1), Inches(1), Inches(8), Inches(2)
    )
    box.text_frame.text = "Diapositive sans titre, texte libre uniquement."
    prs.save(path)


def make_text_files(out: Path) -> None:
    (out / "data.csv").write_text(
        "lambda_nm,responsivite_A_par_W,id_nA\n"
        "405,0.185,0.12\n532,0.268,0.15\n633,0.412,0.18\n"
        "850,0.585,0.31\n905,0.612,0.44\n1064,0.487,1.85\n",
        encoding="utf-8",
    )
    (out / "notes.md").write_text(
        "# Notes de manip\n\n- Banc B2, source accordable.\n"
        "- Doute sur la valeur a 1064 nm : a refaire.\n",
        encoding="utf-8",
    )
    # Accents reels encodes en latin-1 : sans detection d'encodage, la lecture
    # UTF-8 leve une exception ou produit des caracteres de remplacement.
    (out / "latin1.txt").write_bytes(
        "Mesure réalisée à 25 degrés Celsius. Écart-type : 0,004 A/W.\n"
        "Opérateur : Frédéric Lièvremont, éprouvette n°4.\n".encode("latin-1")
    )


def make_polluted_case(base: Path) -> None:
    """Affaire volontairement polluee : sert a verifier que case_lint distingue
    le calcul numerique legitime du parser deguise."""
    case = base / "affaire_polluee"
    (case / "analysis").mkdir(parents=True, exist_ok=True)
    (case / "sources").mkdir(exist_ok=True)
    (case / "extracts").mkdir(exist_ok=True)
    (case / "output").mkdir(exist_ok=True)

    (case / "parse_datasheet.py").write_text(
        "import pymupdf\n\n"
        "doc = pymupdf.open('sources/datasheet.pdf')\n"
        "print(doc[0].get_text())\n",
        encoding="utf-8",
    )
    (case / "analysis" / "lire_pdf.py").write_text(
        "import fitz  # parser deguise dans le couloir d'analyse\n"
        "print(fitz.open('x.pdf')[0].get_text())\n",
        encoding="utf-8",
    )
    (case / "analysis" / "fit_responsivite.py").write_text(
        "import numpy as np\n"
        "from scipy.optimize import curve_fit\n"
        "import matplotlib.pyplot as plt\n\n"
        "lam, resp = np.loadtxt('../extracts/data.csv', delimiter=',',\n"
        "                       skiprows=1, usecols=(0, 1), unpack=True)\n"
        "print('responsivite max', resp.max(), 'a', lam[resp.argmax()], 'nm')\n",
        encoding="utf-8",
    )
    (case / "requirements.txt").write_text("pymupdf\npdfplumber\n", encoding="utf-8")
    make_two_column(case / "datasheet_egaree.pdf")
    (case / "extracts" / "sans_provenance.md").write_text(
        "# Extrait bricole a la main\n\nAucun frontmatter, donc aucune preuve.\n",
        encoding="utf-8",
    )


def make_clean_case(base: Path, sources: Path) -> None:
    """Affaire propre : meme structure, contexte present, une analyse legitime."""
    case = base / "affaire_propre"
    for name in ("sources", "extracts", "output", "analysis"):
        (case / name).mkdir(parents=True, exist_ok=True)
    shutil.copy(sources / "data.csv", case / "sources" / "data.csv")
    (case / "AGENTS.md").write_text("# Affaire propre\n", encoding="utf-8")
    (case / "NOTES.md").write_text("# NOTES\n", encoding="utf-8")
    (case / "analysis" / "snr.py").write_text(
        "import numpy as np\n\nprint(np.array([1.0, 2.0]).mean())\n", encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fabrique les fixtures de test.")
    ap.add_argument(
        "--out",
        default=str(Path(__file__).parent / "generated"),
        help="repertoire de sortie",
    )
    ap.add_argument("--clean", action="store_true", help="vide le repertoire d'abord")
    args = ap.parse_args(argv)

    out = Path(args.out)
    if args.clean and out.exists():
        shutil.rmtree(out)
    src = out / "sources"
    src.mkdir(parents=True, exist_ok=True)
    sub = src / "fournisseur" / "lot2"
    sub.mkdir(parents=True, exist_ok=True)

    make_two_column(src / "datasheet_2col.pdf")
    make_table_pdf(src / "table_ruled.pdf", ruled=True)
    make_table_pdf(src / "table_borderless.pdf", ruled=False)
    make_multipage(src / "rapport_multipage.pdf")
    make_scan(src / "scan_nocopy.pdf", src / "table_ruled.pdf")
    # Meme nom de base dans un sous-repertoire : prouve que le miroir de chemin
    # evite la collision que produisait le slug plat de la v1.
    make_two_column(sub / "datasheet_2col.pdf")
    make_docx(src / "report.docx")
    make_xlsx(src / "measures.xlsx")
    make_xls(src / "legacy.xls")
    make_pptx(src / "deck.pptx")
    make_text_files(src)

    make_polluted_case(out / "cases")
    make_clean_case(out / "cases", src)

    files = sorted(p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file())
    print(f"{len(files)} fixtures dans {src}")
    for f in files:
        print("  ", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
