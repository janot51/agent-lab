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
    assert not (tmp_path / "sources" / "schema.png").exists()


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
