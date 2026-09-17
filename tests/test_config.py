"""Tests du harness : la configuration Kilo generee doit etre conforme au schema
officiel, et les verrous doivent etre effectivement presents dedans."""
from __future__ import annotations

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
    config["model"] = "labgw/deepseek-v4-flash-interne"
    config["agent"]["ingest"]["model"] = "labgw/qwen-3.6-35b-a3b-thinking"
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
    assert permission["task"] == "allow"


def test_agent_models_resolve_to_the_declared_provider(built: dict):
    provider = next(iter(built["provider"]))
    for name, agent in built["agent"].items():
        assert agent["model"].startswith(provider + "/"), (
            f"{name} pointe vers un provider inconnu : {agent['model']}"
        )


def test_slash_commands_exist_and_are_routed(built: dict):
    commands = built["command"]
    assert {"intake", "ingest", "qa", "deliver", "lint"} <= set(commands)
    assert commands["ingest"]["agent"] == "ingest"
    assert commands["qa"]["agent"] == "qa"
    for name, command in commands.items():
        assert command["template"].strip(), f"/{name} sans template"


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
