"""Tests du harness : la configuration Kilo generee doit etre conforme au schema
officiel, et les verrous doivent etre effectivement presents dedans."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))

import detect_kilo  # noqa: E402


@pytest.fixture(scope="module")
def built() -> dict:
    config, _ = detect_kilo.build_config()
    return config


def test_config_validates_against_official_schema(built: dict):
    blocking, _ = detect_kilo.validate(built)
    assert blocking == [], f"config invalide : {blocking[:5]}"


def test_only_model_catalog_warnings_are_tolerated(built: dict):
    """La tolerance doit rester etroite : uniquement les Model IDs hors
    catalogue models.dev, jamais une faute de forme."""
    _, tolerated = detect_kilo.validate(built)
    assert all("Model ID hors catalogue" in item for item in tolerated)


def test_validation_is_offline():
    """La validation ne doit contacter aucun serveur : derriere un proxy
    d'entreprise, une reference distante fait echouer l'installation sur un
    detail cosmetique."""
    schema = json.dumps(detect_kilo.load_schema())
    assert "models.dev" not in schema, "reference externe encore presente"


def test_private_gateway_model_ids_are_accepted():
    """Un Model ID de gateway prive n'est dans aucun catalogue public : il doit
    passer la validation, sinon aucune config d'entreprise n'est installable."""
    config, _ = detect_kilo.build_config()
    config["model"] = "sidonie/deepseek-v4-flash-interne"
    config["agent"]["ingest"]["model"] = "sidonie/qwen-3.6-35b-a3b-thinking"
    blocking, tolerated = detect_kilo.validate(config)
    assert blocking == [] and tolerated == []


def test_lock_zero_is_present(built: dict):
    """Verrou n.0 : l'agent ne doit pas recevoir de flux binaire illisible, car
    c'est ce bruit qui declenche « je vais coder un parser »."""
    read = built["permission"]["read"]
    for extension in ("pdf", "docx", "xlsx", "pptx", "xls", "doc"):
        assert read[f"sources/**/*.{extension}"] == "deny"
    assert read["*"] == "allow", "l'agent doit garder la lecture du reste"


def test_mcp_declaration_matches_schema_shape(built: dict):
    """command est un TABLEAU et les variables s'appellent environment : deux
    pieges ou une config ecrite de memoire echoue silencieusement."""
    server = built["mcp"]["agent-lab-doc"]
    assert server["type"] == "local"
    assert isinstance(server["command"], list) and len(server["command"]) == 2
    assert Path(server["command"][1]).name == "agent_lab_doc.py"
    assert "AGENT_LAB_HOME" in server["environment"]
    assert "args" not in server and "env" not in server
    assert "cwd" not in server, "le cwd doit rester la racine du workspace"


def test_all_four_agents_are_built_from_markdown(built: dict):
    agents = built["agent"]
    assert set(agents) == {"plan", "ingest", "deliver", "qa"}
    for name, agent in agents.items():
        assert agent["prompt"].strip(), f"{name} sans prompt"
        assert agent["description"].strip(), f"{name} sans description"
        assert "permission" in agent, f"{name} sans perimetre de droits"


def test_ingest_cannot_write_outside_extracts(built: dict):
    edit = built["agent"]["ingest"]["permission"]["edit"]
    assert edit["extracts/**/*.md"] == "allow"
    assert edit["*"] == "deny"


def test_qa_is_strictly_read_only(built: dict):
    permission = built["agent"]["qa"]["permission"]
    assert permission["edit"] == {"*": "deny"}
    assert permission["bash"] == {"*": "deny"}
    assert permission["task"] == "deny"


def test_plan_cannot_run_commands_but_can_delegate(built: dict):
    permission = built["agent"]["plan"]["permission"]
    assert permission["bash"] == {"*": "deny"}
    task = permission["task"]
    assert task["ingest"] == "allow"
    assert task["deliver"] == "allow"
    assert task["qa"] == "allow"
    assert task["*"] == "deny"


