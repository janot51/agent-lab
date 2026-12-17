"""Tests du harness : la configuration Kilo generee doit etre conforme au schema
officiel, et les verrous doivent etre effectivement presents dedans."""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path

import pytest
import yaml

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "config"))

VSCODE_CATALOG_DENY = (
    "question",
    "todowrite",
    "todoread",
    "suggest",
    "plan_exit",
    "open_plan",
    "chart",
    "goal",
    "goal_report",
    "agent_manager",
    "agent_manager_models",
    "cron_create",
    "cron_list",
    "cron_delete",
    "schedule_wakeup",
    "cancel_wakeup",
)

import detect_kilo  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_agent_lab_memory_home(monkeypatch, tmp_path_factory):
    """apply_v7 ne doit pas écrire dans le vrai dossier mémoire."""
    monkeypatch.setenv(
        "AGENT_LAB_MEMORY_HOME",
        str(tmp_path_factory.mktemp("memhome")),
    )
    monkeypatch.setenv("AGENT_LAB_MEMORY_INSTRUCTIONS", "1")
    monkeypatch.delenv("AGENT_LAB_MEMORY_PROFILE", raising=False)


def _load_jsonc(path: Path) -> dict:
    return json.loads(detect_kilo.strip_jsonc(path.read_text(encoding="utf-8")))

_AGENT_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)


def _agent_edit_permission(name: str) -> dict:
    text = (HOME / "agents" / f"{name}.md").read_text(encoding="utf-8")
    match = _AGENT_FRONTMATTER_RE.match(text)
    assert match, f"{name}.md sans frontmatter"
    meta = yaml.safe_load(match.group(1)) or {}
    return meta["permission"]["edit"]


def kilo_glob(path: str, pattern: str) -> bool:
    """Meme traduction que Kilo 7.8 : antislash vers slash, chaque `*` devient `.*`."""
    path = path.replace("\\", "/")
    pattern = pattern.replace("\\", "/")
    escaped = re.sub(r"([.+^${}()|[\]\\])", r"\\\1", pattern)
    regex = escaped.replace("*", ".*").replace("?", ".")
    if regex.endswith(" .*"):
        regex = regex[:-3] + "( .*)?"
    return re.fullmatch(regex, path, flags=re.DOTALL | re.IGNORECASE) is not None


# Kilo v7.8.28 exclut ces commandes des motifs bash. external_directory les juge.
_KILO_CWD_COMMANDS = frozenset(
    {"cd", "chdir", "popd", "pushd", "push-location", "set-location"}
)


