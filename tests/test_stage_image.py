"""doc_stage_image pose une image dans sources/images/, depuis un fichier ou kilo.db."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "scripts"))
sys.path.insert(0, str(HOME / "mcp"))

import agent_lab_doc as mcp  # noqa: E402
import stage_image as si  # noqa: E402

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def _write_png(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PNG)
    return path


def _kilo_db(tmp_path: Path, case_dir: Path, payload: bytes = PNG, mime: str = "image/png") -> Path:
    db = tmp_path / "kilo.db"
    b64 = __import__("base64").b64encode(payload).decode("ascii")
    part = {
        "type": "file",
        "mime": mime,
        "filename": "{ABCD}.png",
        "url": f"data:{mime};base64,{b64}",
    }
    con = sqlite3.connect(db)
    con.executescript(
        """
        CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT, path TEXT);
        CREATE TABLE part (
            id TEXT PRIMARY KEY,
            session_id TEXT,
            time_created INTEGER,
            data TEXT
        );
        """
    )
    directory = str(case_dir.resolve()).replace("\\", "/")
    con.execute(
        "INSERT INTO session VALUES (?, ?, ?)",
        ("ses_test", directory, None),
    )
    con.execute(
        "INSERT INTO part VALUES (?, ?, ?, ?)",
        ("prt_img", "ses_test", 2, json.dumps(part)),
    )
    con.execute(
        "INSERT INTO part VALUES (?, ?, ?, ?)",
        ("prt_text", "ses_test", 3, json.dumps({"type": "text", "text": "hello"})),
    )
    con.commit()
    con.close()
    return db


def test_copy_from_src_path(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "drop" / "scope.png")
    report, err, code = si.stage_image(
        tmp_path, "power_on.png", src_path=str(src)
    )
    assert code == 0 and err == ""
    dest = tmp_path / "sources" / "images" / "power_on.png"
    assert dest.read_bytes() == PNG
    assert report["dest"] == "sources/images/power_on.png"
    assert report["markdown"] == "![power on](sources/images/power_on.png)"
    assert report["markdown_from_output"] == "![power on](../sources/images/power_on.png)"
    assert report["source"] == "src_path"


def test_from_kilo_session_db(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    db = _kilo_db(tmp_path, tmp_path)
    report, err, code = si.stage_image(
        tmp_path, "sources/schema_alim.png", kilo_db=str(db)
    )
    assert code == 0 and err == ""
    assert (tmp_path / "sources" / "images" / "schema_alim.png").read_bytes() == PNG
    assert report["dest"] == "sources/images/schema_alim.png"
    assert report["source"] == "kilo-session"
    assert report["chat_filename"] == "{ABCD}.png"


def test_same_hash_is_idempotent(tmp_path: Path):
    dest = _write_png(tmp_path / "sources" / "images" / "a.png")
    report, err, code = si.stage_image(
        tmp_path, "a.png", src_path=str(dest)
    )
    assert code == 0 and report["status"] == "skipped"


def test_different_hash_refused_without_force(tmp_path: Path):
    (tmp_path / "sources" / "images").mkdir(parents=True)
    (tmp_path / "sources" / "images" / "a.png").write_bytes(PNG + b"x")
    src = _write_png(tmp_path / "b.png")
    report, err, code = si.stage_image(tmp_path, "a.png", src_path=str(src))
    assert report is None and code == 5
    assert "existe deja" in err


def test_dest_outside_sources_rejected(tmp_path: Path):
    _, err, code = si.stage_image(
        tmp_path, "output/x.png", src_path=str(_write_png(tmp_path / "a.png"))
    )
    assert code == 2 and "sources/" in err


def test_dest_directory_rejected(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    _, err, code = si.stage_image(tmp_path, "sources/", src_path=str(src))
    assert code == 2
    assert "fichier" in err


def test_path_traversal_rejected(tmp_path: Path):
    _, err, code = si.stage_image(
        tmp_path, "../secret.png", src_path=str(_write_png(tmp_path / "a.png"))
    )
    assert code == 2


def test_no_image_in_db(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    db = tmp_path / "empty.db"
    con = sqlite3.connect(db)
    con.executescript(
        "CREATE TABLE session (id TEXT, directory TEXT, path TEXT);"
        "CREATE TABLE part (id TEXT, session_id TEXT, time_created INTEGER, data TEXT);"
    )
    con.execute(
        "INSERT INTO session VALUES ('ses', ?, NULL)",
        (str(tmp_path.resolve()).replace("\\", "/"),),
    )
    con.commit()
    _, err, code = si.stage_image(tmp_path, "x.png", kilo_db=str(db))
    assert code == 3
    assert "aucune image" in err.lower()


def test_cli_json_report(tmp_path: Path, capsys):
    src = _write_png(tmp_path / "a.png")
    (tmp_path / "sources").mkdir()
    code = si.main(
        ["--dest", "x.png", "--root", str(tmp_path), "--src", str(src), "--json-report", "-"]
    )
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["dest"] == "sources/images/x.png"


def test_mcp_wrapper_formats_success(tmp_path: Path, monkeypatch):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    monkeypatch.chdir(tmp_path)
    text = mcp.doc_stage_image(dest="schema.png", src_path=str(src))
    assert "Image posee" in text
    assert "sources/images/schema.png" in text
    assert "![schema](sources/images/schema.png)" in text
    assert "![schema](../sources/images/schema.png)" in text
    assert (tmp_path / "sources" / "images" / "schema.png").is_file()
    assert (tmp_path / "sources" / "images" / "schema.png.meta.json").is_file()
    assert "provenance" in text.lower() or "Provenance" in text
    assert not (tmp_path / "sources" / "schema.png").exists()


def test_mcp_refuses_original_on_chat_paste(tmp_path: Path, monkeypatch):
    (tmp_path / "sources").mkdir()
    monkeypatch.chdir(tmp_path)
    text = mcp.doc_stage_image(dest="crop.png", kind="original")
    assert "ECHEC" in text
    assert "refuse" in text
    assert "SANS kind" in text
    assert not (tmp_path / "sources" / "images" / "crop.png").exists()


def test_mcp_wrapper_does_not_invent_a_copy(tmp_path: Path, monkeypatch):
    (tmp_path / "sources").mkdir()
    monkeypatch.chdir(tmp_path)
    db = tmp_path / "missing.db"
    monkeypatch.setenv("KILO_DB", str(db))
    text = mcp.doc_stage_image(dest="ghost.png")
    assert "ECHEC" in text
    assert not (tmp_path / "sources" / "ghost.png").exists()
    assert not (tmp_path / "sources" / "images" / "ghost.png").exists()


def test_explicit_images_path_is_kept(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    report, err, code = si.stage_image(
        tmp_path, "sources/images/kept.png", src_path=str(src)
    )
    assert code == 0 and err == ""
    assert report["dest"] == "sources/images/kept.png"


def test_images_prefix_without_sources(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    report, _, code = si.stage_image(tmp_path, "images/foo.png", src_path=str(src))
    assert code == 0
    assert report["dest"] == "sources/images/foo.png"


def test_explicit_nested_sources_subdir_is_kept(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    report, _, code = si.stage_image(
        tmp_path, "sources/lot2/shot.png", src_path=str(src)
    )
    assert code == 0
    assert report["dest"] == "sources/lot2/shot.png"
    assert (tmp_path / "sources" / "lot2" / "shot.png").is_file()


def test_images_directory_rejected(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    _, err, code = si.stage_image(tmp_path, "sources/images/", src_path=str(src))
    assert code == 2
    assert "fichier" in err or "dossier" in err


def test_sidecar_written_unspecified_by_default(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    report, err, code = si.stage_image(tmp_path, "power_on.png", src_path=str(src))
    assert code == 0 and err == ""
    assert report["kind"] == "unspecified"
    assert report["markdown"] == "![power on](sources/images/power_on.png)"
    assert report["markdown_from_output"] == "![power on](../sources/images/power_on.png)"
    assert "ATTENTION" in report["provenance_line"]
    sidecar = tmp_path / "sources" / "images" / "power_on.png.meta.json"
    meta = json.loads(sidecar.read_text(encoding="utf-8"))
    assert meta["kind"] == "unspecified"
    assert meta["dest"] == "sources/images/power_on.png"
    assert meta["produced_by"].startswith("agent-lab/stage_image.py@")


def test_excerpt_requires_from_file(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    report, err, code = si.stage_image(
        tmp_path, "crop.png", src_path=str(src), kind="excerpt"
    )
    assert report is None and code == 2
    assert "from_file" in err


def test_excerpt_sidecar_cites_parent(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    src = _write_png(tmp_path / "a.png")
    report, err, code = si.stage_image(
        tmp_path,
        "schema_alim.png",
        src_path=str(src),
        kind="excerpt",
        from_file="sources/spec.pdf",
        from_page="7",
        from_figure="2",
    )
    assert code == 0 and err == ""
    assert report["kind"] == "excerpt"
    assert report["parent"] == "sources/spec.pdf"
    assert report["page"] == 7
    assert report["figure"] == "2"
    assert report["markdown"] == "![schema alim](sources/images/schema_alim.png)"
    assert "*Extrait de sources/spec.pdf p.7 fig.2.*" == report["provenance_line"]
    meta = json.loads(
        (tmp_path / "sources" / "images" / "schema_alim.png.meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["parent"] == "sources/spec.pdf"
    assert meta["page"] == 7
    assert meta["figure"] == "2"


def test_from_file_without_kind_infers_excerpt(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    src = _write_png(tmp_path / "a.png")
    report, _, code = si.stage_image(
        tmp_path, "crop.png", src_path=str(src), from_file="spec.pdf"
    )
    assert code == 0
    assert report["kind"] == "excerpt"
    assert report["parent"] == "sources/spec.pdf"


def test_original_rejects_from_file(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    src = _write_png(tmp_path / "a.png")
    _, err, code = si.stage_image(
        tmp_path,
        "photo.png",
        src_path=str(src),
        kind="original",
        from_file="sources/spec.pdf",
    )
    assert code == 2
    assert "original" in err


def test_existing_dest_updates_sidecar_without_kilo(tmp_path: Path, monkeypatch):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "spec.pdf").write_bytes(b"%PDF-1.4\n")
    dest = _write_png(tmp_path / "sources" / "images" / "crop.png")
    monkeypatch.delenv("KILO_DB", raising=False)
    report, err, code = si.stage_image(
        tmp_path,
        "crop.png",
        kind="excerpt",
        from_file="sources/spec.pdf",
        from_page="3",
        from_figure="tableau 3",
    )
    assert code == 0 and err == ""
    assert report["status"] == "skipped"
    assert report["kind"] == "excerpt"
    assert dest.read_bytes() == PNG
    meta = json.loads(
        (tmp_path / "sources" / "images" / "crop.png.meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["kind"] == "excerpt"
    assert meta["parent"] == "sources/spec.pdf"
    assert meta["page"] == 3
    assert "tableau 3" in report["provenance_line"]


def test_chat_paste_rejects_original_before_kilo(tmp_path: Path, monkeypatch):
    (tmp_path / "sources").mkdir()
    called = []
    monkeypatch.setattr(si, "find_kilo_db", lambda *_a, **_k: called.append(True))
    report, err, code = si.stage_image(tmp_path, "crop.png", kind="original")
    assert report is None and code == 2
    assert "refuse" in err
    assert called == []
    assert not (tmp_path / "sources" / "images" / "crop.png").exists()


def test_existing_file_accepts_original_without_kilo(tmp_path: Path, monkeypatch):
    (tmp_path / "sources").mkdir()
    _write_png(tmp_path / "sources" / "images" / "photo.png")
    monkeypatch.setattr(
        si, "find_kilo_db", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("kilo"))
    )
    report, err, code = si.stage_image(tmp_path, "photo.png", kind="original")
    assert code == 0 and err == ""
    assert report["kind"] == "original"
    assert "Source originale" in report["provenance_line"]


def test_original_sidecar_and_line(tmp_path: Path):
    (tmp_path / "sources").mkdir()
    src = _write_png(tmp_path / "a.png")
    report, _, code = si.stage_image(
        tmp_path, "plaque.png", src_path=str(src), kind="original"
    )
    assert code == 0
    assert report["kind"] == "original"
    assert "Source originale" in report["provenance_line"]
    meta = json.loads(
        (tmp_path / "sources" / "images" / "plaque.png.meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["kind"] == "original"
    assert meta["parent"] == ""