def test_doc_write_skill_keeps_drafts_out_of_extracts():
    """Un brouillon dans extracts/ fait echouer plan (edit deny) puis lancer
    general. La skill ne doit proposer que output/."""
    text = (HOME / "skills" / "doc-write" / "SKILL.md").read_text(encoding="utf-8")
    assert "uniquement dans `output/`" in text
    procedure = text.split("## Procédure", 1)[1].split("## Markdown", 1)[0]
    assert "dans `extracts/` ou `output/`" not in procedure


def test_agent_models_resolve_to_the_declared_provider(built: dict):
    provider = next(iter(built["provider"]))
    for name, agent in built["agent"].items():
        assert agent["model"].startswith(provider + "/"), (
            f"{name} pointe vers un provider inconnu : {agent['model']}"
        )


def test_slash_commands_exist_and_are_routed(built: dict):
    commands = built["command"]
    assert {"intake", "ingest", "qa", "deliver", "lint", "stage-image", "render-pages", "wiki"} <= set(commands)
    assert commands["ingest"]["agent"] == "ingest"
    assert commands["qa"]["agent"] == "qa"
    assert commands["stage-image"]["agent"] == "plan"
    assert commands["render-pages"]["agent"] == "plan"
    assert commands["wiki"]["agent"] == "plan"
    for name, command in commands.items():
        assert command["template"].strip(), f"/{name} sans template"


def test_plan_stages_chat_images_via_mcp():
    """plan n'a ni bash ni write sur sources/ : la seule porte est le MCP."""
    text = (HOME / "agents" / "plan.md").read_text(encoding="utf-8")
    assert "doc_stage_image" in text
    assert "Copy-Item" in text
    assert "../sources/" in text
    assert "sources/images/" in text
    skill = (HOME / "skills" / "case-intake" / "SKILL.md").read_text(encoding="utf-8")
    assert "doc_stage_image" in skill
    assert "sauvegarde cette image" in skill
    assert "sources/images/" in skill


def test_plan_renders_named_pdf_pages_via_mcp():
    text = (HOME / "agents" / "plan.md").read_text(encoding="utf-8")
    assert "doc_render_pages" in text
    assert "extracts/*.pdf.md" in text
    skill = (HOME / "skills" / "doc-read" / "SKILL.md").read_text(encoding="utf-8")
    assert "doc_render_pages" in skill
    assert "rends la page 4" in skill
    assert "figure=" in skill
    assert "analyse la figure 2" in skill
    bash = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert "*render_pages.py*" in bash
    assert "figure='2'" in bash
    assert "figure=" in text or 'figure="' in text


def test_plan_searches_wiki_via_mcp():
    text = (HOME / "agents" / "plan.md").read_text(encoding="utf-8")
    assert "wiki_search" in text
    assert "wiki_stage" in text
    assert "extracts/wiki/" in text
    assert "[titre](url)" in text
    skill = (HOME / "skills" / "wiki" / "SKILL.md").read_text(encoding="utf-8")
    assert "cherche dans Confluence" in skill
    assert "TELLE QUELLE" in skill
    assert "wiki_create" in skill
    bash = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert "*wiki.py*" in bash
    assert 'CONFLUENCE_TOKEN' not in bash


def test_user_commands_run_in_session_not_as_nested_subtask(built: dict):
    """subtask:true + mode:subagent bloque Kilo VS Code : le fils reste sur
    Starting, le pere sur Delegating work, l'invite de permission n'apparait pas."""
    for name in ("ingest", "deliver", "qa"):
        assert built["agent"][name]["mode"] == "all", name
        assert built["command"][name].get("subtask") is not True, name


def test_jsonc_stripper_keeps_strings_intact():
    """Un // dans une URL ne doit pas etre pris pour un commentaire."""
    source = """
    {
      // vrai commentaire
      "url": "https://exemple.corp/v1", /* autre commentaire */
      "chemin": "C:/a/b",
      "liste": [1, 2,],
    }
    """
    parsed = json.loads(detect_kilo.strip_jsonc(source))
    assert parsed["url"] == "https://exemple.corp/v1"
    assert parsed["chemin"] == "C:/a/b"
    assert parsed["liste"] == [1, 2]


