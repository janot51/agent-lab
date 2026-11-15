from __future__ import annotations

MAX_STATEMENT_LEN = 500
MAX_ENTRIES = 200
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_CONTEXT_ENTRIES = 8
MAX_CONTEXT_CHARS = 4000
SESSION_SELECTION_CHAR_BUDGET = 4000
SNAPSHOT_TTL_SECONDS = 3600
MEMORY_LOCK_TIMEOUT_SECONDS = 30.0
MEMORY_LOCK_POLL_SECONDS = 0.05
TOPIC_PURPOSE_MAX_LEN = 64
MEMORY_FILENAME = "memory.json"
BACKUP_FILENAME = "memory.json.bak"
VIEW_FILENAME = "memory.md"
LOCK_FILENAME = ".memory.lock"
STATE_DIR = ".memory_state"
REVIEWS_DIR = "reviews"
PREFERENCES_FILENAME = "preferences.md"
PREFERENCES_OFF_FILENAME = "preferences.off"
PREFERENCES_CHAR_BUDGET = 2000
PREFERENCES_MAX_COUNT = 30

EXPOSED_ENTRY_FIELDS = frozenset(
    {
        "id",
        "kind",
        "statement",
        "origin",
        "epistemic",
        "domain",
        "context_summary",
        "uncertainty",
        "evidence",
        "links",
        "review_after",
    }
)

EXPOSED_ORIGIN_KEYS = frozenset({"mode", "actor"})
FORBIDDEN_EXPOSED_KEYS = frozenset(
    {
        "profile_id",
        "review_digest",
        "review_ref",
        "event_ref",
        "revisions",
        "retention",
        "created_at",
        "updated_at",
    }
)

VALID_PURPOSE_CODES = frozenset({"read", "preference", "observation", "recall"})

SCHEMA_VERSION = 1

MEMORY_MCP_TOOL_NAMES: tuple[str, ...] = (
    "memory_status",
    "memory_set_profile",
    "memory_grant_read_access",
    "memory_context",
    "memory_propose",
    "memory_create_review",
    "memory_forget_prepare",
)

MEMORY_MCP_KILO_KEYS: tuple[str, ...] = tuple(
    f"memoire_{name}" for name in MEMORY_MCP_TOOL_NAMES
)
