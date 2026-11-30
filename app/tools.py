"""Turns each client's configured actions into LLM tools, and runs them safely.

The model only *requests* an action. This module validates the arguments
(required fields present, emails look like emails, no extra fields) before
anything is saved.
"""

from __future__ import annotations

import re

from app.config import ClientConfig
from app.store import RecordStore

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def build_tool_schemas(client: ClientConfig) -> list[dict]:
    tools = []
    for action in client.actions:
        properties = {
            f: {"type": "string", "description": f.replace("_", " ")} for f in action.fields
        }
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": action.name,
                    "description": action.description,
                    "parameters": {
                        "type": "object",
                        "properties": properties,
                        "required": list(action.required),
                        "additionalProperties": False,
                    },
                },
            }
        )
    return tools


def execute_tool(client: ClientConfig, store: RecordStore, name: str, args: dict,
                 conversation_id: str) -> dict:
    action = client.get_action(name)
    if action is None:
        return {"ok": False, "error": f"Unknown action '{name}'"}

    allowed = set(action.fields)
    data = {
        k: str(v).strip()
        for k, v in (args or {}).items()
        if k in allowed and v is not None and str(v).strip()
    }

    missing = [f for f in action.required if f not in data]
    if missing:
        return {"ok": False, "error": "Missing required details", "missing": missing}

    for field_name, value in data.items():
        if "email" in field_name and not _EMAIL_RE.match(value):
            return {"ok": False, "error": "Invalid email address", "field": field_name}

    record = store.save(client.client_id, action.name, data, conversation_id)
    return {"ok": True, "reference": record["id"][:8].upper()}