def test_merge_preserves_existing_sidonie_catalog(built: dict):
    """--apply ne doit ni recreer labgw ni ecraser le catalogue Sidonie."""
    existing = {
        "provider": {
            "sidonie": {
                "name": "sidonie",
                "models": {"Qwen3.6-35B-A3B": {"name": "Qwen3.6-35B-A3B"}},
            },
            "albert": {"name": "Albert API", "models": {}},
        }
    }
    merged = detect_kilo.deep_merge(existing, {"provider": built["provider"]})
    assert "labgw" not in merged["provider"]
    assert merged["provider"]["sidonie"]["models"] == existing["provider"]["sidonie"]["models"]
    assert "albert" in merged["provider"]


def test_merge_preserves_user_settings():
    """detect_kilo ne doit jamais effacer un reglage personnel."""
    existing = {
        "reasoning_display": "expanded",
        "permission": {"read": {"*": "allow"}},
        "mcp": {"autre-serveur": {"type": "local", "command": ["x"]}},
    }
    merged = detect_kilo.deep_merge(existing, {"mcp": {"agent-lab-doc": {"type": "local"}}})
    assert merged["reasoning_display"] == "expanded"
    assert set(merged["mcp"]) == {"autre-serveur", "agent-lab-doc"}


def test_merge_overwrites_permissive_task_and_bash(built: dict):
    """Un `task: allow` ou `python -c *: allow` personnel ne doit plus survivre
    au --apply : c'est ce qui envoyait plan vers general + pdfplumber."""
    existing = {
        "permission": {
            "task": "allow",
            "bash": {"python -c *": "allow", "*": "ask"},
            "external_directory": {"D:\\\\data\\\\*": "allow"},
        }
    }
    merged = detect_kilo.deep_merge(existing, {"permission": built["permission"]})
    assert merged["permission"]["task"]["*"] == "ask"
    assert merged["permission"]["task"]["deliver"] == "allow"
    assert merged["permission"]["bash"]["python -c *"] == "deny"
    assert merged["permission"]["external_directory"]["D:\\\\data\\\\*"] == "allow"


def test_newer_kilo_keys_do_not_block_apply(tmp_path, built):
    """Un Kilo plus recent que le schema fige (indexing, subagent_*, flags
    experimental) ne doit pas faire echouer --apply : on fusionne, on garde."""
    existing = {
        "indexing": {"enabled": True, "provider": "openai-compatible"},
        "subagent_model": "sidonie/Gemma-4-26B-A4B",
        "subagent_variant": "low",
        "experimental": {
            "batch_tool": True,
            "codebase_search": True,
            "semantic_indexing": True,
            "agent_manager_tool": True,
        },
        "mcp": {"autre-serveur": {"type": "local", "command": ["echo"]}},
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    blocking_if_strict, _ = detect_kilo.validate(
        detect_kilo.deep_merge(existing, built)
    )
    assert blocking_if_strict, "le schema fige doit encore rejeter ces cles a --build"
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = json.loads((tmp_path / "kilo.jsonc").read_text(encoding="utf-8"))
    assert written["indexing"] == existing["indexing"]
    assert written["subagent_model"] == existing["subagent_model"]
    assert written["subagent_variant"] == existing["subagent_variant"]
    assert written["experimental"]["agent_manager_tool"] is True
    assert written["experimental"]["codebase_search"] is True
    assert "agent-lab-doc" in written["mcp"]
    assert "autre-serveur" in written["mcp"]
    backups = list(tmp_path.glob("kilo.jsonc.bak-*"))
    assert len(backups) == 1


def test_apply_still_rejects_broken_patch(tmp_path, built):
    """Une vraie faute de forme dans NOTRE patch (pas une cle inconnue)
    doit toujours empecher l'ecriture."""
    (tmp_path / "kilo.jsonc").write_text("{}\n", encoding="utf-8")
    broken = copy.deepcopy(built)
    broken["mcp"]["agent-lab-doc"]["command"] = "pas-un-tableau"
    assert detect_kilo.apply_v7(broken, tmp_path, force=False) == 1
    assert json.loads((tmp_path / "kilo.jsonc").read_text(encoding="utf-8")) == {}