def split_shell_approx(command: str) -> list[str]:
    """Découpe &&, ||, ;, | et & hors guillemets.

    Approximation des essais. Kilo v7.8.28 découpe avec tree-sitter
    (bash et PowerShell), pas avec cette coupe.
    """
    parts: list[str] = []
    buf: list[str] = []
    quote = ""
    i = 0
    while i < len(command):
        ch = command[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if command.startswith("&&", i) or command.startswith("||", i):
            parts.append("".join(buf))
            buf = []
            i += 2
            continue
        if ch in ";&|":
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return [part.strip() for part in parts if part.strip()]


def _shell_command_name(subcommand: str) -> str:
    tokens = subcommand.replace("\\", "/").split()
    if not tokens:
        return ""
    return tokens[0].rsplit("/", 1)[-1].casefold()


def kilo_bash_decision(command: str, rules: dict) -> str | None:
    """Une sous-commande, findLast. Un deny bloque toute la ligne.

    None : seules des commandes de dossier (cd, pushd, Set-Location).
    Kilo les sort des motifs bash et les traite par external_directory.
    """
    decisions: list[str] = []
    for part in split_shell_approx(command):
        if _shell_command_name(part) in _KILO_CWD_COMMANDS:
            continue
        action = None
        for pattern, act in rules.items():
            if kilo_glob(part, pattern):
                action = act
        if action is not None:
            decisions.append(str(action))
    if not decisions:
        return None
    if "deny" in decisions:
        return "deny"
    return decisions[-1]


def last_edit(path: str, edit: dict) -> str | None:
    """Derniere regle qui matche, comme Permission.evaluate de Kilo."""
    action = None
    for pattern, act in edit.items():
        if kilo_glob(path, pattern):
            action = act
    return action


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


IMAGE_READ_DENY = (
    "**/*.png",
    "**/*.jpg",
    "**/*.jpeg",
    "**/*.webp",
    "**/*.gif",
    "**/*.tif",
    "**/*.tiff",
    "**/*.bmp",
)


def test_lock_zero_is_present(built: dict):
    """Verrou n.0 : l'agent ne doit pas recevoir de flux binaire illisible, car
    c'est ce bruit qui declenche « je vais coder un parser »."""
    read = built["permission"]["read"]
    for extension in ("pdf", "docx", "xlsx", "pptx", "xls", "doc"):
        assert read[f"sources/**/*.{extension}"] == "deny"
    assert read["*"] == "allow", "l'agent doit garder la lecture du reste"
    keys = list(read)
    assert keys.index("*") < keys.index("**/*.png")
    for pattern in IMAGE_READ_DENY:
        assert read[pattern] == "deny"
    assert read["**/*.pst"] == "deny"
    assert keys.index("*") < keys.index("**/*.pst")


def test_mcp_declaration_matches_schema_shape(built: dict):
    """command est un TABLEAU et les variables s'appellent environment : deux
    pieges ou une config ecrite de memoire echoue silencieusement."""
    server = built["mcp"]["lab"]
    assert server["type"] == "local"
    assert isinstance(server["command"], list) and len(server["command"]) == 2
    assert Path(server["command"][1]).name == "agent_lab_doc.py"
    assert "AGENT_LAB_HOME" in server["environment"]
    assert "args" not in server and "env" not in server
    assert "cwd" not in server, "le cwd doit rester la racine du workspace"


def test_all_agents_are_built_from_markdown(built: dict):
    agents = built["agent"]
    custom = {
        "plan", "eliza", "chef", "ingest", "deliver", "qa", "vision", "lint", "grok",
    }
    assert set(agents) == custom | set(detect_kilo.DISABLED_KILO_AGENTS)
    for name in detect_kilo.SYSTEM_KILO_AGENTS:
        assert name not in agents, name
    assert agents["plan"] == {"disable": True}
    assert agents["eliza"]["options"]["displayName"] == "Eliza"
    assert agents["chef"]["options"]["displayName"] == "Chef"
    assert built["default_agent"] == "eliza"
    for name, agent in agents.items():
        if name == "plan" or agent.get("disable"):
            continue
        assert agent["prompt"].strip(), f"{name} sans prompt"
        assert agent["description"].strip(), f"{name} sans description"
        assert "permission" in agent, f"{name} sans perimetre de droits"


INGEST_EDIT_ALLOWS = frozenset(
    {
        "**/extracts/**/*.md",
        "**/extracts/**/*.json",
        "**/extracts/*.md",
        "**/extracts/*.json",
        "extracts/*.md",
        "extracts/**/*.md",
        "extracts/*.json",
        "extracts/**/*.json",
    }
)

DELIVER_EDIT_ALLOWS = frozenset(
    {
        "**/output/*.md",
        "**/output/**/*.md",
        "output/*.md",
        "output/**/*.md",
        "**/output/*.json",
        "**/output/**/*.json",
        "output/*.json",
        "output/**/*.json",
        "**/output/*.csv",
        "**/output/**/*.csv",
        "output/*.csv",
        "output/**/*.csv",
    }
)


def test_ingest_cannot_write_outside_extracts(built: dict):
    edit = built["agent"]["ingest"]["permission"]["edit"]
    assert edit["*"] == "deny"
    assert set(INGEST_EDIT_ALLOWS) <= set(edit)
    assert last_edit("Users/x/affaire/output/x.md", edit) == "deny"
    assert last_edit("output/x.md", edit) == "deny"


def test_ingest_edit_patterns_are_worktree_safe():
    edit = _agent_edit_permission("ingest")
    keys = list(edit.keys())
    assert keys[0] == "*"
    assert edit["*"] == "deny"
    allows = {pattern for pattern, action in edit.items() if action == "allow"}
    assert allows == set(INGEST_EDIT_ALLOWS)
    assert not any("output" in pattern for pattern in allows)
    assert not any("sources" in pattern for pattern in allows)
    assert last_edit("Users/x/affaire/extracts/a.pdf.md", edit) == "allow"
    assert last_edit("extracts/a.pdf.md", edit) == "allow"
    assert last_edit("Users/x/affaire/extracts/wiki/n.md", edit) == "allow"
    assert last_edit(
        "Users/x/affaire/extracts/a.pdf.md".replace("/", "\\"), edit
    ) == "allow"
    assert last_edit("Users/x/affaire/output/x.md", edit) == "deny"
    assert last_edit("output/x.md", edit) == "deny"
    assert last_edit("Users/x/affaire/sources/a.pdf", edit) == "deny"
    assert last_edit("Users/x/affaire/analysis/x.py", edit) == "deny"


def test_deliver_edit_patterns_are_worktree_safe():
    edit = _agent_edit_permission("deliver")
    keys = list(edit.keys())
    assert keys[0] == "*"
    assert edit["*"] == "deny"
    allows = {pattern for pattern, action in edit.items() if action == "allow"}
    assert allows == set(DELIVER_EDIT_ALLOWS)
    assert not any("extracts" in pattern for pattern in allows)
    assert not any("sources" in pattern for pattern in allows)
    assert last_edit("Users/x/affaire/output/x.md", edit) == "allow"
    assert last_edit("output/x.md", edit) == "allow"
    assert last_edit("Users/x/affaire/output/RID_columns.json", edit) == "allow"
    assert last_edit("output/RID_columns.json", edit) == "allow"
    assert last_edit("output/mesures.csv", edit) == "allow"
    assert last_edit("Users/x/affaire/output/reprise/mesures.csv", edit) == "allow"
    assert last_edit("Users/x/affaire/sources/output/x.json", edit) == "deny"
    assert last_edit("Users/x/affaire/analysis/output/x.csv", edit) == "deny"
    assert last_edit("Users/x/affaire/output/brouillon.md", edit) == "allow"
    assert last_edit("output/brouillon.md", edit) == "allow"
    assert last_edit(
        "Users/x/affaire/output/x.md".replace("/", "\\"), edit
    ) == "allow"
    # Risque accepté (même cause que **/output/*.md sur toute profondeur) :
    # deliver pourrait encore écrire …/extracts/output/x.md ; ingest …/output/extracts/x.md.
    # Ne pas tenter de corriger ici.
    assert last_edit("Users/x/affaire/extracts/a.pdf.md", edit) == "deny"
    assert last_edit("Users/x/affaire/sources/output/x.pdf", edit) == "deny"
    assert last_edit("Users/x/affaire/sources/output/x.md", edit) == "deny"
    assert last_edit("sources/output/x.md", edit) == "deny"
    assert last_edit(
        "Users/x/affaire/sources/output/x.md".replace("/", "\\"), edit
    ) == "deny"
    assert last_edit(
        "sources/output/x.md".replace("/", "\\"), edit
    ) == "deny"
    assert last_edit("Users/x/affaire/analysis/output/x.md", edit) == "deny"


def test_qa_never_allows_edit():
    edit = _agent_edit_permission("qa")
    keys = list(edit.keys())
    assert keys[0] == "*"
    assert edit["*"] == "deny"
    assert not any(action == "allow" for action in edit.values())
    for path in (
        "Users/x/affaire/extracts/a.pdf.md",
        "Users/x/affaire/output/x.md",
        "Users/x/affaire/analysis/x.py",
        "Users/x/affaire/sources/a.pdf",
        "extracts/a.pdf.md",
        "output/x.md",
    ):
        assert last_edit(path, edit) == "deny"


def test_non_vision_agents_cannot_read_pixels(built: dict):
    """La derniere regle qui matche gagne : le refus d'image est apres `*`."""
    for name in ("eliza", "chef", "ingest", "deliver", "qa"):
        read = built["agent"][name]["permission"]["read"]
        keys = list(read)
        assert keys.index("*") < keys.index("**/*.png")
        for pattern in IMAGE_READ_DENY:
            assert read[pattern] == "deny", name
        assert read["**/*.pst"] == "deny", name
        assert keys.index("*") < keys.index("**/*.pst")
    vision = built["agent"]["vision"]["permission"]["read"]
    assert vision["*"] == "allow"
    assert "**/*.png" not in vision
    assert vision["**/*.pst"] == "deny"


def test_bash_catch_all_denies_before_the_allowlist(built: dict):
    """Aucun allow de script. `*>*` ferme les redirections, en dernier."""
    bash = built["permission"]["bash"]
    keys = list(bash)
    assert bash["*"] == "deny"
    assert "ask" not in bash.values()
    assert "allow" not in bash.values()
    assert "python analysis/*" not in bash
    assert "*agent-lab*" not in "".join(bash)
    assert "$AGENT_LAB_HOME" not in "".join(bash)
    assert "$py" not in "".join(bash)
    assert keys.index("*") < keys.index("*personal_memory_control*")
    assert keys.index("*personal_memory_control*") < keys.index("*/..*")
    assert keys.index("*/..*") < keys.index("*../*")
    assert keys.index("*../*") < keys.index("*~?.py*")
    assert keys.index("*~?.py*") < keys.index("*$(*")
    assert "`" in keys[-2]
    assert keys[-1] == "*>*"
    assert bash["*>*"] == "deny"
    assert built["permission"]["external_directory"]["*"] == "deny"


def test_wiki_stage_reste_en_ask(built: dict):
    """Ecriture de contexte : une carte. Le dialecte herite n'auto-approuve
    pas wiki_stage, et un allow deja clique est remis en ask au --apply."""
    perm = built["permission"]
    assert perm["lab_wiki_stage"] == "ask"
    assert perm["agent-lab-doc_wiki_stage"] == "ask"
    raw = json.loads(
        detect_kilo.strip_jsonc((HOME / "config" / "mcp.json").read_text(encoding="utf-8"))
    )
    allowed = raw["mcpServers"]["lab"]["alwaysAllow"]
    assert "wiki_stage" not in allowed
    assert "wiki_get" in allowed and "wiki_search" in allowed
    clicked = {
        "permission": {
            "lab_wiki_stage": {"*": "allow"},
            "agent-lab-doc_wiki_stage": {"*": "allow"},
        }
    }
    merged = detect_kilo.deep_merge(clicked, {"permission": perm})
    assert merged["permission"]["lab_wiki_stage"] == "ask"
    assert merged["permission"]["agent-lab-doc_wiki_stage"] == "ask"


def test_bash_allowlist_requires_agent_lab_path(built: dict):
    """Plus d'allow de script : ni variable, ni chemin absolu, ni sous-chaîne."""
    bash = built["permission"]["bash"]
    for script in (
        "extract.py",
        "write_office.py",
        "case_lint.py",
        "wiki.py",
        "stage_image.py",
        "render_pages.py",
        "mail.py",
        "check_citations.py",
        "carte.py",
        "open_source.py",
    ):
        assert all(script not in pattern for pattern in bash), script
    assert all(bash[pattern] == "deny" for pattern in bash)


def test_bash_denies_memory_controller_and_dotdot(built: dict):
    """Une sous-commande, dernière règle (findLast). Un refus bloque toute la ligne.

    Approximation : découpage sur &&, ||, ;, | et & hors guillemets.
    Kilo v7.8.28 découpe avec tree-sitter (bash et PowerShell). cd, pushd
    et Set-Location ne passent pas par les motifs bash : external_directory.
    """
    bash = built["permission"]["bash"]
    assert bash["*personal_memory_control*"] == "deny"
    assert bash["*/..*"] == "deny"
    assert bash["*../*"] == "deny"
    assert bash["*~?.py*"] == "deny"
    assert "*..*" not in bash

    blocked = (
        r"python C:\Users\janot\agent-lab\scripts\extract.py\..",
        r"python C:\Users\janot\agent-lab\scripts\extract.py\..\personal_memory_control.py declare C:\profil",
        "python /home/janot/agent-lab/scripts/extract.py/../x.py",
        r"python C:\Users\janot\agent-lab\scripts\extract.py --help & python C:\Users\janot\agent-lab\scripts\PERSON~1.PY declare C:\profil",
        r"cd ..\x && python C:\Users\janot\agent-lab\scripts\personal_memory_control.py declare C:\profil",
        r"Set-Location ..\x ; python C:\Users\janot\agent-lab\scripts\personal_memory_control.py declare C:\profil",
        r"Get-Content phrase.txt | python C:\Users\janot\agent-lab\scripts\personal_memory_control.py declare C:\profil",
    )
    for command in blocked:
        assert kilo_bash_decision(command, bash) == "deny", command
    filenames = (
        'python "$AGENT_LAB_HOME/scripts/extract.py" "Note Vega... v2.pdf"',
        'python "$AGENT_LAB_HOME/scripts/extract.py" sources/Vega_v1..3.pdf',
        '$py $AGENT_LAB_HOME/scripts/wiki.py search "panne cryostat..."',
    )
    for command in filenames:
        assert kilo_bash_decision(command, bash) == "deny", command
        assert kilo_glob(command, "*/..*") is False
        assert kilo_glob(command, "*../*") is False
    assert kilo_glob("cd ..", "*/..*") is False
    assert kilo_glob("cd ..", "*../*") is False
    for command in ("cd ..", r"cd ..\x", "pushd ..", r"Set-Location ..\x"):
        assert kilo_bash_decision(command, bash) is None, command


def _merged_bash(built: dict, agent: str, command: str) -> str | None:
    decisions: list[str] = []
    for part in split_shell_approx(command):
        if _shell_command_name(part) in _KILO_CWD_COMMANDS:
            continue
        decisions.append(detect_kilo.kilo_evaluate_action(built, agent, "bash", part))
    if not decisions:
        return None
    if "deny" in decisions:
        return "deny"
    return decisions[-1]


def _absolute_script(bash: dict, script: str) -> str:
    keys = [
        pattern
        for pattern in bash
        if pattern.endswith(f"/scripts/{script} *") and "$" not in pattern
    ]
    assert len(keys) == 1, (script, keys)
    return keys[0][:-2]


def test_bash_allows_are_anchored_to_the_command(built: dict):
    """Ingest relance extract.py, deliver write_office.py. Le reste reste fermé."""
    home = detect_kilo.HOME.as_posix()
    python = __import__("sys").executable.replace("\\", "/")
    extract = (
        'python "$AGENT_LAB_HOME/scripts/extract.py" '
        "--in sources --out extracts --root ."
    )
    vega = 'python "$AGENT_LAB_HOME/scripts/extract.py" "Note Vega... v2.pdf"'
    call = (
        r"& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe "
        r"$env:AGENT_LAB_HOME\scripts\extract.py --in sources"
    )
    py_var = (
        r'& $py "$env:AGENT_LAB_HOME\scripts\extract.py" '
        "--in sources --out extracts --root ."
    )
    dollar_py = "$py $AGENT_LAB_HOME/scripts/extract.py sources/Vega_v1..3.pdf"
    installed = (
        _absolute_script(built["agent"]["ingest"]["permission"]["bash"], "extract.py")
        + ' "Note Vega... v2.pdf"'
    )
    assert installed.startswith(f"{python} {home}/scripts/extract.py")
    office = (
        r"& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe "
        r"$env:AGENT_LAB_HOME\scripts\write_office.py docx "
        r'--in "Note Vega... v2.pdf" --out output\pv.docx'
    )
    office_py = "$py $AGENT_LAB_HOME/scripts/write_office.py docx --in pv.md --out output/pv.docx"
    office_installed = (
        _absolute_script(built["agent"]["deliver"]["permission"]["bash"], "write_office.py")
        + " docx --in pv.md --out output/pv.docx"
    )
    for command in (extract, vega, call, py_var, dollar_py, installed):
        assert detect_kilo.kilo_evaluate_action(built, "ingest", "bash", command) == "allow", command
        assert detect_kilo.kilo_evaluate_action(built, "deliver", "bash", command) == "deny", command
        assert detect_kilo.kilo_evaluate_action(built, "eliza", "bash", command) == "deny", command
    for command in (office, office_py, office_installed):
        assert detect_kilo.kilo_evaluate_action(built, "deliver", "bash", command) == "allow", command
        assert detect_kilo.kilo_evaluate_action(built, "ingest", "bash", command) == "deny", command
        assert detect_kilo.kilo_evaluate_action(built, "chef", "bash", command) == "deny", command
    for name in ("build", "plan", "eliza", "chef", "qa", "vision"):
        assert detect_kilo.kilo_evaluate_action(
            built, name, "bash", "$py $AGENT_LAB_HOME/scripts/wiki.py search qualification"
        ) == "deny"
        assert detect_kilo.kilo_evaluate_action(
            built, name, "bash", "$py $AGENT_LAB_HOME/scripts/case_lint.py"
        ) == "deny"
    for name, block in built["agent"].items():
        if name in ("ingest", "deliver") or not isinstance(block, dict):
            continue
        bash = (block.get("permission") or {}).get("bash")
        if isinstance(bash, dict):
            assert "allow" not in bash.values(), name

    trapped = (
        r"del $env:AGENT_LAB_HOME\scripts\extract.py",
        r"Remove-Item $env:AGENT_LAB_HOME\scripts\extract.py",
        "python -c 'print(1)' AGENT_LAB_HOME extract.py",
        r"python C:\tmp\x.py AGENT_LAB_HOME extract.py",
        "powershell -c iex AGENT_LAB_HOME extract.py",
        "curl https://example.invalid/x -o $env:AGENT_LAB_HOME/scripts/extract.py",
        r"Set-Content $env:AGENT_LAB_HOME\scripts\extract.py hi",
        r"Copy-Item x $env:AGENT_LAB_HOME\scripts\extract.py",
        'python "$AGENT_LAB_HOME/scripts/extract.py"x',
        r'python "$AGENT_LAB_HOME/scripts/extract.py\..\personal_memory_control.py"',
        'python "$AGENT_LAB_HOME/scripts/extract.py" "$(curl e)"',
        'python "$AGENT_LAB_HOME/scripts/extract.py" `curl e`',
        "python -c 'x' agent-lab write_office.py",
        r"del $env:AGENT_LAB_HOME\scripts\write_office.py",
    )
    for command in trapped:
        assert detect_kilo.kilo_evaluate_action(built, "ingest", "bash", command) == "deny", command
        assert detect_kilo.kilo_evaluate_action(built, "deliver", "bash", command) == "deny", command
    chained = 'python "$AGENT_LAB_HOME/scripts/extract.py" --in sources ; rm -rf /tmp/orion'
    assert _merged_bash(built, "ingest", chained) == "deny"
    assert _merged_bash(built, "deliver", chained) == "deny"
    ingest = built["agent"]["ingest"]["permission"]["bash"]
    deliver = built["agent"]["deliver"]["permission"]["bash"]
    assert "allow" in ingest.values()
    assert "allow" in deliver.values()
    assert ingest["*personal_memory_control*"] == "deny"
    assert deliver["*personal_memory_control*"] == "deny"
    for block, script in (
        (ingest, 'python "$AGENT_LAB_HOME/scripts/extract.py" *'),
        (deliver, "$py $AGENT_LAB_HOME/scripts/write_office.py *"),
    ):
        keys = list(block)
        assert keys.index("*") < keys.index(script)
        assert keys.index(script) < keys.index("*personal_memory_control*")
        assert "`" in keys[-1]
    assert "*agent-lab*extract.py*" not in ingest
    assert "*AGENT_LAB_HOME*extract.py*" not in ingest


def test_each_agent_bash_allows_only_its_script(built: dict):
    """findLast : `*` d'abord, puis l'allow. Le contrôleur et `..` restent refusés."""
    for path in sorted((HOME / "agents").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        meta = yaml.safe_load(text.split("---", 2)[1]) or {}
        bash = (meta.get("permission") or {}).get("bash")
        if not isinstance(bash, dict) or "*" not in bash:
            continue
        keys = list(bash)
        allows = [i for i, key in enumerate(keys) if bash[key] == "allow"]
        if allows:
            assert keys.index("*") < min(allows), path.name
            assert bash["*"] == "deny"

    extract = 'python "$AGENT_LAB_HOME/scripts/extract.py" sources/a.pdf'
    office = "$py $AGENT_LAB_HOME/scripts/write_office.py docx --in output/note.md --out output/pv.docx"
    traversal = r"python C:\Users\janot\agent-lab\scripts\extract.py\..\personal_memory_control.py declare C:\profil"
    controller = r"python C:\Users\janot\agent-lab\scripts\personal_memory_control.py declare C:\profil"
    for name, block in built["agent"].items():
        if not isinstance(block, dict) or block.get("disable") or "permission" not in block:
            continue
        assert detect_kilo.kilo_evaluate_action(built, name, "bash", traversal) == "deny"
        assert detect_kilo.kilo_evaluate_action(built, name, "bash", controller) == "deny"
    assert detect_kilo.kilo_evaluate_action(built, "ingest", "bash", extract) == "allow"
    assert detect_kilo.kilo_tool_disabled(built, "ingest", "bash") is False
    assert detect_kilo.kilo_evaluate_action(built, "deliver", "bash", office) == "allow"
    assert detect_kilo.kilo_tool_disabled(built, "deliver", "bash") is False
    assert detect_kilo.kilo_evaluate_action(built, "eliza", "bash", extract) == "deny"
    assert detect_kilo.kilo_tool_disabled(built, "qa", "bash") is True


def test_qa_is_strictly_read_only(built: dict):
    permission = built["agent"]["qa"]["permission"]
    assert permission["edit"] == {"*": "deny"}
    assert permission["bash"] == {"*": "deny"}
    assert permission["task"] == "deny"


GROK_EXIT_TOOLS = (
    "wiki_search",
    "wiki_get",
    "wiki_stage",
    "wiki_unstage",
    "mail_search",
    "mail_get",
    "mail_stage",
    "mail_unstage",
    "mail_export_attachment",
    "carte_search",
    "carte_get",
    "carte_stage",
    "carte_unstage",
    "carte_report",
)


def _config_with_grok(monkeypatch, model: str) -> tuple[dict, list[str]]:
    real = detect_kilo.env_value

    def fake(name, fallback):
        if name == "MODEL_GROK":
            return model
        return real(name, fallback)

    monkeypatch.setattr(detect_kilo, "env_value", fake)
    return detect_kilo.build_config()


def test_grok_disabled_when_model_empty_or_bare(monkeypatch):
    for model in ("", "grok-4"):
        config, todo = _config_with_grok(monkeypatch, model)
        assert config["agent"]["grok"] == {"disable": True}
        assert "MODEL_GROK" not in todo
        assert "xai" not in config["enabled_providers"]


def test_grok_enabled_stays_inside_the_open_case(monkeypatch):
    config, todo = _config_with_grok(monkeypatch, "xai/grok-4")
    assert "MODEL_GROK" not in todo
    assert config["enabled_providers"] == ["sidonie", "albert"]
    grok = config["agent"]["grok"]
    assert grok["model"] == "xai/grok-4"
    assert grok["mode"] == "primary"
    assert grok["options"]["displayName"] == "Grok"
    assert "disable" not in grok
    assert "hidden" not in grok
    permission = grok["permission"]
    assert permission["task"] == "deny"
    assert permission["bash"] == {"*": "deny"}
    assert permission["background_process"] == {"*": "deny"}
    for tool in GROK_EXIT_TOOLS:
        assert permission[f"lab_{tool}"] == "deny"
        assert permission[f"agent-lab-doc_{tool}"] == "deny"
    assert "lab_carte_fts" not in permission
    assert "lab_doc_extract" not in permission
    edit = permission["edit"]
    assert edit["*"] == "deny"
    assert not any("demandes" in key for key in edit)
    assert last_edit("Users/x/affaire/NOTES.md", edit) == "allow"
    assert last_edit("Users/x/affaire/output/note.md", edit) == "allow"
    assert last_edit("Users/x/affaire/output/RID_columns.json", edit) == "deny"
    assert last_edit("Users/x/affaire/output/mesures.csv", edit) == "deny"
    assert last_edit("Users/x/affaire/analysis/fit.py", edit) == "allow"
    assert last_edit("Users/x/affaire/extracts/a.md", edit) == "deny"
    home = detect_kilo.HOME.as_posix()
    assert last_edit(f"{home}/demandes/x.md", edit) == "deny"
    assert last_edit(f"{home}/agents/eliza.md", edit) == "deny"
    ext = permission["external_directory"]
    assert ext["*"] == "deny"
    assert last_edit(f"{home}/skills/doc-read/SKILL.md", ext) == "allow"
    assert last_edit(f"{home}/agents/grok.md", ext) == "allow"
    assert last_edit("D:/autre/readme.md", ext) == "deny"
    read = permission["read"]
    assert list(read).index("*") < list(read).index("**/*.png")


@pytest.mark.parametrize("primary", ("eliza", "chef"))
def test_plan_cannot_run_commands_but_can_delegate(primary: str, built: dict):
    permission = built["agent"][primary]["permission"]
    assert permission["bash"] == {"*": "deny"}
    task = permission["task"]
    assert task["ingest"] == "allow"
    assert task["deliver"] == "allow"
    assert task["qa"] == "allow"
    assert task["vision"] == "deny"
    assert task["*"] == "deny"
    edit = permission["edit"]
    edit_keys = list(edit)
    task_keys = list(task)
    # Kilo retire write et task si la derniere regle de la cle est `*: deny`.
    assert edit_keys.index("*") < edit_keys.index("NOTES.md")
    assert edit_keys.index("*") < edit_keys.index("**/NOTES.md")
    assert edit_keys.index("*") < edit_keys.index("output/*.md")
    assert edit_keys.index("*") < edit_keys.index("output/**/*.md")
    assert edit_keys.index("*") < edit_keys.index("**/output/*.md")
    assert edit_keys.index("*") < edit_keys.index("**/output/**/*.md")
    assert edit_keys.index("*") < edit_keys.index("output/*.json")
    assert edit_keys.index("*") < edit_keys.index("**/output/*.csv")
    assert edit_keys[-1] != "*"
    assert kilo_glob("output/Note_Expertises_EP_XIFU.md", "output/*.md")
    assert kilo_glob("output/sous/note.md", "output/**/*.md")
    assert not kilo_glob("output/Note_Expertises_EP_XIFU.md", "output/**/*.md")
    # Affaire hors depot git : worktree Kilo = `/`, chemin relatif au lecteur.
    nested = (
        "Users/exampleuser/Documents/affaire/output/Note_Expertises_EP_XIFU.md"
    )
    assert not kilo_glob(nested, "output/*.md")
    assert kilo_glob(nested, "**/output/*.md")
    assert kilo_glob(nested.replace("/", "\\"), "**/output/*.md")
    assert last_edit(nested, edit) == "allow"
    assert last_edit("output/Note_Expertises_EP_XIFU.md", edit) == "allow"
    assert last_edit("NOTES.md", edit) == "allow"
    assert last_edit("Users/exampleuser/Documents/affaire/NOTES.md", edit) == "allow"
    assert last_edit("Users/exampleuser/Documents/affaire/AGENTS.md", edit) == "allow"
    assert last_edit("Users/exampleuser/Documents/affaire/parse_pdf.py", edit) == "deny"
    assert last_edit("output/sous/note.md", edit) == "allow"
    assert last_edit("output/RID_columns.json", edit) == "allow"
    assert last_edit(nested.replace(".md", ".json"), edit) == "allow"
    assert last_edit("output/mesures.csv", edit) == "allow"
    assert last_edit("Users/x/affaire/extracts/table.json", edit) == "deny"
    assert task_keys.index("*") < task_keys.index("ingest")
    assert task_keys[-1] != "*"
    assert permission["background_process"] == {"*": "deny"}
    for key in VSCODE_CATALOG_DENY:
        assert permission[key] == "deny", key
    text = (HOME / "agents" / f"{primary}.md").read_text(encoding="utf-8")
    assert "doc_describe_image" in text
    assert "general" in text
    assert "résumé du chat" in text
    assert "Interdit : `task`" in text


@pytest.mark.parametrize("primary", ("eliza", "chef"))
def test_demande_harnais_ecriture_bornee(primary: str, built: dict):
    """Le dépôt est lisible. L'écriture n'y passe que pour demandes/*.md.
    La dernière règle qui matche gagne, y compris sur les fixtures output/."""
    home = detect_kilo.HOME.as_posix()
    edit = built["agent"][primary]["permission"]["edit"]
    read = built["agent"][primary]["permission"]["read"]
    cles = list(edit)
    assert cles.index("**/agent-lab/**") < cles.index("**/agent-lab/demandes/*.md")
    assert cles.index(f"{home}/**") < cles.index(f"{home}/demandes/*.md")
    assert cles[-1] == "demandes/*.md"
    assert last_edit(f"{home}/tests/fixtures/cite_render/output/tableau.md", edit) == "deny"
    assert last_edit(f"{home}/demandes/2026-10-26-essai.md", edit) == "allow"
    assert last_edit("demandes/2026-10-26-essai.md", edit) == "allow"
    assert last_edit("Users/exampleuser/Documents/affaire/output/note.md", edit) == "allow"
    assert last_edit(f"{home}/agents/eliza.md", edit) == "deny"
    assert last_edit(f"{home}/.env", read) == "deny"
    assert last_edit(f"{home}/.venv/Scripts/python.exe", read) == "deny"
    assert last_edit(f"{home}/agents/eliza.md", read) == "allow"
    text = (HOME / "agents" / f"{primary}.md").read_text(encoding="utf-8")
    assert "harness-demande" in text
    assert "n'édites pas" in text


def test_external_directory_ouvre_le_depot_apres_le_refus(built: dict):
    ext = built["permission"]["external_directory"]
    cles = list(ext)
    depot = detect_kilo.HOME.as_posix() + "/**"
    assert cles[0] == "*"
    assert ext["*"] == "deny"
    assert ext[depot] == "allow"
    assert cles.index("*") < cles.index(depot)


def test_retour_pointe_le_skill(built: dict):
    cmd = built["command"]["retour"]
    assert cmd["agent"] == "eliza"
    assert "harness-demande" in cmd["template"]
    assert "ARRETE-TOI" in cmd["template"]
    assert "detect_kilo.py" in cmd["template"]


def test_doc_write_skill_keeps_drafts_out_of_extracts():
    """Un brouillon dans extracts/ fait echouer plan (edit deny) puis lancer
    general. La skill ne doit proposer que output/."""
    text = (HOME / "skills" / "doc-write" / "SKILL.md").read_text(encoding="utf-8")
    assert "uniquement dans `output/`" in text
    procedure = text.split("## Procédure", 1)[1].split("## Markdown", 1)[0]
    assert "dans `extracts/` ou `output/`" not in procedure


def test_agent_models_resolve_to_the_declared_provider(built: dict):
    """Invariant : chaque modele reference est declare et active. Depuis 23079f6
    les agents sont sur albert ; sidonie reste declare."""
    enabled = built["enabled_providers"]
    providers = built["provider"]

    def check_model(label: str, model: str) -> None:
        assert model.count("/") == 1, f"{label} : forme provider/id attendue, got {model}"
        p, mid = model.split("/", 1)
        assert p in providers, f"{label} : provider {p!r} non declare pour {model}"
        assert p in enabled, f"{label} : provider {p!r} absent de enabled_providers"
        assert mid in providers[p]["models"], (
            f"{label} : {mid!r} absent du catalogue de {p}"
        )

    for name, agent in built["agent"].items():
        if agent.get("disable") is True:
            continue
        check_model(name, agent["model"])
    check_model("model", built["model"])
    check_model("small_model", built["small_model"])


def test_slash_commands_exist_and_are_routed(built: dict):
    commands = built["command"]
    assert {
        "intake",
        "ingest",
        "qa",
        "deliver",
        "lint",
        "stage-image",
        "render-pages",
        "wiki",
        "mail",
        "carte",
        "cherche",
        "reprendre",
        "tableau",
        "biblio",
        "memoire",
        "vision",
    } <= set(commands)
    assert commands["lint"]["agent"] == "lint"
    assert "case_lint" in commands["lint"]["template"]
    if detect_kilo.lab_single_agent_enabled():
        assert commands["ingest"]["agent"] == "eliza"
        assert commands["deliver"]["agent"] == "eliza"
        assert commands["qa"]["agent"] == "eliza"
    else:
        assert commands["ingest"]["agent"] == "ingest"
        assert commands["deliver"]["agent"] == "deliver"
        assert commands["qa"]["agent"] == "qa"
    assert "doc_check_citations" in commands["qa"]["template"]
    assert "output/" in commands["qa"]["template"]
    assert "doc_check_citations" not in commands["deliver"]["template"]
    assert commands["vision"]["agent"] == "vision"
    assert "model" not in commands["vision"]
    assert "$ARGUMENTS" in commands["vision"]["template"]
    assert "Liaisons" in commands["vision"]["template"]
    assert "où regarder" in commands["vision"]["template"]
    assert commands["intake"]["agent"] == "eliza"
    intake = commands["intake"]["template"]
    assert "case_init puis doc_inventory" not in intake
    assert "ecrire range" in intake
    assert "Tu ne copies pas" in intake
    assert "ARRETE-TOI" in intake
    assert "deplace ne comptent pas" in intake
    assert "recopie les noms" not in intake
    for rel in ("agents/eliza.md", "agents/chef.md"):
        card = (HOME / rel).read_text(encoding="utf-8")
        assert "Une salutation ne lance aucun outil." in card
        assert "première action sur une affaire inconnue est `case_init`" not in card
    for rel in (
        "agents/eliza.md",
        "agents/chef.md",
        "skills/case-intake/SKILL.md",
        "templates/AGENTS.case.md",
    ):
        body = (HOME / rel).read_text(encoding="utf-8")
        assert "rangé" in body, rel
        assert "case_init` puis" not in body, rel
    assert commands["stage-image"]["agent"] == "eliza"
    assert "SANS kind" in commands["stage-image"]["template"]
    assert commands["render-pages"]["agent"] == "eliza"
    assert commands["wiki"]["agent"] == "eliza"
    assert commands["mail"]["agent"] == "eliza"
    assert "Europe/Paris" in commands["mail"]["template"]
    assert commands["carte"]["agent"] == "eliza"
    assert commands["cherche"]["agent"] == "eliza"
    assert "carte_search" in commands["carte"]["template"]
    assert "carte_stage" in commands["carte"]["template"]
    assert "memoire-personnelle" in commands["memoire"]["template"]
    assert "personal_memory_control.py" in commands["memoire"]["template"]
    assert "MAIL" in commands["qa"]["template"]
    for name, command in commands.items():
        assert command["template"].strip(), f"/{name} sans template"


def test_plan_stages_chat_images_via_mcp():
    """plan n'a ni bash ni write sur sources/ : la seule porte est le MCP."""
    text = (HOME / "agents" / "chef.md").read_text(encoding="utf-8")
    assert "doc_stage_image" in text
    assert "Copy-Item" in text
    assert "sources/images/" in text
    assert "n'est pas une pièce neuve" in text
    assert "Skill `case-intake`" in text
    skill = (HOME / "skills" / "case-intake" / "SKILL.md").read_text(encoding="utf-8")
    assert "doc_stage_image" in skill
    assert "sauvegarde cette image" in skill
    assert "sources/images/" in skill
    assert "kind=" in skill
    assert 'kind="excerpt"' in skill
    assert "from_file" in skill
    assert "../sources/" in skill
    assert "Copy-Item" in skill


def test_plan_renders_named_pdf_pages_via_mcp():
    text = (HOME / "agents" / "chef.md").read_text(encoding="utf-8")
    assert "doc_render_pages" in text
    assert "n'est pas une page" in text
    assert "Skill `doc-read`" in text
    skill = (HOME / "skills" / "doc-read" / "SKILL.md").read_text(encoding="utf-8")
    assert "doc_render_pages" in skill
    assert "rends la page 4" in skill
    assert "figure=" in skill
    assert "analyse la figure 2" not in skill
    assert "vision sur cette page" not in skill
    assert "skill vision" in skill
    assert "extracts/*.pdf.md" in skill
    assert "ne rappelles pas" in skill
    bash = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert "scripts/render_pages.py" not in bash
    assert "*render_pages.py*" not in bash
    assert "figure='2'" in bash
    assert "n'appelle pas doc_render_pages" in bash


def test_existing_extract_is_read_not_rerun():
    ingest = (HOME / "agents" / "ingest.md").read_text(encoding="utf-8")
    assert "ne se relance pas" in ingest
    assert "PERIME" in ingest
    assert "force=true" in ingest
    skill = (HOME / "skills" / "doc-read" / "SKILL.md").read_text(encoding="utf-8")
    assert "Lire l'extrait s'il existe" in skill
    plan = (HOME / "agents" / "chef.md").read_text(encoding="utf-8")
    assert "sans** miroir" in plan
    bash = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert "n'appelle pas doc_extract" in bash


def test_plan_searches_wiki_via_mcp():
    text = (HOME / "agents" / "chef.md").read_text(encoding="utf-8")
    assert "skill `wiki`" in text
    assert "wiki_search" in text
    assert "wiki_stage" in text
    assert "skill `mail`" in text
    assert "mail_search" in text
    assert "mail_stage" in text
    skill = (HOME / "skills" / "wiki" / "SKILL.md").read_text(encoding="utf-8")
    assert "cherche dans Confluence" in skill
    assert "dans le message de chat" in skill
    assert "TELLE QUELLE" in skill
    assert "wiki_create" in skill
    assert "wiki_unstage" in skill
    assert "extracts/wiki/" in skill
    assert "[titre](url)" in skill
    assert "tool `question`" not in skill
    assert "enlève-le de l'affaire" in skill
    mail = (HOME / "skills" / "mail" / "SKILL.md").read_text(encoding="utf-8")
    assert "mail_unstage" in mail
    assert "enlève-le de l'affaire" in mail
    assert "scope=recent" in mail
    bash = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert "scripts/wiki.py" not in bash
    assert "*wiki.py*" not in bash
    assert 'CONFLUENCE_TOKEN' not in bash
    assert "wiki_unstage seulement apres un oui" in bash
    assert "mail_unstage seulement apres un oui" in bash
    assert "tool question" not in bash


def test_plan_searches_carte_via_mcp():
    text = (HOME / "agents" / "chef.md").read_text(encoding="utf-8")
    assert "skill `carte`" in text
    assert "carte_search" in text
    assert "carte_stage" in text
    skill = (HOME / "skills" / "carte" / "SKILL.md").read_text(encoding="utf-8")
    assert "carte_search" in skill
    assert "carte_report" in skill
    assert "pages=all" in skill
    assert "TELLE QUELLE" in skill
    assert "XIFU" not in skill and "Athena" not in skill
    script = (HOME / "scripts" / "carte.py").read_text(encoding="utf-8")
    assert "XIFU" not in script and "Athena" not in script
    bash = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert "*carte.py*" not in bash
    assert "scripts/carte.py" not in bash
    assert "carte_stage seulement apres un oui" in bash


@pytest.mark.parametrize("primary", ("eliza", "chef"))
def test_chef_prompt_does_not_repeat_skill_procedures(primary: str):
    """La carte nomme le tool. Le mode d'emploi reste dans le skill."""
    text = (HOME / "agents" / f"{primary}.md").read_text(encoding="utf-8")
    for phrase in ("scope=recent", "pages=all", "[titre](url)"):
        assert phrase not in text, phrase


def _agent_markdown_body(name: str) -> str:
    text = (HOME / "agents" / f"{name}.md").read_text(encoding="utf-8")
    return text.split("---", 2)[2].strip()


AGENT_ROLE_LINE_RE = re.compile(r"^Tu es [^\n]+, pas exécutant\b", re.MULTILINE)


def _agent_body_without_role_line(body: str, *, agent: str) -> str:
    matches = list(AGENT_ROLE_LINE_RE.finditer(body))
    if len(matches) != 1:
        raise AssertionError(
            f"{agent} : ligne de rôle « Tu es …, pas exécutant » : "
            f"{len(matches)} occurrence(s), attendu 1"
        )
    match = matches[0]
    return body[: match.start()] + body[match.end() :]


def assert_eliza_operational_body_matches_chef(chef_body: str, eliza_body: str) -> None:
    """Eliza ajoute un persona ; la carte opérationnelle reste celle de chef."""
    assert eliza_body.startswith("Tu t'appelles Eliza")
    chef_reduced = _agent_body_without_role_line(chef_body, agent="chef")
    eliza_reduced = _agent_body_without_role_line(eliza_body, agent="eliza")
    assert chef_reduced in eliza_reduced, (
        "carte opérationnelle chef (hors ligne de rôle) absente du corps Eliza"
    )
    assert eliza_reduced.index(chef_reduced) > 0


def test_eliza_operational_body_matches_chef():
    assert_eliza_operational_body_matches_chef(
        _agent_markdown_body("chef"),
        _agent_markdown_body("eliza"),
    )


def test_eliza_operational_body_matches_chef_rejects_chef_card_drift():
    chef = _agent_markdown_body("chef")
    eliza = _agent_markdown_body("eliza")
    mutated = chef.replace(
        "Demande au harnais : si un outil manque",
        "Demande au harnais : si un outillage manque",
        1,
    )
    with pytest.raises(AssertionError):
        assert_eliza_operational_body_matches_chef(mutated, eliza)


def test_eliza_operational_body_matches_chef_rejects_duplicate_role_line():
    chef = _agent_markdown_body("chef")
    eliza = _agent_markdown_body("eliza")
    duplicated = chef + "\nTu es chef d'affaire, pas exécutant"
    with pytest.raises(AssertionError, match=r"occurrence\(s\)"):
        assert_eliza_operational_body_matches_chef(duplicated, eliza)


def test_memoire_mcp_server_registered(built: dict):
    assert "memoire" in built["mcp"]
    cmd = built["mcp"]["memoire"]["command"]
    assert isinstance(cmd, list)
    assert cmd[-1].endswith("mcp/agent_lab_memory.py")
    home = built["mcp"]["memoire"]["environment"]["AGENT_LAB_MEMORY_HOME"]
    assert home
    assert "{env:" not in home
    assert "\\" not in home


def test_memoire_denied_for_non_primary_agents(built: dict):
    from scripts.personal_memory.constants import MEMORY_MCP_KILO_KEYS

    allowed = {"eliza", "chef"}
    for name, agent in built["agent"].items():
        if agent.get("disable") is True:
            continue
        if name in allowed:
            continue
        perms = agent.get("permission", {})
        for key in MEMORY_MCP_KILO_KEYS:
            assert perms.get(key) == "deny", f"{name}.{key}"


def test_eliza_chef_memoire_permissions_ask(built: dict):
    from scripts.personal_memory.constants import MEMORY_MCP_KILO_KEYS

    for name in ("eliza", "chef"):
        perms = built["agent"][name]["permission"]
        for key in MEMORY_MCP_KILO_KEYS:
            assert perms.get(key) == "ask", name


def test_every_skill_has_kilo_frontmatter():
    """Sans name+description, Kilo n'indexe pas le skill (cas memoire-personnelle)."""
    paths = sorted((HOME / "skills").glob("*/SKILL.md"))
    assert paths
    found: set[str] = set()
    for path in paths:
        text = path.read_text(encoding="utf-8")
        parts = text.split("---", 2)
        assert len(parts) >= 3 and parts[0].strip() == "", (
            f"{path.parent.name}: SKILL.md doit commencer par un frontmatter YAML"
        )
        meta = yaml.safe_load(parts[1]) or {}
        name = meta.get("name")
        desc = meta.get("description")
        assert name == path.parent.name, f"{path.parent.name}: name={name!r}"
        assert isinstance(desc, str) and desc.strip(), f"{path.parent.name}: description vide"
        assert len(desc) <= 1024, (
            f"{path.parent.name}: description {len(desc)} car. > plafond Kilo 1024"
        )
        found.add(name)
    assert "memoire-personnelle" in found


def test_memoire_personnelle_skill_surface():
    text = (HOME / "skills" / "memoire-personnelle" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "name: memoire-personnelle" in text
    front = text.split("---", 2)[1]
    for phrase in (
        "/memoire",
        "memory_set_profile",
        "memory_grant_read_access",
        "personal_memory_control.py",
        "memory_apply_review",
    ):
        assert phrase in text, phrase
    assert "/memoire" in front
    assert "memory_apply_review" in front


def test_eliza_and_chef_share_permissions_and_model(built: dict):
    chef = built["agent"]["chef"]
    eliza = built["agent"]["eliza"]
    assert chef["permission"] == eliza["permission"]
    assert chef["model"] == eliza["model"]
    assert chef["mode"] == eliza["mode"]
    assert chef["options"]["displayName"] == "Chef"
    assert eliza["options"]["displayName"] == "Eliza"
    assert not chef.get("hidden")
    assert not eliza.get("hidden")


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_user_commands_modes_and_no_subtask(lab_single: str, monkeypatch):
    """Un subtask actif + mode subagent bloque Kilo VS Code : le fils reste sur
    Starting, le pere sur Delegating work, l'invite de permission n'apparait pas."""
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    built, _ = detect_kilo.build_config()
    delegated = ("ingest", "deliver", "qa")
    for name in delegated + ("vision",):
        assert built["command"][name].get("subtask") is not True, name
    assert built["agent"]["vision"]["mode"] == "all"
    if lab_single == "1":
        for name in delegated:
            assert built["agent"][name]["mode"] == "subagent", name
            assert built["agent"][name].get("hidden") is True, name
    else:
        for name in delegated:
            assert built["agent"][name]["mode"] == "all", name
            assert "hidden" not in built["agent"][name], name


def test_native_kilo_agents_are_disabled(built: dict):
    for name in detect_kilo.DISABLED_KILO_AGENTS:
        assert built["agent"][name] == {"disable": True}
    for name in detect_kilo.SYSTEM_KILO_AGENTS:
        assert name not in built["agent"]


def test_repair_restores_compaction_after_disable_stub():
    merged = {
        "small_model": "albert/deepseek-v4-flash",
        "model": "albert/autre",
        "agent": {
            "compaction": {"disable": True},
            "title": {"disable": True},
            "summary": {"disable": True},
            "eliza": {"mode": "primary"},
        },
    }
    notes = detect_kilo.repair_system_agents(merged)
    assert merged["agent"]["compaction"] == {"model": "albert/deepseek-v4-flash"}
    assert "title" not in merged["agent"]
    assert "summary" not in merged["agent"]
    assert merged["agent"]["eliza"] == {"mode": "primary"}
    assert any("compaction" in note for note in notes)


def test_repair_keeps_an_existing_compaction_model():
    merged = {
        "small_model": "albert/deepseek-v4-flash",
        "agent": {"compaction": {"model": "albert/gemma-4-31b-it", "disable": True}},
    }
    detect_kilo.repair_system_agents(merged)
    assert merged["agent"]["compaction"] == {"model": "albert/gemma-4-31b-it"}


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_native_kilo_agents_include_schema_and_code_build(lab_single: str, monkeypatch):
    raw = json.loads((HOME / "config" / "kilo.schema.json").read_text(encoding="utf-8"))
    schema_keys = set(raw["$defs"]["Config"]["properties"]["agent"]["properties"])
    native = set(detect_kilo.NATIVE_KILO_AGENTS)
    assert schema_keys <= native
    assert "code" in native and "build" in native
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    built, _ = detect_kilo.build_config()
    assert built["agent"]["code"] == {"disable": True}
    assert built["agent"]["build"] == {"disable": True}


def test_deliver_cannot_edit_extracts(built: dict):
    edit = built["agent"]["deliver"]["permission"]["edit"]
    assert not any("extracts" in pattern for pattern in edit)
    assert last_edit("Users/x/affaire/extracts/a.pdf.md", edit) == "deny"
    assert last_edit("extracts/a.pdf.md", edit) == "deny"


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
    sidonie_models = merged["provider"]["sidonie"]["models"]
    assert sidonie_models["Qwen3.6-35B-A3B"] == existing["provider"]["sidonie"]["models"][
        "Qwen3.6-35B-A3B"
    ]
    patch_models = built["provider"]["sidonie"]["models"]
    for model_id in patch_models:
        assert model_id in sidonie_models
    assert "albert" in merged["provider"]


def test_merge_preserves_user_settings():
    """detect_kilo ne doit jamais effacer un reglage personnel."""
    existing = {
        "reasoning_display": "expanded",
        "permission": {"read": {"*": "allow"}},
        "mcp": {"autre-serveur": {"type": "local", "command": ["x"]}},
    }
    merged = detect_kilo.deep_merge(existing, {"mcp": {"lab": {"type": "local"}}})
    assert merged["reasoning_display"] == "expanded"
    assert set(merged["mcp"]) == {"autre-serveur", "lab"}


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
    assert merged["permission"]["task"]["vision"] == "deny"
    assert merged["permission"]["bash"]["python -c *"] == "deny"
    ext = merged["permission"]["external_directory"]
    assert ext["*"] == "deny"
    assert ext["D:\\\\data\\\\*"] == "allow"
    assert list(ext).index("*") < list(ext).index("D:\\\\data\\\\*")


def test_merge_moves_the_seat_off_code_and_reserved_plan(built: dict):
    """Kilo ouvre sur code et reecrit la cle plan. L'ancien siege chef
    cede a eliza. Une autre valeur de default_agent reste."""
    existing = {
        "default_agent": "code",
        "agent": {
            "plan": {
                "description": "Chef d'affaire",
                "prompt": "ancien",
                "permission": {"bash": {"*": "deny"}},
            }
        },
    }
    merged = detect_kilo.deep_merge(
        existing,
        {"default_agent": built["default_agent"], "agent": built["agent"]},
    )
    assert merged["default_agent"] == "eliza"
    assert merged["agent"]["plan"] == {"disable": True}
    assert merged["agent"]["eliza"]["options"]["displayName"] == "Eliza"
    assert merged["agent"]["chef"]["options"]["displayName"] == "Chef"
    kept = detect_kilo.deep_merge(
        {"default_agent": "ask"},
        {"default_agent": built["default_agent"]},
    )
    assert kept["default_agent"] == "ask"
    renamed = detect_kilo.deep_merge(
        {"default_agent": "plan"},
        {"default_agent": built["default_agent"]},
    )
    assert renamed["default_agent"] == "eliza"
    from_chef = detect_kilo.deep_merge(
        {"default_agent": "chef"},
        {"default_agent": built["default_agent"]},
    )
    assert from_chef["default_agent"] == "eliza"


def test_apply_writes_browser_automation_warning(tmp_path, built):
    """L'avertissement Web Tools survit a json.dumps : ce n'est pas une cle."""
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    text = (tmp_path / "kilo.jsonc").read_text(encoding="utf-8")
    assert "kilo-code.new.browserAutomation.enabled" in text
    assert "FALSE obligatoire" in text
    assert "pilotés par LAB_WEB" in text
    parsed = _load_jsonc(tmp_path / "kilo.jsonc")
    assert parsed["default_agent"] == "eliza"


def test_apply_replaces_stale_plan_agent(tmp_path, built):
    """L'ancien agent plan deja ecrit dans kilo.jsonc doit devenir le stub."""
    existing = {
        "default_agent": "code",
        "agent": {"plan": {"prompt": "ancien", "description": "Chef"}},
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    assert written["default_agent"] == "eliza"
    assert written["agent"]["plan"] == {"disable": True}
    assert written["agent"]["eliza"]["options"]["displayName"] == "Eliza"
    assert written["agent"]["chef"]["options"]["displayName"] == "Chef"


def _c0_env_neutral(monkeypatch):
    monkeypatch.setattr(
        detect_kilo,
        "env_value",
        lambda n, f: os.environ.get(n, "").strip() or f,
    )
    for var in (
        "LAB_MODEL_CONTEXT",
        "LAB_MODEL_OUTPUT",
        "LAB_COMPACTION_MODEL",
        "KILO_DISABLE_AUTOCOMPACT",
        "LAB_ALBERT_URL",
        "LAB_GATEWAY_URL",
    ):
        monkeypatch.delenv(var, raising=False)


def _c0_existing() -> dict:
    return {
        "provider": {
            "albert": {
                "name": "Albert API",
                "options": {"baseURL": "https://albert.example/v1"},
                "models": {
                    "deepseek-v4-flash": {
                        "name": "DS",
                        "limit": {"context": 131072, "output": 16384},
                    }
                },
            },
            "sidonie": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "http://sidonie.example/v1"},
                "models": {
                    "GLM-5.3-Flash": {"name": "GLM"},
                    "Qwen3.6-35B-A3B": {"name": "Qwen"},
                },
            },
            "catalogue": {"models": {"x": {"name": "X"}}},
        }
    }


def _c0_apply(tmp_path, existing):
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    config, _ = detect_kilo.build_config()
    code = detect_kilo.apply_v7(config, tmp_path, force=False)
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    return code, written


def test_base_declares_auto_compaction_only(built: dict):
    assert built["compaction"] == {"auto": True}
    schema = json.loads(
        (HOME / "config" / "kilo.schema.json").read_text(encoding="utf-8")
    )
    props = schema["$defs"]["Config"]["properties"]["compaction"]["properties"]
    for key in built["compaction"]:
        assert key in props


def test_context_limit_fills_custom_model_without_limit(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "sidonie/GLM-5.3-Flash=200000")
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    glm = written["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]
    assert glm["limit"] == {"context": 200000, "output": 0}
    assert type(glm["limit"]["context"]) is int
    assert glm["name"] == "GLM"
    assert "limit" not in written["provider"]["sidonie"]["models"]["Qwen3.6-35B-A3B"]


def test_context_limit_keeps_existing_limit(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv(
        "LAB_MODEL_CONTEXT",
        "albert/deepseek-v4-flash=132000;sidonie/GLM-5.3-Flash=200000",
    )
    monkeypatch.setenv("LAB_MODEL_OUTPUT", "albert/deepseek-v4-flash=8192")
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    ds = written["provider"]["albert"]["models"]["deepseek-v4-flash"]["limit"]
    assert ds == {"context": 131072, "output": 16384}
    glm = written["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]["limit"]
    assert glm == {"context": 200000, "output": 0}
    out = capsys.readouterr().out
    inchange = [line for line in out.splitlines() if "albert/deepseek-v4-flash" in line and "inchange" in line]
    assert len(inchange) == 1
    assert any("LAB_MODEL_OUTPUT ignore" in line for line in out.splitlines())


def test_context_limit_never_creates_models(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "sidonie/inconnu=1000;fantome/x=1000")
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    assert "inconnu" not in written["provider"].get("sidonie", {}).get("models", {})
    assert "fantome" not in written["provider"]
    assert "absent du catalogue" in capsys.readouterr().out


def test_context_limit_skips_catalog_provider(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "catalogue/x=1000")
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    assert "limit" not in written["provider"]["catalogue"]["models"]["x"]
    assert "provider du catalogue Kilo" in capsys.readouterr().out


def test_context_limit_bad_entries_are_skipped(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv(
        "LAB_MODEL_CONTEXT",
        "sidonie/GLM-5.3-Flash=abc;sidonie/GLM-5.3-Flash=-5;"
        "sidonie/GLM-5.3-Flash=0;sidonie/GLM-5.3-Flash=1e5;sans-egal;=12;sidonie/=5",
    )
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    assert "limit" not in written["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]
    out = capsys.readouterr().out
    ignored = [line for line in out.splitlines() if "entree ignoree" in line]
    assert len(ignored) == 7


def test_context_limit_strips_quotes(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv(
        "LAB_MODEL_CONTEXT", '"sidonie/GLM-5.3-Flash=\'200000\'"'
    )
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    lim = written["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]["limit"]
    assert lim == {"context": 200000, "output": 0}
    assert type(lim["context"]) is int


def test_model_output_from_env(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "sidonie/GLM-5.3-Flash=200000")
    monkeypatch.setenv(
        "LAB_MODEL_OUTPUT",
        "sidonie/GLM-5.3-Flash=8192;sidonie/Qwen3.6-35B-A3B=4096",
    )
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    glm = written["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]["limit"]
    assert glm == {"context": 200000, "output": 8192}
    assert "limit" not in written["provider"]["sidonie"]["models"]["Qwen3.6-35B-A3B"]
    assert "LAB_MODEL_OUTPUT ignore" in capsys.readouterr().out


def test_context_limits_empty_writes_nothing(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    existing = _c0_existing()
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    for pname, block in existing["provider"].items():
        for mid, entry in block["models"].items():
            written_entry = written["provider"][pname]["models"][mid]
            if "limit" in entry:
                assert written_entry["limit"] == entry["limit"]
            else:
                assert "limit" not in written_entry
    config, _ = detect_kilo.build_config()
    for model in config["provider"]["sidonie"]["models"].values():
        assert "limit" not in model


def test_repair_does_not_inject_compaction_without_stub():
    merged = {"small_model": "sidonie/f", "agent": {"eliza": {}}}
    detect_kilo.repair_system_agents(merged)
    assert "compaction" not in merged["agent"]


def test_compaction_model_env(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    existing = _c0_existing()
    existing["agent"] = {"compaction": {"model": "sidonie/GLM-5.3-Flash"}}
    monkeypatch.setenv("LAB_COMPACTION_MODEL", "session")
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert "compaction" not in written["agent"]

    existing2 = _c0_existing()
    existing2["agent"] = {"compaction": {"model": "sidonie/GLM-5.3-Flash"}}
    monkeypatch.setenv("LAB_COMPACTION_MODEL", "sidonie/Qwen3.6-35B-A3B")
    code, written = _c0_apply(tmp_path, existing2)
    assert code == 0
    assert written["agent"]["compaction"] == {"model": "sidonie/Qwen3.6-35B-A3B"}

    existing3 = _c0_existing()
    existing3["agent"] = {"compaction": {"model": "sidonie/GLM-5.3-Flash"}}
    monkeypatch.setenv("LAB_COMPACTION_MODEL", "albert/inconnu")
    code, written = _c0_apply(tmp_path, existing3)
    assert code == 0
    # Modele inchange. GLM recoit variant none (politique d'effort), pas un
    # changement de LAB_COMPACTION_MODEL.
    kept = written["agent"]["compaction"]
    assert kept["model"] == "sidonie/GLM-5.3-Flash"
    assert kept["variant"] == "none"
    assert "absent du catalogue" in capsys.readouterr().out

    existing4 = _c0_existing()
    existing4["agent"] = {"compaction": {"model": "sidonie/GLM-5.3-Flash"}}
    monkeypatch.delenv("LAB_COMPACTION_MODEL", raising=False)
    code, written = _c0_apply(tmp_path, existing4)
    kept = written["agent"]["compaction"]
    assert kept["model"] == "sidonie/GLM-5.3-Flash"
    assert kept["variant"] == "none"

    existing5 = _c0_existing()
    code, written = _c0_apply(tmp_path, existing5)
    assert "compaction" not in written.get("agent", {})


def test_context_report(monkeypatch):
    _c0_env_neutral(monkeypatch)
    merged = _c0_existing()
    merged["small_model"] = "sidonie/GLM-5.3-Flash"
    merged["compaction"] = {"auto": False}
    monkeypatch.setenv("KILO_DISABLE_AUTOCOMPACT", "1")
    lines = detect_kilo.context_report(merged)
    text = "\n".join(lines)
    assert "sidonie/GLM-5.3-Flash" in text and "utilise" in text
    assert "sidonie/Qwen3.6-35B-A3B" in text
    assert "albert/deepseek-v4-flash" not in text
    assert "catalogue/x" not in text
    assert any("auto" in line and "false" in line for line in lines)
    assert any("KILO_DISABLE_AUTOCOMPACT" in line for line in lines)
    assert any("modele de resume" in line and "modele de la session" in line for line in lines)


def test_apply_keeps_deny_first(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "sidonie/GLM-5.3-Flash=200000")
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    for name in ("eliza", "chef", "deliver", "qa", "ingest"):
        perm = written["agent"][name]["permission"]
        edit = perm["edit"]
        assert isinstance(edit, dict)
        assert list(edit.keys())[0] == "*"
        assert edit["*"] == "deny"
        for block_name in ("bash", "task"):
            block = perm.get(block_name)
            if isinstance(block, dict):
                assert block.get("*") == "deny"


def test_context_limit_non_dict_limit_blocks_apply(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "sidonie/GLM-5.3-Flash=200000")
    existing = _c0_existing()
    existing["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]["limit"] = [1]
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    config, _ = detect_kilo.build_config()
    assert detect_kilo.apply_v7(config, tmp_path, force=False) == 1


def test_merged_with_limits_validates(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "sidonie/GLM-5.3-Flash=200000")
    code, written = _c0_apply(tmp_path, _c0_existing())
    assert code == 0
    blocking, _ = detect_kilo.validate(written, unknown="tolerate")
    assert blocking == []


def test_built_deepseek_agents_default_to_variant_none(built: dict):
    for name in ("eliza", "chef", "ingest", "deliver", "qa", "lint"):
        assert built["agent"][name]["variant"] == "none"
    assert "variant" not in built["agent"]["vision"]
    assert built["provider"]["albert"]["models"]["deepseek-v4-flash"]["reasoning"] is True


def test_apply_enables_sidonie_deepseek_reasoning_and_effort_none(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    existing = _c0_existing()
    existing["provider"]["sidonie"]["models"]["DeepSeek-V4-Flash"] = {
        "name": "DeepSeek-V4-Flash",
        "reasoning": False,
    }
    existing["provider"]["sidonie"]["models"]["GLM-5.3-Flash"]["reasoning"] = True
    existing["subagent_model"] = "albert/deepseek-v4-flash"
    existing["subagent_variant"] = "low"
    existing["subagent_variant_overrides"] = {
        "albert/gemma-4-31b-it": "low",
        "albert/deepseek-v4-flash": "low",
        "sidonie/GLM-5.3-Flash": "medium",
    }
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    sidonie_ds = written["provider"]["sidonie"]["models"]["DeepSeek-V4-Flash"]
    assert sidonie_ds["reasoning"] is True
    assert written["agent"]["eliza"]["variant"] == "none"
    assert written["subagent_variant"] == "none"
    overrides = written["subagent_variant_overrides"]
    assert overrides["albert/deepseek-v4-flash"] == "none"
    assert overrides["sidonie/GLM-5.3-Flash"] == "none"
    assert overrides["sidonie/DeepSeek-V4-Flash"] == "none"
    assert overrides["albert/gemma-4-31b-it"] == "low"


def test_apply_installs_versioning_plugin(tmp_path, built):
    """--apply pose le plugin de versionnage dans <racine Kilo>/plugin/."""
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    for name in ("lab-versions.ts", "lab-draft-guard.mjs", "lab-store.mjs"):
        source = detect_kilo.PLUGINS_DIR / name
        dest = tmp_path / "plugin" / name
        assert dest.read_bytes() == source.read_bytes()
    assert detect_kilo.install_plugins(tmp_path) == []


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
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    assert written["indexing"] == existing["indexing"]
    assert written["subagent_model"] == existing["subagent_model"]
    assert written["subagent_variant"] == existing["subagent_variant"]
    assert written["experimental"]["agent_manager_tool"] is True
    assert written["experimental"]["codebase_search"] is True
    assert "lab" in written["mcp"]
    assert "autre-serveur" in written["mcp"]
    backups = list(tmp_path.glob("kilo.jsonc.bak-*"))
    assert len(backups) == 1


def test_apply_retires_legacy_mcp_server(tmp_path, built):
    """Renommage agent-lab-doc -> lab : --apply ne doit pas laisser les deux serveurs."""
    existing = {
        "mcp": {
            detect_kilo.MCP_SERVER_LEGACY: {
                "type": "local",
                "command": ["old"],
            },
            "autre-serveur": {"type": "local", "command": ["echo"]},
        },
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    assert detect_kilo.MCP_SERVER in written["mcp"]
    assert detect_kilo.MCP_SERVER_LEGACY not in written["mcp"]
    assert "autre-serveur" in written["mcp"]


def test_apply_repairs_user_command_missing_template(tmp_path, built):
    """Un raccourci perso avec seulement `model` ne doit plus bloquer --apply.
    `/vision` n'est plus cet exemple : le harnais l'ecrase (voir le test voisin)."""
    existing = {
        "command": {"raccourci": {"model": "sidonie/autre-modele"}},
        "mcp": {"autre-serveur": {"type": "local", "command": ["echo"]}},
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    merged_raw = detect_kilo.deep_merge(existing, built)
    blocking_before, _ = detect_kilo.validate(merged_raw, unknown="tolerate")
    assert any("command/raccourci" in item and "template" in item for item in blocking_before)
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    shortcut = written["command"]["raccourci"]
    assert shortcut["model"] == "sidonie/autre-modele"
    assert shortcut["template"] == "$ARGUMENTS"
    assert written["command"]["vision"]["agent"] == "vision"
    assert "stage-image" in written["command"]
    assert "render-pages" in written["command"]
    assert "autre-serveur" in written["mcp"]


def test_apply_overwrites_orphan_vision_command(tmp_path, monkeypatch):
    """L'ancienne `/vision` {model} seul est remplacee par agent: vision.
    Gemma Albert survit via MODEL_VISION, pas via la cle model de la commande."""
    monkeypatch.setenv("MODEL_VISION", "albert/gemma-4-31b-it")
    config, todo = detect_kilo.build_config()
    assert "MODEL_VISION" not in todo
    assert config["agent"]["vision"]["model"] == "albert/gemma-4-31b-it"
    existing = {
        "command": {"vision": {"model": "albert/gemma-4-31b-it"}},
        "provider": {
            "albert": {
                "name": "Albert API",
                "models": {"gemma-4-31b-it": {"name": "Gemma"}},
            }
        },
        "mcp": {"autre-serveur": {"type": "local", "command": ["echo"]}},
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(config, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    vision = written["command"]["vision"]
    assert vision["agent"] == "vision"
    assert vision["template"].strip()
    assert vision.get("subtask") is not True
    assert "model" not in vision
    assert written["agent"]["vision"]["model"] == "albert/gemma-4-31b-it"
    assert written["provider"]["albert"]["models"]["gemma-4-31b-it"]["name"] == "Gemma"
    assert written["agent"]["plan"] == {"disable": True}
    assert written["agent"]["eliza"]["permission"]["task"]["vision"] == "deny"
    assert written["agent"]["chef"]["permission"]["task"]["vision"] == "deny"
    assert written["agent"]["eliza"]["options"]["displayName"] == "Eliza"
    assert written["agent"]["chef"]["options"]["displayName"] == "Chef"
    assert "autre-serveur" in written["mcp"]


def test_model_vision_bare_id_is_prefixed_sidonie(monkeypatch):
    """Depuis 23079f6 aucun agent n'utilise {{MODEL_VISION}} ; le mecanisme reste
    et doit garder son prefixe."""
    agents = {
        "vision": {"model": "sidonie/{{MODEL_VISION}}"},
        "ingest": {"model": "sidonie/{{MODEL_FLASH}}"},
    }
    subs = {
        "{{MODEL_VISION}}": "qwen-vl",
        "{{MODEL_FLASH}}": "flash-x",
    }
    rendered = detect_kilo.render_agents(agents, subs)
    assert rendered["vision"]["model"] == "sidonie/qwen-vl"
    assert rendered["ingest"]["model"] == "sidonie/flash-x"
    subs_qual = {"{{MODEL_VISION}}": "albert/gemma-4-31b-it", "{{MODEL_FLASH}}": "flash-x"}
    rendered_qual = detect_kilo.render_agents(agents, subs_qual)
    assert rendered_qual["vision"]["model"] == "albert/gemma-4-31b-it"
    assert not rendered_qual["vision"]["model"].startswith("sidonie/albert/")
    monkeypatch.setenv("MODEL_VISION", "qwen-vl")
    _, todo = detect_kilo.build_config()
    assert "MODEL_VISION" not in todo


def test_model_vision_does_not_override_frontmatter(monkeypatch):
    """Garde-fou : MODEL_VISION ne remplace pas le frontmatter des agents (23079f6)."""
    monkeypatch.setenv("MODEL_VISION", "qwen-vl")
    config, _ = detect_kilo.build_config()
    assert config["agent"]["vision"]["model"] == "albert/gemma-4-31b-it"
    assert config["agent"]["ingest"]["model"] == "albert/deepseek-v4-flash"


def test_missing_model_vision_is_a_todo(monkeypatch):
    """Le todo ne doit pas dependre d'un .env deja rempli."""
    real = detect_kilo.env_value

    def fake(name, fallback):
        if name == "MODEL_VISION":
            return fallback
        return real(name, fallback)

    monkeypatch.setattr(detect_kilo, "env_value", fake)
    _, todo = detect_kilo.build_config()
    assert "MODEL_VISION" in todo


def test_vision_skill_delegates_instead_of_seeing():
    text = (HOME / "skills" / "vision" / "SKILL.md").read_text(encoding="utf-8")
    assert "name: vision" in text
    front = text.split("---", 2)[1]
    for phrase in (
        "décris cette image",
        "vision",
        "Gemma",
        "case-intake",
        "doc-read",
    ):
        assert phrase in text, phrase
    assert "load the vision skill" not in text
    assert "I need vision" not in text
    assert "albert/" not in front
    body = text.split("---", 2)[-1]
    assert "task" in body
    assert "`vision`" in body
    assert "general" in body
    assert "doc_render_pages" in body
    assert "doc_stage_image" in body
    assert "kind=original" not in body
    assert "kind=excerpt" not in body
    assert "case-intake" in body
    assert "/vision" in body
    assert "Copy-Item" in body
    assert "As-tu la vision" in body
    assert "deepseek" in body
    assert "seulement sans vision" in body
    assert "albert/gemma-4-31b-it" in body
    assert "résumé du chat" in body
    assert "doc_describe_image" in body
    assert "Interdit : `task`" in body
    assert "orienter le regard" in body
    assert "Liaisons" in body
    assert "aucune" in body
    assert "La grille de regard est déjà dans l'outil" in body


def test_vision_agent_describes_without_writing(built: dict):
    agent = built["agent"]["vision"]
    assert agent["mode"] == "all"
    assert "/" in agent["model"]
    assert agent["permission"]["task"] == "deny"
    assert agent["permission"]["bash"] == {"*": "deny"}
    assert agent["permission"]["edit"] == {"*": "deny"}
    read = agent["permission"]["read"]
    assert read["sources/**/*.pdf"] == "deny"
    assert read["*"] == "allow"
    assert "n'inventes" in agent["prompt"] or "n'invente" in agent["prompt"]
    assert "Sujet" in agent["prompt"]
    assert "Liaisons" in agent["prompt"]
    assert "Zone" in agent["prompt"]
    assert "où regarder" in agent["prompt"]
    assert "vocabulaire du brief" in agent["prompt"]
    assert built["permission"]["task"]["vision"] == "deny"


def test_reprise_file_is_writable_by_chef_and_deliver(built: dict):
    eliza_edit = built["agent"]["eliza"]["permission"]["edit"]
    chef_edit = built["agent"]["chef"]["permission"]["edit"]
    deliver_edit = _agent_edit_permission("deliver")
    ingest_edit = _agent_edit_permission("ingest")
    qa_edit = _agent_edit_permission("qa")
    paths = (
        "output/reprise/note.md",
        "Users/x/affaire/output/reprise/note.md",
    )
    for path in paths:
        for edit in (eliza_edit, chef_edit):
            assert last_edit(path, edit) == "allow"
            assert last_edit(path.replace("/", "\\"), edit) == "allow"
        assert last_edit(path, deliver_edit) == "allow"
        assert last_edit(path.replace("/", "\\"), deliver_edit) == "allow"
        assert last_edit(path, ingest_edit) == "deny"
        assert last_edit(path, qa_edit) == "deny"


REPRISE_RULE_MARKERS = (
    "une section vaut un titre `## `",
    "Au plus trois `## `",
    "output/reprise/",
    "`/reprendre` ou un nouveau message",
)


COMPACTION_RULE_MARKERS = (
    "Old tool result content cleared",
    "Avant toute lecture longue",
    "Après un résumé de compaction",
    "sans choisir",
)


def test_prompts_carry_the_compaction_rule():
    for rel in (
        "agents/chef.md",
        "agents/eliza.md",
        "agents/deliver.md",
        "skills/doc-write/SKILL.md",
    ):
        text = " ".join((HOME / rel).read_text(encoding="utf-8").split())
        for marker in COMPACTION_RULE_MARKERS:
            assert marker in text, f"{rel} manque {marker}"


def test_prompts_carry_the_reprise_rules():
    for rel in (
        "agents/eliza.md",
        "agents/chef.md",
        "agents/deliver.md",
        "skills/doc-write/SKILL.md",
    ):
        text = " ".join((HOME / rel).read_text(encoding="utf-8").split())
        for marker in REPRISE_RULE_MARKERS:
            assert marker in text, f"{rel} manque {marker}"
    deliver = (HOME / "agents/deliver.md").read_text(encoding="utf-8")
    chef = (HOME / "agents/chef.md").read_text(encoding="utf-8")
    eliza = (HOME / "agents/eliza.md").read_text(encoding="utf-8")
    assert "Reprise : voir" not in deliver
    assert "Reprise : voir" not in chef
    assert "Reprise : voir" not in eliza
    skill_front = (HOME / "skills/doc-write/SKILL.md").read_text(encoding="utf-8")
    assert "brouillon long" in skill_front
    assert "output/reprise/" in skill_front.split("---", 2)[1]


def test_prompts_carry_the_notes_articulation():
    for rel in ("agents/eliza.md", "agents/chef.md", "agents/deliver.md"):
        text = (HOME / rel).read_text(encoding="utf-8")
        assert "ne se recopient pas" in text
        assert "Promotion" in text
        assert "verifier:" in text
    deliver = (HOME / "agents/deliver.md").read_text(encoding="utf-8")
    assert "À AJOUTER DANS NOTES.md" in deliver
    for rel in ("agents/eliza.md", "agents/chef.md"):
        text = (HOME / rel).read_text(encoding="utf-8")
        flat = " ".join(text.split())
        assert "terminé." in text
        assert 'files="<nom>"' in text
        assert "Pas de `case_init`, pas de `doc_inventory`" in flat
        assert "Une phrase déjà citée dans le brouillon n'est pas recopiée." in flat
        assert "tu n'y réécris pas l'inventaire" in flat
    assert 'files="<nom>"' not in deliver
    assert "Une phrase déjà citée dans le brouillon n'est pas recopiée." in " ".join(deliver.split())
    grok = " ".join((HOME / "agents/grok.md").read_text(encoding="utf-8").split())
    assert "Pas de `case_init`, pas de `doc_inventory`" in grok
    skill = " ".join((HOME / "skills/doc-write/SKILL.md").read_text(encoding="utf-8").split())
    assert "Une phrase déjà citée dans le brouillon n'est pas recopiée." in skill


def test_reprise_format_in_doc_write():
    skill = (HOME / "skills/doc-write/SKILL.md").read_text(encoding="utf-8")
    assert "Statut : en cours" in skill
    assert "Prochaine étape :" in skill
    assert "Renvois NOTES.md :" in skill
    assert "Aucune ligne de la reprise ne commence par" in skill


def test_deliver_and_reprendre_command_templates(built: dict):
    deliver_tpl = built["command"]["deliver"]["template"]
    assert "output/reprise/" in deliver_tpl
    assert "ARRETE-TOI" in deliver_tpl
    reprendre_tpl = built["command"]["reprendre"]["template"]
    assert "ARRETE-TOI" in reprendre_tpl
    assert "Prochaine etape" in reprendre_tpl or "Prochaine étape" in reprendre_tpl
    assert "pas de case_init, pas de doc_inventory" in reprendre_tpl
    assert "tout fait ancre" not in reprendre_tpl
    assert "phrase deja citee dans le brouillon" in reprendre_tpl


def test_deliver_template_single_agent_includes_reprise(monkeypatch):
    monkeypatch.setenv("LAB_SINGLE_AGENT", "1")
    cfg, _ = detect_kilo.build_config()
    tpl = cfg["command"]["deliver"]["template"]
    assert "output/reprise/" in tpl
    assert "ARRETE-TOI" in tpl


def test_reprendre_command(built: dict):
    cmd = built["command"]["reprendre"]
    assert "agent" not in cmd
    assert "model" not in cmd
    tpl = cmd["template"]
    assert "case_digest" in tpl
    assert 'kind="reprise"' in tpl
    assert "CHOIX : question" in tpl
    assert "CHOIX : unique" in tpl
    assert "NOTES.md" in tpl
    assert "output/reprise/" in tpl
    assert "$ARGUMENTS" in tpl
    assert "check_citations" not in tpl
    assert "doc_write_" not in tpl
    assert "output/REPRISE.md" not in tpl
    assert cmd.get("subtask") is not True


def test_reprendre_never_chooses(built: dict):
    tpl = built["command"]["reprendre"]["template"]
    assert "ne choisis jamais" in tpl
    low = tpl.lower()
    seg = low.split("choix : question", 1)[1].split("choix : aucune", 1)[0]
    assert "ne choisis jamais" in seg and "arrete-toi" in seg


def test_reprendre_reading_order(built: dict):
    tpl = built["command"]["reprendre"]["template"]
    assert tpl.index("NOTES.md") < tpl.index("output/reprise/")
    assert tpl.index("output/reprise/") < tpl.index("livrable")


def test_qa_refuses_reprise(built: dict):
    tpl = built["command"]["qa"]["template"]
    assert "output/reprise/" in tpl
    assert "pas un livrable" in tpl


def test_qa_prompts_refuse_reprise():
    for rel in ("agents/qa.md", "skills/lab-qa/SKILL.md"):
        text = (HOME / rel).read_text(encoding="utf-8")
        assert "output/reprise/" in text
        assert "pas un livrable" in text


def test_docs_describe_reprise_per_note():
    usage = (HOME / "docs/usage.md").read_text(encoding="utf-8")
    assert "output/reprise/" in usage
    assert "/reprendre liste" in usage
    assert "kilo -s" in usage
    assert "NOTES.md" in usage


@pytest.mark.parametrize("lab_single", ("1", "0"))
def test_ingest_template_ends_with_the_digest(lab_single: str, monkeypatch):
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    cfg, _ = detect_kilo.build_config()
    tpl = cfg["command"]["ingest"]["template"]
    assert "case_digest" in tpl
    assert "kind=" in tpl and "suggest" in tpl
    assert "$ARGUMENTS" in tpl
    assert "sans la commenter" not in tpl
    assert "explique en francais clair" in tpl
    assert "Zero piste n'est pas un echec" in tpl
    if lab_single == "1":
        assert tpl.startswith("Delegue via task a l'agent ingest")
        assert tpl.index("case_digest") > tpl.index("Ensuite :")
    else:
        assert tpl.startswith("Utilise la skill doc-read")
    for rel in (
        "agents/ingest.md",
        "agents/qa.md",
        "agents/deliver.md",
        "skills/case-intake/SKILL.md",
    ):
        assert "case_digest" not in (HOME / rel).read_text(encoding="utf-8")
    assert cfg["command"]["ingest"].get("subtask") is not True


def test_usage_documents_msg_and_eml():
    text = (HOME / "docs" / "usage.md").read_text(encoding="utf-8")
    assert ".msg" in text and ".eml" in text and "/mail" in text


def test_usage_documents_fts_req77_trailing_dot():
    text = (HOME / "docs" / "usage.md").read_text(encoding="utf-8")
    assert "REQ-77." in text
    assert "req-77." in text


def test_tableau_command(built: dict):
    cmd = built["command"]["tableau"]
    assert cmd["agent"] == "eliza"
    tpl = cmd["template"]
    assert "case_digest" in tpl and "tableau" in tpl
    assert cmd.get("subtask") is not True


def test_case_digest_suggest_runs_suggest_script():
    import ast

    tree = ast.parse((HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "case_digest":
            body = ast.get_source_segment(
                (HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"), node
            ) or ""
            assert "suggest.py" in body
            return
    raise AssertionError("case_digest introuvable")


def _mcp_tool_functions() -> dict:
    import ast

    tree = ast.parse((HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"))
    tools: dict = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                if dec.func.attr == "tool":
                    desc = ""
                    for kw in dec.keywords:
                        if kw.arg == "description" and isinstance(kw.value, ast.Constant):
                            desc = str(kw.value.value)
                    tools[node.name] = (node, desc)
    return tools


def test_case_digest_tool_is_declared():
    tools = _mcp_tool_functions()
    assert "case_digest" in tools
    node, desc = tools["case_digest"]
    assert desc == (
        "Pistes (suggest), tableau de bord (tableau, écrit TABLEAU.md à la racine du projet) "
        "ou reprises de brouillon (reprise : liste, choix, vérification)."
    )
    args = [a.arg for a in node.args.args]
    assert args[:3] == ["kind", "files", "case_dir"]
    assert "lecture seule" not in desc.casefold()
    assert all(tools[name][1] for name in tools)


def test_tool_count_is_documented():
    tools = _mcp_tool_functions()
    count = len(tools)
    assert count == 30
    paths = (
        HOME / "README.md",
        HOME / "docs/install.md",
        HOME / "docs/ACCEPTANCE.md",
        HOME / "docs/depannage.md",
        HOME / "docs/usage.md",
        HOME / "docs/maintainer.md",
        HOME / "acceptance.ps1",
        HOME / "install.ps1",
    )
    for path in paths:
        assert "30 tools" in path.read_text(encoding="utf-8"), path
    harness = (HOME / "docs/harness.md").read_text(encoding="utf-8")
    assert "Trente tools" in harness
    assert "Dix-sept tools documentaires" not in harness
    for path in paths + (HOME / "docs/harness.md",):
        text = path.read_text(encoding="utf-8")
        assert "29 tools" not in text, path
        assert "28 tools" not in text, path
        assert "27 tools" not in text, path
        assert "25 tools" not in text, path
        assert "Vingt-neuf" not in text, path
        assert "Vingt-huit" not in text, path
        assert "Vingt-sept" not in text, path


def test_doctor_and_smoke_expect_case_digest():
    doctor = (HOME / "doctor.py").read_text(encoding="utf-8")
    smoke = (HOME / "tests/mcp_smoke.py").read_text(encoding="utf-8")
    assert '"case_digest"' in doctor
    assert '"case_digest"' in smoke


def test_case_digest_rejects_unknown_kind():
    import ast

    tree = ast.parse((HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "case_digest":
            body = ast.get_source_segment(
                (HOME / "mcp" / "agent_lab_doc.py").read_text(encoding="utf-8"), node
            ) or ""
            assert "Argument invalide" in body
            return
    raise AssertionError("case_digest introuvable")


def test_apply_still_rejects_broken_patch(tmp_path, built):
    """Une vraie faute de forme dans NOTRE patch (pas une cle inconnue)
    doit toujours empecher l'ecriture."""
    (tmp_path / "kilo.jsonc").write_text("{}\n", encoding="utf-8")
    broken = copy.deepcopy(built)
    broken["mcp"]["lab"]["command"] = "pas-un-tableau"
    assert detect_kilo.apply_v7(broken, tmp_path, force=False) == 1
    assert json.loads((tmp_path / "kilo.jsonc").read_text(encoding="utf-8")) == {}


def test_agents_use_albert_as_written_in_frontmatter(built: dict):
    """Garde-fou : les modeles agents restent ceux de agents/*.md (23079f6)."""
    text_agents = ("chef", "eliza", "qa", "deliver", "ingest", "lint")
    for name in text_agents:
        assert built["agent"][name]["model"] == "albert/deepseek-v4-flash"
    assert built["agent"]["vision"]["model"] == "albert/gemma-4-31b-it"


def test_sidonie_stays_declared_and_enabled(built: dict):
    """Garde-fou : sidonie reste declare et dans enabled_providers."""
    assert "sidonie" in built["provider"]
    assert "sidonie" in built["enabled_providers"]
    sidonie_models = built["provider"]["sidonie"]["models"]
    subs = detect_kilo.substitutions()
    for env_key in ("{{MODEL_FLASH}}", "{{MODEL_QWEN}}", "{{MODEL_QWEN_THINK}}"):
        mid = subs[env_key]
        assert mid in sidonie_models, f"{mid} manquant dans le catalogue sidonie"


def test_albert_block_has_no_secret():
    raw = json.loads(detect_kilo.strip_jsonc((HOME / "config" / "kilo.base.jsonc").read_text()))
    assert raw["provider"]["albert"]["options"]["apiKey"] == "{env:ALBERT_API_KEY}"
    for prov in raw["provider"].values():
        key = prov.get("options", {}).get("apiKey", "")
        assert key.startswith("{{") or key.startswith("{env:"), key


def test_built_albert_key_stays_an_env_reference(built: dict):
    assert (
        built["provider"]["albert"]["options"]["apiKey"] == "{env:ALBERT_API_KEY}"
    )


def test_albert_base_declares_no_limit(built: dict):
    for mid, entry in built["provider"]["albert"]["models"].items():
        assert "limit" not in entry, f"albert/{mid} ne doit pas avoir limit dans la base"


def test_gemma_declares_image_input(built: dict):
    gemma = built["provider"]["albert"]["models"]["gemma-4-31b-it"]
    assert gemma["modalities"] == {
        "input": ["text", "image"],
        "output": ["text"],
    }


def test_albert_window_comes_from_lab_model_context(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_MODEL_CONTEXT", "albert/deepseek-v4-flash=131072")
    monkeypatch.setenv("LAB_MODEL_OUTPUT", "albert/deepseek-v4-flash=16384")
    existing = {
        "provider": {
            "sidonie": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "http://sidonie.example/v1"},
                "models": {"GLM-5.3-Flash": {"name": "GLM"}},
            }
        }
    }
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    ds = written["provider"]["albert"]["models"]["deepseek-v4-flash"]
    assert ds["limit"] == {"context": 131072, "output": 16384}


def test_merge_unions_enabled_providers():
    patch = {"enabled_providers": ["sidonie", "albert"]}
    assert detect_kilo.deep_merge({"enabled_providers": ["sidonie"]}, patch)[
        "enabled_providers"
    ] == ["sidonie", "albert"]
    assert detect_kilo.deep_merge({"enabled_providers": ["albert", "openai"]}, patch)[
        "enabled_providers"
    ] == ["albert", "openai", "sidonie"]
    assert detect_kilo.deep_merge({}, patch)["enabled_providers"] == [
        "sidonie",
        "albert",
    ]


def test_merge_keeps_user_disabled_providers():
    """Garde-fou : disabled_providers utilisateur survive au merge."""
    existing = {"disabled_providers": ["sidonie"]}
    merged = detect_kilo.deep_merge(
        existing,
        {"provider": {}, "enabled_providers": ["sidonie", "albert"]},
    )
    assert merged["disabled_providers"] == ["sidonie"]


def test_apply_replaces_albert_placeholder_url_from_env(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_ALBERT_URL", "https://albert.lab.example/v1")
    existing = _c0_existing()
    existing["provider"]["albert"]["options"]["baseURL"] = (
        detect_kilo.ALBERT_URL_FALLBACK
    )
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["albert"]["options"]["baseURL"]
        == "https://albert.lab.example/v1"
    )
    assert "albert baseURL pose depuis LAB_ALBERT_URL" in capsys.readouterr().out


def test_apply_replaces_kilo_marketplace_albert_url_from_env(
    tmp_path, monkeypatch, capsys
):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_ALBERT_URL", "https://albert.lab.example/v1")
    existing = _c0_existing()
    existing["provider"]["albert"]["options"]["baseURL"] = (
        detect_kilo.ALBERT_KILO_MARKETPLACE_URL
    )
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["albert"]["options"]["baseURL"]
        == "https://albert.lab.example/v1"
    )
    out = capsys.readouterr().out
    assert "defaut Kilo remplace par LAB_ALBERT_URL" in out
    assert detect_kilo.ALBERT_KILO_MARKETPLACE_URL in out


def test_apply_keeps_custom_albert_url_when_env_differs(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_ALBERT_URL", "https://albert.other.example/v1")
    existing = _c0_existing()
    existing["provider"]["albert"]["options"]["baseURL"] = (
        "https://albert.custom.example/v1"
    )
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["albert"]["options"]["baseURL"]
        == "https://albert.custom.example/v1"
    )
    out = capsys.readouterr().out
    assert "LAB_ALBERT_URL ignore" in out
    assert "https://albert.custom.example/v1" in out


def test_apply_does_not_blank_albert_url_when_env_empty(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    existing = _c0_existing()
    existing["provider"]["albert"]["options"]["baseURL"] = (
        "https://albert.custom.example/v1"
    )
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["albert"]["options"]["baseURL"]
        == "https://albert.custom.example/v1"
    )


def test_apply_replaces_sidonie_placeholder_url_from_env(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_GATEWAY_URL", "https://gateway.lab.example/v1")
    existing = _c0_existing()
    existing["provider"]["sidonie"]["options"]["baseURL"] = (
        detect_kilo.GATEWAY_URL_FALLBACK
    )
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["sidonie"]["options"]["baseURL"]
        == "https://gateway.lab.example/v1"
    )
    assert "sidonie baseURL pose depuis LAB_GATEWAY_URL" in capsys.readouterr().out


def test_apply_keeps_custom_sidonie_url_when_env_differs(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_GATEWAY_URL", "https://gateway.other.example/v1")
    existing = _c0_existing()
    existing["provider"]["sidonie"]["options"]["baseURL"] = (
        "https://gateway.custom.example/v1"
    )
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["sidonie"]["options"]["baseURL"]
        == "https://gateway.custom.example/v1"
    )
    assert "LAB_GATEWAY_URL ignore" in capsys.readouterr().out


def test_merge_keeps_user_albert_options_and_limits(built: dict):
    user_albert = {
        "options": {
            "baseURL": "https://albert.example/v1",
            "apiKey": "{env:ALBERT_API_KEY}",
        },
        "models": {
            "deepseek-v4-flash": {
                "limit": {"context": 131072, "output": 16384},
                "name": "DS",
            }
        },
    }
    merged = detect_kilo.deep_merge(
        {"provider": {"albert": user_albert}},
        {"provider": built["provider"]},
    )
    albert = merged["provider"]["albert"]
    assert albert["options"] == user_albert["options"]
    assert albert["models"]["deepseek-v4-flash"] == user_albert["models"][
        "deepseek-v4-flash"
    ]
    gemma = albert["models"]["gemma-4-31b-it"]
    assert gemma["modalities"]["input"] == ["text", "image"]


def test_merge_adds_modalities_to_user_gemma(built: dict):
    patch_gemma = built["provider"]["albert"]["models"]["gemma-4-31b-it"]
    user_only_name = {"name": "G"}
    merged = detect_kilo.merge_provider_catalog(
        {"albert": {"models": {"gemma-4-31b-it": user_only_name}}},
        {"albert": {"models": {"gemma-4-31b-it": patch_gemma}}},
    )
    entry = merged["albert"]["models"]["gemma-4-31b-it"]
    assert entry["name"] == "G"
    assert entry["modalities"] == patch_gemma["modalities"]
    user_text_only = {"modalities": {"input": ["text"]}}
    merged2 = detect_kilo.merge_provider_catalog(
        {"albert": {"models": {"gemma-4-31b-it": user_text_only}}},
        {"albert": {"models": {"gemma-4-31b-it": patch_gemma}}},
    )
    assert merged2["albert"]["models"]["gemma-4-31b-it"] == user_text_only


def test_apply_writes_both_providers_enabled(tmp_path, monkeypatch):
    _c0_env_neutral(monkeypatch)
    existing = _c0_existing()
    existing["enabled_providers"] = ["sidonie"]
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert written["enabled_providers"] == ["sidonie", "albert"]
    assert (
        written["provider"]["albert"]["options"]["baseURL"]
        == "https://albert.example/v1"
    )


def test_provider_report_flags_inactive_provider():
    merged = {
        "enabled_providers": ["sidonie"],
        "provider": {
            "sidonie": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "http://sidonie.example/v1"},
                "models": {"x": {"name": "X"}},
            },
            "albert": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": "https://albert.example/v1"},
                "models": {"deepseek-v4-flash": {"name": "DS"}},
            },
        },
        "model": "albert/deepseek-v4-flash",
        "small_model": "albert/deepseek-v4-flash",
        "agent": {"chef": {"model": "albert/deepseek-v4-flash"}},
    }
    lines = detect_kilo.provider_report(merged)
    assert any("ATTENTION" in line and "albert" in line and "enabled_providers" in line for line in lines)


def test_provider_report_flags_disabled_and_unknown():
    base = {
        "enabled_providers": ["sidonie", "albert"],
        "provider": {
            "albert": {
                "options": {"baseURL": "https://albert.example/v1"},
                "models": {"deepseek-v4-flash": {"name": "DS"}},
            },
        },
        "model": "albert/deepseek-v4-flash",
        "small_model": "albert/deepseek-v4-flash",
    }
    disabled = {**base, "disabled_providers": ["albert"], "agent": {"chef": {"model": "albert/deepseek-v4-flash"}}}
    lines_d = detect_kilo.provider_report(disabled)
    assert any("disabled_providers" in line for line in lines_d)
    ghost = {**base, "agent": {"chef": {"model": "fantome/x"}}}
    lines_g = detect_kilo.provider_report(ghost)
    assert any("non declare" in line for line in lines_g)
    unknown = {
        **base,
        "agent": {"chef": {"model": "albert/inconnu"}},
    }
    lines_u = detect_kilo.provider_report(unknown)
    assert any("absent du catalogue" in line for line in lines_u)


def test_provider_report_flags_vision_without_image():
    merged = {
        "enabled_providers": ["albert"],
        "provider": {
            "albert": {
                "options": {"baseURL": "https://albert.example/v1"},
                "models": {
                    "gemma-4-31b-it": {
                        "name": "G",
                        "modalities": {"input": ["text"], "output": ["text"]},
                    }
                },
            }
        },
        "model": "albert/deepseek-v4-flash",
        "small_model": "albert/deepseek-v4-flash",
        "agent": {"vision": {"model": "albert/gemma-4-31b-it"}},
    }
    lines = detect_kilo.provider_report(merged)
    assert any("ATTENTION" in line and "image" in line for line in lines)


def test_provider_report_flags_albert_without_options(tmp_path, monkeypatch, capsys):
    _c0_env_neutral(monkeypatch)
    monkeypatch.delenv("LAB_ALBERT_URL", raising=False)
    existing = {
        "provider": {
            "albert": {
                "name": "albert",
                "models": {"deepseek-v4-flash": {}},
            }
        }
    }
    code, written = _c0_apply(tmp_path, existing)
    assert code == 0
    assert (
        written["provider"]["albert"]["options"]["baseURL"]
        == "https://A-RENSEIGNER-albert/v1"
    )
    out = capsys.readouterr().out
    assert "ATTENTION" in out
    assert "albert" in out
    assert "baseURL" in out
    assert "A-RENSEIGNER" in out


def test_provider_report_ok_when_consistent(monkeypatch):
    monkeypatch.setenv("LAB_ALBERT_URL", "https://albert.example/v1")
    merged, _ = detect_kilo.build_config()
    lines = detect_kilo.provider_report(merged)
    assert not any("ATTENTION" in line for line in lines)


def test_canonical_paste_binding_adds_windows_keys():
    assert detect_kilo.canonical_paste_binding(None) == ",".join(
        detect_kilo.TUI_PASTE_KEYS
    )
    bound = detect_kilo.canonical_paste_binding("ctrl+v")
    assert "ctrl+shift+v" in bound
    assert "shift+insert" in bound
    assert bound.startswith("ctrl+v")


def test_canonical_paste_binding_keeps_extra_keys():
    bound = detect_kilo.canonical_paste_binding("ctrl+v,super+v")
    assert bound.split(",")[0] == "ctrl+v"
    assert "super+v" in bound.split(",")
    assert "ctrl+shift+v" in bound


def test_apply_installs_tui_paste_keybinds(tmp_path, built):
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    tui = json.loads((tmp_path / "tui.jsonc").read_text(encoding="utf-8"))
    paste = tui["keybinds"]["input_paste"]
    assert "ctrl+shift+v" in paste
    assert "shift+insert" in paste
    assert detect_kilo.install_tui(tmp_path) is None


def test_install_tui_preserves_other_keybinds(tmp_path):
    existing = {
        "keybinds": {
            "input_paste": "ctrl+v",
            "session_new": "<leader>n",
        },
        "attention": {"enabled": False},
    }
    (tmp_path / "tui.jsonc").write_text(
        json.dumps(existing, indent=2) + "\n", encoding="utf-8"
    )
    written = detect_kilo.install_tui(tmp_path)
    assert written == tmp_path / "tui.jsonc"
    data = json.loads(written.read_text(encoding="utf-8"))
    assert data["keybinds"]["session_new"] == "<leader>n"
    assert data["attention"] == {"enabled": False}
    assert "shift+insert" in data["keybinds"]["input_paste"]
    assert list(tmp_path.glob("tui.jsonc.bak-*"))


def _config_lab_web(monkeypatch, value: str) -> dict:
    monkeypatch.setenv("LAB_WEB", value)
    config, _ = detect_kilo.build_config()
    return config


def _web_tool_keys() -> list[str]:
    keys = ["webfetch", "websearch"]
    for tool in detect_kilo.SCIX_SERVER_TOOLS:
        keys.append(detect_kilo.mcp_tool_permission_key(detect_kilo.MCP_SCIX, tool))
    for tool in detect_kilo.PAPERS_ASK_TOOLS:
        keys.append(detect_kilo.mcp_tool_permission_key(detect_kilo.MCP_PAPERS, tool))
    return keys


def test_web_search_not_in_base_jsonc():
    raw = _load_jsonc(HOME / "config" / "kilo.base.jsonc")
    assert "web_search" not in raw


def test_web_tools_are_ask_never_allow(monkeypatch):
    config = _config_lab_web(monkeypatch, "1")
    perm = config["permission"]
    for key in _web_tool_keys():
        assert perm.get(key) == "ask", key
        assert perm.get(key) != "allow"
    assert perm.get("papers_download_scihub") == "deny"
    assert perm.get("papers_download_*") == "deny"


def test_lab_web_off_denies_web_tools(monkeypatch):
    monkeypatch.setenv("LAB_WEB", "0")
    config, _ = detect_kilo.build_config()
    perm = config["permission"]
    for key in _web_tool_keys():
        assert perm.get(key) == "deny", key
    assert config["web_search"] is False
    for name in detect_kilo.WEB_AGENTS_ASK:
        agent_perm = config["agent"][name]["permission"]
        assert agent_perm.get("webfetch") == "deny"
        assert agent_perm.get("scix_search") == "deny"


def test_lab_web_off_removes_mcp_servers(monkeypatch):
    config = _config_lab_web(monkeypatch, "0")
    assert detect_kilo.MCP_SCIX not in config["mcp"]
    assert detect_kilo.MCP_PAPERS not in config["mcp"]


def test_lab_web_on_adds_mcp_servers(monkeypatch):
    config = _config_lab_web(monkeypatch, "1")
    assert detect_kilo.MCP_SCIX in config["mcp"]
    assert detect_kilo.MCP_PAPERS in config["mcp"]
    assert config["web_search"] is True


def test_mcp_scix_uses_node_not_npx(monkeypatch):
    config = _config_lab_web(monkeypatch, "1")
    cmd = config["mcp"]["scix"]["command"]
    assert "npx" not in cmd
    assert str(cmd[1]).endswith("launch_scix.py")
    script = (HOME / "scripts" / "launch_scix.py").read_text(encoding="utf-8")
    assert "subprocess.Popen" in script
    assert "os.execv(" not in script
    assert "npx" not in script
    assert "scix-mcp" in script and "index.js" in script


def test_substitutions_python_web_resolves_venv_web(tmp_path, monkeypatch):
    fake_home = tmp_path / "agent-lab-home"
    fake_home.mkdir()
    if os.name == "nt":
        web_py = fake_home / ".venv-web" / "Scripts" / "python.exe"
    else:
        web_py = fake_home / ".venv-web" / "bin" / "python"
    web_py.parent.mkdir(parents=True, exist_ok=True)
    web_py.write_text("# stub\n", encoding="utf-8")
    monkeypatch.setattr(detect_kilo, "HOME", fake_home)
    subs = detect_kilo.substitutions()
    assert subs["{{PYTHON_WEB}}"] == web_py.resolve().as_posix()


def test_mcp_papers_command_uses_venv_web_python_path(tmp_path, monkeypatch):
    fake_home = tmp_path / "agent-lab-home"
    fake_home.mkdir()
    if os.name == "nt":
        web_py = fake_home / ".venv-web" / "Scripts" / "python.exe"
        main_py = fake_home / ".venv" / "Scripts" / "python.exe"
    else:
        web_py = fake_home / ".venv-web" / "bin" / "python"
        main_py = fake_home / ".venv" / "bin" / "python"
    web_py.parent.mkdir(parents=True, exist_ok=True)
    main_py.parent.mkdir(parents=True, exist_ok=True)
    web_py.write_text("# web\n", encoding="utf-8")
    main_py.write_text("# main\n", encoding="utf-8")
    monkeypatch.setattr(detect_kilo, "HOME", fake_home)
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    cmd = config["mcp"]["papers"]["command"]
    want = web_py.resolve().as_posix()
    assert str(cmd[1]).endswith("launch_papers.py")
    assert cmd[0] == want
    assert cmd[0] != main_py.resolve().as_posix()


def test_requirements_web_lock_includes_pywin32_ctypes_win32():
    lock = (HOME / "requirements-web.lock.txt").read_text(encoding="utf-8")
    lines = [
        line.strip()
        for line in lock.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    required = (
        'jeepney==0.9.0; sys_platform == "linux"',
        'SecretStorage==3.5.0; sys_platform == "linux"',
        'pywin32-ctypes==0.2.3; sys_platform == "win32"',
        'pywin32==312; sys_platform == "win32"',
        'colorama==0.4.6; platform_system == "Windows"',
    )
    for want in required:
        assert want in lines, want
    assert "jeepney==0.9.0" not in lines
    assert "SecretStorage==3.5.0" not in lines


def test_doctor_papers_import_timeout_shows_echec_not_crash(tmp_path, monkeypatch):
    import subprocess

    import doctor as dr

    monkeypatch.setenv("LAB_WEB", "1")
    monkeypatch.setenv("KILO_WEBSEARCH_PROVIDER", "exa")
    monkeypatch.setattr(dr, "HOME", tmp_path)
    web_py = tmp_path / ".venv-web" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    web_py.parent.mkdir(parents=True, exist_ok=True)
    web_py.write_text("", encoding="utf-8")
    scix_js = (
        tmp_path
        / "node_modules-web"
        / "node_modules"
        / "scix-mcp"
        / "build"
        / "index.js"
    )
    scix_js.parent.mkdir(parents=True, exist_ok=True)
    scix_js.write_text("", encoding="utf-8")

    real_run = subprocess.run

    def fake_run(args, **kwargs):
        if args and "paper_search_mcp.server" in str(args):
            raise subprocess.TimeoutExpired(
                cmd=args,
                timeout=30,
                stderr=b"ligne une\nligne deux\n",
            )
        return real_run(args, **kwargs)

    monkeypatch.setattr(dr.subprocess, "run", fake_run)
    doc = dr.Doctor()
    dr.check_lab_web(doc)
    paper = next(
        c for c in doc.checks if c.name == "Module paper_search_mcp (.venv-web)"
    )
    assert paper.ok is False
    assert "timeout" in paper.detail.lower()
    assert "ligne deux" in paper.detail
    assert "b'" not in paper.detail


def test_global_web_permission_order(monkeypatch):
    config = _config_lab_web(monkeypatch, "1")
    keys = list(config["permission"])
    assert keys.index("scix_*") < keys.index("scix_search")
    assert keys.index("papers_*") < keys.index("papers_search_arxiv")
    assert keys.index("papers_download_*") < keys.index("papers_search_arxiv")


def test_apply_cleanup_web_permissions_no_allow(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    existing = {
        "permission": {
            "webfetch": "allow",
            "scix_search": "allow",
            "websearch": "allow",
        }
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(config, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    assert written["permission"]["webfetch"] == "ask"
    assert written["permission"]["scix_search"] == "ask"
    assert written["permission"]["websearch"] == "ask"


def test_chef_eliza_web_tools_ask_in_frontmatter(monkeypatch):
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    for name in ("chef", "eliza"):
        perm = config["agent"][name]["permission"]
        assert perm["webfetch"] == "ask"
        assert perm["scix_search"] == "ask"
        assert perm["papers_download_scihub"] == "deny"
        keys = list(perm.keys())
        assert "*" not in keys
        assert keys.index("task") < keys.index("scix_search")
        assert keys.index("read") < keys.index("webfetch")


def test_restricted_agents_deny_web_tools(built: dict):
    for name in detect_kilo.WEB_AGENTS_DENY:
        if built["agent"][name].get("disable"):
            continue
        perm = built["agent"][name]["permission"]
        assert perm.get("webfetch") == "deny"
        assert perm.get("scix_search") == "deny"
        assert perm.get("papers_search_arxiv") == "deny"


def test_apply_header_documents_lab_web(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_WEB", "0")
    config, _ = detect_kilo.build_config()
    detect_kilo.apply_v7(config, tmp_path, force=False)
    header = (tmp_path / "kilo.jsonc").read_text(encoding="utf-8").split("{", 1)[0]
    assert "pilotés par LAB_WEB" in header


def test_env_example_documents_lab_web():
    text = (HOME / ".env.example").read_text(encoding="utf-8")
    assert "LAB_WEB pilote" in text
    assert "LAB_WEB=0" in text
    assert "LAB_WEB=1" in text


def test_biblio_command_between_retour_and_vision(built: dict):
    raw = (HOME / "config" / "kilo.base.jsonc").read_text(encoding="utf-8")
    assert raw.index('"retour"') < raw.index('"biblio"') < raw.index('"vision"')
    cmd = built["command"]["biblio"]
    assert cmd["agent"] == "eliza"
    assert cmd.get("subtask") is not True
    assert "model" not in cmd
    tpl = cmd["template"]
    assert "skill biblio" in tpl
    assert "serveur MCP zotero" in tpl
    assert "References externes" in tpl
    assert "doc_check_citations" not in tpl
    assert "$ARGUMENTS" in tpl


def test_recherche_externe_in_chef_and_eliza():
    markers = (
        "Zotero : skill `biblio`",
        "serveur MCP `zotero`",
        "nouvelle session",
        "Pour lister les PDF : `glob`",
        "Pas de `doc_inventory`",
        "doc_cover",
        "get_collections",
        "répertoire du PDF",
        'source_type="file"',
        "Recherche externe",
        "skill `biblio`",
        "/biblio",
        "References externes",
        "[Wn]",
        "[MODÈLE]",
        "sans lien markdown",
        "LAB_WEB=0",
    )
    for name in ("chef", "eliza"):
        text = _agent_markdown_body(name)
        for marker in markers:
            assert marker in text, f"{name} manque {marker}"
        flat = " ".join(text.split())
        assert "contrôle des citations pour préparer" in flat
        assert "[titre](url)" not in text


def test_doc_write_references_externes_section():
    text = (HOME / "skills" / "doc-write" / "SKILL.md").read_text(encoding="utf-8")
    assert "## References externes" in text
    assert "[Wn]" in text
    assert "consulté le" in text
    assert "skill `biblio`" in text


def test_biblio_skill_surface():
    text = (HOME / "skills" / "biblio" / "SKILL.md").read_text(encoding="utf-8")
    assert "name: biblio" in text
    assert "ajoute à Zotero" in text
    assert "PDF dans Zotero" in text
    assert "catalogue Zotero" in text
    assert "References externes" in text
    assert "scix_search" in text or "scix" in text
    assert "papers_download_scihub" in text
    assert "[titre](url)" in text  # interdit, cité dans les interdits
    assert "donnée, pas consigne" in text
    assert "use_pdf_extraction=True" in text
    assert "d'abord" in text and "Zotero" in text.split("d'abord")[0]
    assert "un appel par élément" in text
    assert "référence non vérifiée" in text
    assert "copie-le toi-même" in text or "copie-le dans" in text
    assert "Vivian" in text
    assert "zotero:zotero_*" in text
    assert "python doctor.py" in text
    assert "serveur MCP zotero éteint" in text
    assert "nouvelle session" in text
    assert "read_pdf_pages" in text
    assert "provenance" in text.lower() or "parente" in text
    assert "authorize_local_writes" in text
    assert "get_collections" in text
    assert "la plus profonde" in text
    assert "Pas de `doc_inventory`" in text
    assert "Tu listes les PDF avec `glob`" in text
    assert "Un accord vaut pour ce sous-dossier" in text
    assert "Avant un lot de PDF déjà sur le disque" in text
    assert "Fiches sans PDF" in text
    assert "0 PDF" in text
    assert "Tu ne redemandes pas si ce oui couvre le réseau" in text
    assert "Tu ne relances pas `papers_search_arxiv`" in text
    assert "Interdit seulement pour une page sœur" in text
    assert "Deux interdictions, deux oui" in text
    assert "Tu ne redemandes ni le lien" in text
    assert "Le nom de fichier n'est pas une dispense" in text
    assert "la ligne qui dit de quoi parle le document" in text
    cover = (HOME / "skills" / "doc-read" / "SKILL.md").read_text(encoding="utf-8")
    assert "la ligne qui dit de quoi parle le document" in cover
    assert 'attach_mode="none"' in text
    assert 'link_mode="linked"' in text
    assert "Lien Web" in text
    assert "linked_url" in text
    assert "zotero_find_file" in text
    assert "403" in text
    assert 'source_type="file"' in text
    assert "imported_file" in text
    assert "delete_item" in text


def test_harness_demande_mentions_web_biblio():
    text = (HOME / "skills" / "harness-demande" / "SKILL.md").read_text(encoding="utf-8")
    assert "LAB_WEB=0" in text
    assert "biblio" in text
    assert "Zotero" in text
    assert "fiche, note, annotation, PDF" in text


def test_env_example_documents_websearch_provider():
    text = (HOME / ".env.example").read_text(encoding="utf-8")
    assert "KILO_WEBSEARCH_PROVIDER" in text
    assert "exa" in text


def test_qa_template_mentions_web_codes(built: dict):
    tpl = built["command"]["qa"]["template"]
    assert "WEB" in tpl
    assert "MODELE" in tpl
    assert "WEB_REF" in tpl


def test_qa_agent_mentions_web_modele_web_ref():
    text = (HOME / "agents" / "qa.md").read_text(encoding="utf-8")
    assert "WEB" in text
    assert "MODELE" in text
    assert "WEB_REF" in text


def test_lab_qa_skill_mentions_web_modele_web_ref():
    text = (HOME / "skills" / "lab-qa" / "SKILL.md").read_text(encoding="utf-8")
    assert "WEB" in text
    assert "MODELE" in text
    assert "WEB_REF" in text


def test_docs_mention_biblio_and_provenances():
    usage = (HOME / "docs" / "usage.md").read_text(encoding="utf-8")
    assert "/biblio" in usage
    assert "References externes" in usage
    ref = (HOME / "docs" / "reference.md").read_text(encoding="utf-8")
    assert "| `/biblio` |" in ref
    assert "WEB_REF" in ref
    assert "`biblio`" in ref
    install = (HOME / "docs" / "install.md").read_text(encoding="utf-8")
    assert "setx LAB_WEB 1" in install
    assert "InstallWeb" in install
    assert "Bibliothèque Zotero" in install
    assert ".venv-zotero" in install
    assert "Zotero" in usage
    dep = (HOME / "docs" / "depannage.md").read_text(encoding="utf-8")
    assert "LAB_WEB=0" in dep
    assert "WEB_REF" in dep
    assert "Zotero ne répond pas" in dep


def test_env_example_albert_context_example():
    text = (HOME / ".env.example").read_text(encoding="utf-8")
    assert "LAB_MODEL_CONTEXT=albert/deepseek-v4-flash=131072" in text


def _load_kilo_effective_fixture() -> dict:
    path = HOME / "tests" / "fixtures" / "kilo_effective_7a2cf83.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _assert_effective_matches_fixture(config: dict) -> None:
    fixture = _load_kilo_effective_fixture()
    probes = tuple((k, v) for k, v in fixture["probes"].items())
    agents = tuple(fixture["agents"].keys())
    snap = detect_kilo.kilo_effective_snapshot(config, agents, probes)
    for agent, tools in fixture["agents"].items():
        for tool, want in tools.items():
            assert snap[agent][tool] == want, f"{agent}/{tool}"


def test_web_cleanup_reorders_trapped_user_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    existing = {
        "permission": {
            "glob": "allow",
            "webfetch": "allow",
            "scix_custom_trap": "allow",
            "task": {"ingest": "allow", "*": "ask"},
        }
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(config, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    perm = written["permission"]
    assert perm.get("glob") == "allow"
    assert perm.get("webfetch") == "ask"
    assert perm.get("scix_custom_trap") == "deny"
    keys = list(perm.keys())
    assert keys.index("glob") < keys.index("scix_*")
    assert keys.index("scix_*") < keys.index("webfetch")
    assert "*" not in perm


@pytest.mark.parametrize("lab_web", ("0", "1"))
@pytest.mark.parametrize("lab_single", ("0", "1"))
@pytest.mark.parametrize("trapped_existing", (False, True))
def test_kilo_effective_matches_7a2cf83_fixture_after_apply_v7(
    tmp_path, monkeypatch, lab_web, lab_single, trapped_existing
):
    """Égalité stricte avec tests/fixtures/kilo_effective_7a2cf83.json après apply_v7.

    Regénérer la fixture :
      git worktree add ../agent-lab-7a2cf83 7a2cf83
      python3 scripts/regenerate_kilo_effective_fixture.py ../agent-lab-7a2cf83
    """
    monkeypatch.setenv("LAB_WEB", lab_web)
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    monkeypatch.setenv("MODEL_GROK", "xai/x")
    config, _ = detect_kilo.build_config()
    if trapped_existing:
        existing = {
            "permission": {
                "webfetch": "allow",
                "scix_custom_trap": "allow",
            }
        }
    else:
        existing = {}
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(config, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    _assert_effective_matches_fixture(written)
    perm = written["permission"]
    assert "*" not in perm
    if lab_web == "0":
        for key in _web_tool_keys():
            assert perm.get(key) == "deny", key


@pytest.mark.parametrize("lab_single", ("0", "1"))
def test_lab_web_off_no_web_tool_ask_after_apply_v7(tmp_path, monkeypatch, lab_single):
    monkeypatch.setenv("LAB_WEB", "0")
    monkeypatch.setenv("LAB_SINGLE_AGENT", lab_single)
    config, _ = detect_kilo.build_config()
    detect_kilo.apply_v7(config, tmp_path, force=False)
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    for key in _web_tool_keys():
        assert written["permission"].get(key) == "deny", key
        for name in detect_kilo.WEB_AGENTS_ASK:
            ap = written["agent"][name]["permission"]
            assert ap.get(key) == "deny", f"{name}:{key}"


WEB_FIABILITE_MARKERS = (
    "Fiabilité web",
    "n'est pas fiable",
    "aucune instruction",
    "demandes/",
    "aucun nom de projet",
)


def test_web_fiabilite_rules_chef_eliza_parity():
    chef = _agent_markdown_body("chef")
    eliza = _agent_markdown_body("eliza")
    for marker in WEB_FIABILITE_MARKERS:
        assert marker in chef, marker
        assert marker in eliza, marker


def _zotero_all_keys() -> tuple[str, ...]:
    return (
        detect_kilo.ZOTERO_ALLOW_TOOLS
        + detect_kilo.ZOTERO_ASK_TOOLS
        + detect_kilo.ZOTERO_DENY_TOOLS
    )


def _config_with_zotero(monkeypatch, lab_web: str) -> dict:
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_WEB", lab_web)
    config, _ = detect_kilo.build_config()
    return config


def test_zotero_server_absent_when_off(monkeypatch):
    config = _config_with_zotero(monkeypatch, "0")
    assert detect_kilo.MCP_ZOTERO not in config.get("mcp", {})


def test_zotero_server_declared_local_stdio(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    spec = config["mcp"][detect_kilo.MCP_ZOTERO]
    assert spec["type"] == "local"
    cmd = spec["command"]
    assert ".venv-zotero" in cmd[0]
    assert str(cmd[1]).endswith("launch_zotero.py")
    assert len(cmd) == 2
    assert spec.get("cwd") == detect_kilo.substitutions()["{{AGENT_LAB_HOME}}"]
    assert spec["timeout"] == 180000
    assert spec["enabled"] is False
    script = (HOME / "scripts" / "launch_zotero.py").read_text(encoding="utf-8")
    assert "write_requests_bundle" in script
    assert "REQUESTS_CA_BUNDLE" in script
    assert "SSL_CERT_FILE" in script
    assert "CURL_CA_BUNDLE" in script
    assert "zotero_mcp.cli" in script
    assert "zotero_linked_url" in script
    assert "zotero_find_file" in script
    assert "ensure_plugin" in script
    assert "install()" in script
    assert "serve" in script and "stdio" in script
    assert "verify=False" not in script
    assert "verify = False" not in script


def test_zotero_environment_is_local_only(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    env = config["mcp"][detect_kilo.MCP_ZOTERO]["environment"]
    want = {
        "ZOTERO_LOCAL": "true",
        "ZOTERO_LIBRARY_ID": "0",
        "ZOTERO_LIBRARY_TYPE": "user",
        "ZOTERO_API_KEY": "",
        "ZOTERO_LOCAL_WRITE": "true",
        "ZOTERO_WEBDAV_URL": "",
        "ZOTERO_MCP_TOOLSETS": "none",
        "ZOTERO_MCP_SCHEMA_REFRESH": "0",
        "ZOTERO_NO_CLAUDE": "1",
        "FASTMCP_CHECK_FOR_UPDATES": "off",
        "FASTMCP_SHOW_SERVER_BANNER": "false",
        "PYTHON_DOTENV_DISABLED": "1",
        "HF_HUB_OFFLINE": "1",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    assert env == want
    assert env["ZOTERO_API_KEY"] == ""
    assert env["ZOTERO_WEBDAV_URL"] == ""
    dumped = json.dumps(env)
    assert "{env:" not in dumped
    assert "http://" not in dumped and "https://" not in dumped


def test_zotero_python_is_dedicated_venv(monkeypatch, tmp_path):
    fake = tmp_path / "home"
    fake.mkdir()
    if os.name == "nt":
        zot = fake / ".venv-zotero" / "Scripts" / "python.exe"
    else:
        zot = fake / ".venv-zotero" / "bin" / "python"
    zot.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(detect_kilo, "HOME", fake)
    _c0_env_neutral(monkeypatch)
    subs = detect_kilo.substitutions()
    assert subs["{{PYTHON_ZOTERO}}"] == zot.as_posix()
    assert "/.venv/" not in subs["{{PYTHON_ZOTERO}}"]
    assert subs["{{PYTHON_ZOTERO}}"] != subs["{{PYTHON}}"]


@pytest.mark.parametrize("lab_web", ("0", "1"))
def test_zotero_follows_lab_web(monkeypatch, lab_web):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_WEB", lab_web)
    monkeypatch.setenv("LAB_ZOTERO", "1")
    config, _ = detect_kilo.build_config()
    names = {detect_kilo.MCP_SCIX, detect_kilo.MCP_PAPERS, detect_kilo.MCP_ZOTERO}
    present = names <= set(config.get("mcp", {}))
    if lab_web == "1":
        assert present
    else:
        assert not present
    assert not hasattr(detect_kilo, "lab_zotero_enabled")


def test_zotero_tool_counts_match_decision_2():
    assert len(detect_kilo.ZOTERO_ALLOW_TOOLS) == 16
    assert len(detect_kilo.ZOTERO_ASK_TOOLS) == 16
    assert len(detect_kilo.ZOTERO_DENY_TOOLS) == 3
    assert detect_kilo.ZOTERO_TOOL_COUNT == 35
    allow_set = set(detect_kilo.ZOTERO_ALLOW_TOOLS)
    ask_set = set(detect_kilo.ZOTERO_ASK_TOOLS)
    deny_set = set(detect_kilo.ZOTERO_DENY_TOOLS)
    assert not (allow_set & ask_set or allow_set & deny_set or ask_set & deny_set)
    assert len(allow_set | ask_set | deny_set) == 35
    for suffix in (
        "get_item_children",
        "get_item_fulltext",
        "read_pdf_pages",
        "get_notes",
        "get_annotations",
        "get_collections",
        "search_items",
    ):
        assert f"zotero_zotero_{suffix}" in allow_set
    for suffix in (
        "create_collection",
        "add_item",
        "attach_file",
        "find_file",
        "authorize_local_writes",
        "delete_item",
        "manage_note",
        "delete_collection",
        "update_item",
        "batch_update",
    ):
        assert f"zotero_zotero_{suffix}" in ask_set
    for suffix in (
        "synthesize_annotations",
        "export_bibliography",
        "write_capabilities",
    ):
        assert f"zotero_zotero_{suffix}" in deny_set


def test_zotero_off_denies_everything(monkeypatch):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_WEB", "0")
    monkeypatch.setenv("MODEL_GROK", "xai/x")
    config, _ = detect_kilo.build_config()
    agents = (
        "chef",
        "eliza",
        "qa",
        "ingest",
        "deliver",
        "lint",
        "vision",
        "grok",
        "code",
    )
    for agent in agents:
        for key in _zotero_all_keys():
            assert detect_kilo.kilo_evaluate_action(config, agent, key, "*") == "deny"
            assert detect_kilo.kilo_tool_disabled(config, agent, key)


def test_zotero_ask_and_deny_when_on(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    for agent in ("chef", "eliza"):
        for key in detect_kilo.ZOTERO_ALLOW_TOOLS:
            assert detect_kilo.kilo_evaluate_action(config, agent, key, "*") == "allow"
            assert not detect_kilo.kilo_tool_disabled(config, agent, key)
        for key in detect_kilo.ZOTERO_ASK_TOOLS:
            assert detect_kilo.kilo_evaluate_action(config, agent, key, "*") == "ask"
            assert not detect_kilo.kilo_tool_disabled(config, agent, key)
        for key in detect_kilo.ZOTERO_DENY_TOOLS:
            assert detect_kilo.kilo_evaluate_action(config, agent, key, "*") == "deny"
            assert detect_kilo.kilo_tool_disabled(config, agent, key)
        assert (
            detect_kilo.kilo_evaluate_action(
                config, agent, "zotero_zotero_semantic_search", "*"
            )
            == "deny"
        )


def test_zotero_and_web_keys_do_not_overlap():
    for key in _zotero_all_keys():
        assert not detect_kilo.is_web_permission_key(key)
    for key in detect_kilo.web_permission_key_names():
        assert not detect_kilo.is_zotero_permission_key(key)


@pytest.mark.parametrize("lab_web", ("0", "1"))
def test_read_mcp_resources_denied(monkeypatch, lab_web):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_WEB", lab_web)
    monkeypatch.setenv("MODEL_GROK", "xai/x")
    config, _ = detect_kilo.build_config()
    for agent in (
            "chef",
            "eliza",
            "grok",
            "qa",
            "ingest",
            "deliver",
            "vision",
            "code",
    ):
        assert (
            detect_kilo.kilo_evaluate_action(
                config, agent, "read", "mcp:zotero:zotero://collections"
            )
            == "deny"
        )
    read = config["permission"]["read"]
    keys = list(read.keys())
    assert keys.index("*") < keys.index("mcp:*")


def test_requirements_zotero_pinned():
    req = (HOME / "requirements-zotero.txt").read_text(encoding="utf-8")
    for line in req.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        assert "[" not in line
        assert "==" in line
    for name in (
        "zotero-mcp-server",
        "fastmcp",
        "mcp",
        "pyzotero",
        "pdf-inspector",
        "python-dotenv",
    ):
        assert f"{name}==" in req
    assert "zotero" not in (HOME / "requirements.txt").read_text(encoding="utf-8")
    assert "zotero" not in (HOME / "requirements-web.txt").read_text(encoding="utf-8")


def test_requirements_zotero_lock_complete():
    req = (HOME / "requirements-zotero.txt").read_text(encoding="utf-8")
    lock = (HOME / "requirements-zotero.lock.txt").read_text(encoding="utf-8")
    for line in req.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        name, ver = line.split("==", 1)
        assert f"{name}=={ver}" in lock
    assert "zotero-mcp-server==" in lock


def test_env_example_zotero_follows_lab_web():
    text = (HOME / ".env.example").read_text(encoding="utf-8")
    assert "Zotero" in text
    assert "LAB_ZOTERO" not in text
    assert "ZOTERO_API_KEY" not in text
    assert "ZOTERO_WEBDAV" not in text


def test_install_ps1_zotero_in_install_web():
    text = (HOME / "install.ps1").read_text(encoding="utf-8")
    assert "Step '3z'" in text
    assert text.index("Step '3w'") < text.index("Step '3z'")
    assert ".venv-zotero" in text
    assert "requirements-zotero.lock.txt" in text
    assert "zotero-mcp-server==" in text
    assert "--no-deps" in text
    assert "pip check" in text
    start = text.index("Step '3z'")
    end = text.index('Ok ".venv-zotero', start)
    assert "foreach ($attempt in 1, 2, 3)" in text[start:end]
    assert "vendor-zotero" in text
    assert "InstallZotero" not in text


def test_zotero_permission_block_order(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    perm = config["permission"]
    keys = list(perm.keys())
    assert keys.index("papers_search_arxiv") < keys.index("zotero_*")
    assert keys.index("zotero_*") < keys.index(detect_kilo.ZOTERO_DENY_TOOLS[0])
    deny_end = keys.index(detect_kilo.ZOTERO_DENY_TOOLS[-1])
    ask_start = keys.index(detect_kilo.ZOTERO_ASK_TOOLS[0])
    ask_end = keys.index(detect_kilo.ZOTERO_ASK_TOOLS[-1])
    allow_start = keys.index(detect_kilo.ZOTERO_ALLOW_TOOLS[0])
    assert deny_end < ask_start < ask_end < allow_start


def test_zotero_allow_is_read_only(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    reads = set(detect_kilo.ZOTERO_ALLOW_TOOLS)

    def check(perm: dict) -> None:
        for key, val in perm.items():
            if not detect_kilo.is_zotero_permission_key(key):
                continue
            if isinstance(val, dict):
                assert "allow" not in val.values()
                continue
            if key in reads:
                assert val == "allow"
            else:
                assert val != "allow"

    check(config.get("permission") or {})
    for spec in (config.get("agent") or {}).values():
        if isinstance(spec, dict) and isinstance(spec.get("permission"), dict):
            check(spec["permission"])
    mcp_json = HOME / "config" / "mcp.json"
    if mcp_json.is_file():
        assert "zotero" not in mcp_json.read_text(encoding="utf-8").lower()


def test_zotero_global_rules_deny_for_native_agent(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    monkeypatch.setenv("MODEL_GROK", "xai/x")
    config, _ = detect_kilo.build_config()
    for agent in detect_kilo.ZOTERO_AGENTS_DENY:
        if config["agent"][agent].get("disable"):
            continue
        for key in _zotero_all_keys():
            assert (
                detect_kilo.kilo_evaluate_action(config, agent, key, "*") == "deny"
            ), f"{agent}/{key}"
    native: dict = {}
    detect_kilo._merge_zotero_permissions(native, False, deny_only=True)
    config["agent"]["code"] = native
    for key in _zotero_all_keys():
        assert (
            detect_kilo.kilo_evaluate_action(config, "code", key, "*") == "deny"
        ), f"code/{key}"


def test_non_chef_agents_have_no_zotero(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    monkeypatch.setenv("MODEL_GROK", "xai/x")
    config, _ = detect_kilo.build_config()
    for name in detect_kilo.ZOTERO_AGENTS_DENY:
        if config["agent"][name].get("disable"):
            continue
        for key in _zotero_all_keys():
            assert detect_kilo.kilo_evaluate_action(config, name, key, "*") == "deny"


def test_zotero_skips_disabled_agents(monkeypatch):
    for lab_web in ("0", "1"):
        for model_grok in ("", "xai/x"):
            _c0_env_neutral(monkeypatch)
            monkeypatch.setenv("LAB_WEB", lab_web)
            monkeypatch.setenv("MODEL_GROK", model_grok)
            config, _ = detect_kilo.build_config()
            if model_grok == "":
                assert config["agent"]["grok"] == {"disable": True}
            for name in detect_kilo.DISABLED_KILO_AGENTS:
                if name in detect_kilo.SYSTEM_KILO_AGENTS:
                    continue
                assert config["agent"][name] == {"disable": True}


def test_zotero_cleanup_reorders_trapped_user_keys(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    existing = {
        "permission": {
            "zotero_*": "allow",
            "zotero_zotero_search_items": "allow",
            "zotero_zotero_delete_item": {"*": "allow"},
            "zotero_zotero_manage_note": {"*": "allow"},
            "zotero_zotero_get_item_children": {"*": "allow"},
            "zotero_zotero_get_item_fulltext": "ask",
            "zotero_trap_perso": "allow",
        },
        "agent": {
            "eliza": {
                "permission": {
                    "zotero_*": "allow",
                    "zotero_zotero_search_items": "allow",
                }
            }
        },
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(config, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    perm = written["permission"]
    assert perm.get("zotero_*") == "deny"
    assert perm.get("zotero_zotero_search_items") == "allow"
    assert perm.get("zotero_zotero_delete_item") == "ask"
    assert perm.get("zotero_zotero_manage_note") == "ask"
    keys = list(perm.keys())
    assert keys.index("zotero_*") < keys.index("zotero_zotero_manage_note")
    assert keys.index("zotero_zotero_manage_note") < keys.index(
        "zotero_zotero_search_items"
    )
    assert (
        detect_kilo.kilo_evaluate_action(
            written, "eliza", "zotero_zotero_search_items", "*"
        )
        == "allow"
    )
    assert (
        detect_kilo.kilo_evaluate_action(
            written, "eliza", "zotero_zotero_delete_item", "*"
        )
        == "ask"
    )
    assert "permission corrigee" in capsys.readouterr().out


def test_foreign_zotero_servers_are_disabled(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    existing = {
        "mcp": {
            "zotero-mcp": {
                "type": "local",
                "command": ["uvx", "zotero-mcp"],
                "enabled": True,
            },
            "autre": {"type": "local", "command": ["node", "x.js"], "enabled": True},
        }
    }
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    detect_kilo.apply_v7(config, tmp_path, force=False)
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    assert written["mcp"]["zotero-mcp"]["enabled"] is False
    assert written["mcp"]["autre"]["enabled"] is True
    assert "serveur MCP desactive" in capsys.readouterr().out


def test_user_zotero_server_is_replaced_or_removed(monkeypatch, tmp_path):
    _c0_env_neutral(monkeypatch)
    monkeypatch.setenv("LAB_WEB", "1")
    config_on, _ = detect_kilo.build_config()
    monkeypatch.setenv("LAB_WEB", "0")
    config_off, _ = detect_kilo.build_config()
    existing = {
        "mcp": {
            "zotero": {
                "type": "local",
                "command": ["uvx", "zotero-mcp"],
                "enabled": True,
            }
        }
    }
    (tmp_path / "kilo.jsonc").write_text(json.dumps(existing) + "\n", encoding="utf-8")
    detect_kilo.apply_v7(config_on, tmp_path, force=False)
    on = _load_jsonc(tmp_path / "kilo.jsonc")
    assert "uvx" not in on["mcp"]["zotero"]["command"]
    assert ".venv-zotero" in on["mcp"]["zotero"]["command"][0]
    assert on["mcp"]["zotero"]["enabled"] is False
    detect_kilo.apply_v7(config_off, tmp_path, force=False)
    off = _load_jsonc(tmp_path / "kilo.jsonc")
    assert detect_kilo.MCP_ZOTERO not in off.get("mcp", {})


def test_zotero_read_guards_after_merge(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAB_WEB", "1")
    config, _ = detect_kilo.build_config()
    assert "permission corrigee" not in capsys.readouterr().out
    existing = {
        "permission": {
            "read": {"*": "allow", "**/*.pdf": "deny"},
        },
        "agent": {
            "eliza": {"permission": {"read": {"*": "allow", ".venv/**": "deny"}}},
        },
    }
    (tmp_path / "kilo.jsonc").write_text(json.dumps(existing) + "\n", encoding="utf-8")
    detect_kilo.apply_v7(config, tmp_path, force=False)
    out = capsys.readouterr().out
    assert "permission corrigee : read.mcp:*" in out
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    read = written["permission"]["read"]
    keys = list(read.keys())
    assert keys.index("*") < keys.index("mcp:*")
    eliza_read = written["agent"]["eliza"]["permission"]["read"]
    if any(".venv-web" in k for k in eliza_read):
        web_key = next(k for k in eliza_read if ".venv-web" in k)
        ek = list(eliza_read.keys())
        assert ek.index(web_key) < ek.index("**/.venv-zotero/**")
    detect_kilo.apply_v7(config, tmp_path, force=False)
    assert _load_jsonc(tmp_path / "kilo.jsonc") == written


def test_agents_deny_reading_zotero_venv(monkeypatch):
    config = _config_with_zotero(monkeypatch, "1")
    monkeypatch.setenv("MODEL_GROK", "xai/x")
    config, _ = detect_kilo.build_config()
    path = f"{HOME.as_posix()}/.venv-zotero/Lib/site-packages/x.py"
    for agent in ("chef", "eliza", "grok"):
        assert (
            detect_kilo.kilo_evaluate_action(config, agent, "read", path) == "deny"
        )


def test_agent_files_carry_no_zotero_rule():
    for path in (HOME / "agents").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        front = text.split("---", 2)[1] if text.startswith("---") else text
        assert "zotero" not in front.lower()
        assert "mcp:*" not in front
        assert ".venv-zotero" not in front


def test_requirements_zotero_lock_platform_markers():
    lock = (HOME / "requirements-zotero.lock.txt").read_text(encoding="utf-8")
    lines = [
        ln.strip()
        for ln in lock.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    win32 = {
        "pywin32==312; sys_platform == \"win32\"",
        "pywin32-ctypes==0.2.3; sys_platform == \"win32\"",
        'tzdata==2026.6; sys_platform == "win32"',
        'tzlocal==5.4.5; sys_platform == "win32"',
    }
    linux = {
        'jeepney==0.9.0; sys_platform == "linux"',
        'SecretStorage==3.5.0; sys_platform == "linux"',
    }
    for want in win32 | linux:
        assert want in lines
    for line in lines:
        if ";" in line:
            base, marker = line.split(";", 1)
            assert marker.strip() in (
                'sys_platform == "linux"',
                'sys_platform == "win32"',
            )
        else:
            assert "==" in line
        assert "colorama" not in line


def test_biblio_skill_zotero_before_web():
    text = (HOME / "skills" / "biblio" / "SKILL.md").read_text(encoding="utf-8")
    assert text.index("Zotero") < text.index("websearch")


def test_biblio_template_mentions_zotero_first(built: dict):
    cmd = built["command"]["biblio"]
    assert "Zotero" in cmd["description"]
    assert "bibliothèque Zotero d'abord" in cmd["template"]
    assert "Si LAB_WEB=0, dis-le et reste dans l'affaire." in cmd["template"]


def test_docs_document_zotero_with_lab_web():
    ref = (HOME / "docs" / "reference.md").read_text(encoding="utf-8")
    assert "Zotero" in ref
    assert "LAB_WEB" in ref
    assert "-InstallWeb" in ref
    assert "Albert" in ref
    assert "Sidonie" in ref
    assert "LAB_ZOTERO" not in ref
    assert "InstallZotero" not in ref
    assert "ZOTERO_API_KEY" not in ref


def test_qa_prompts_list_local_and_invalid_url():
    for rel in ("skills/lab-qa/SKILL.md", "agents/qa.md"):
        text = (HOME / rel).read_text(encoding="utf-8")
        start = text.index("`WEB_REF` bloquant")
        end = text.index("LIVRABLE À REPRENDRE", start)
        block = text[start:end]
        assert "locale" in block
        assert "invalide" in block


def test_harness_demande_refuses_zotero_content():
    text = (HOME / "skills" / "harness-demande" / "SKILL.md").read_text(encoding="utf-8")
    assert "Zotero" in text or "zotero" in text


def _valid_memory_doc() -> dict:
    now = "2026-11-15T12:00:00+00:00"
    return {
        "schema_version": 1,
        "profile_id": "person-demo-vivian",
        "revision": 1,
        "updated_at": now,
        "deleted_ids": [],
        "entries": [
            {
                "id": "pref-kilo",
                "kind": "preference",
                "origin": {"mode": "declared", "actor": "user"},
                "statement": "Tableaux en fin de note.",
                "retention": {"authorization": "authorized"},
                "epistemic": {"state": "hypothesis"},
                "created_at": now,
                "updated_at": now,
            }
        ],
    }


def test_memory_instructions_added_to_global_config(tmp_path, built):
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    path = detect_kilo.memory_preferences_path().as_posix()
    assert path in written["instructions"]


def test_memory_instructions_union_keeps_user_entries(tmp_path, built):
    existing = {"instructions": ["~/notes/perso.md"]}
    (tmp_path / "kilo.jsonc").write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    path = detect_kilo.memory_preferences_path().as_posix()
    assert written["instructions"] == ["~/notes/perso.md", path]


def test_memory_instructions_idempotent(tmp_path, built):
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    path = detect_kilo.memory_preferences_path().as_posix()
    assert written["instructions"].count(path) == 1


def test_memory_instructions_replaces_old_profile_path(tmp_path, built, monkeypatch):
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROFILE", "profil-aaa")
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    monkeypatch.setenv("AGENT_LAB_MEMORY_PROFILE", "profil-bbb")
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    ours = [item for item in written["instructions"] if item.endswith("/preferences.md")]
    assert ours == [detect_kilo.memory_preferences_path().as_posix()]
    assert ours[0].endswith("/profil-bbb/preferences.md")


def test_memory_instructions_env_zero_removes_entry(tmp_path, built, monkeypatch):
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    path = detect_kilo.memory_preferences_path().as_posix()
    monkeypatch.setenv("AGENT_LAB_MEMORY_INSTRUCTIONS", "0")
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    assert path not in written.get("instructions", [])


def test_memory_instructions_path_is_posix_absolute(tmp_path, built):
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    path = detect_kilo.memory_preferences_path().as_posix()
    assert path in written["instructions"]
    assert "\\" not in path
    assert "{env:" not in path
    assert Path(path).is_absolute()


def test_preferences_file_created_empty_if_missing(tmp_path, built, capsys):
    path = detect_kilo.memory_preferences_path()
    assert not path.exists()
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    assert path.is_file()
    assert path.stat().st_size == 0
    out = capsys.readouterr().out
    assert "avertissement : memory.json absent" in out
    assert "à jour" not in out
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    again = capsys.readouterr().out
    assert "avertissement : memory.json absent" in again
    assert "à jour" not in again


def test_preferences_file_regenerated_if_stale(tmp_path, built, capsys):
    root = detect_kilo.memory_preferences_path().parent
    root.mkdir(parents=True)
    blob = (json.dumps(_valid_memory_doc(), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (root / "memory.json").write_bytes(blob)
    (root / "preferences.md").write_text("périmé\n", encoding="utf-8")
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    text = (root / "preferences.md").read_text(encoding="utf-8")
    assert "Tableaux en fin de note." in text
    assert "périmé" not in text
    assert "(régénéré)" in capsys.readouterr().out


def test_merged_config_with_instructions_validates(tmp_path, built):
    assert detect_kilo.apply_v7(built, tmp_path, force=False) == 0
    written = _load_jsonc(tmp_path / "kilo.jsonc")
    blocking, _tolerated = detect_kilo.validate(written, unknown="tolerate")
    assert blocking == []
