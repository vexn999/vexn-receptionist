"""Loads per-client bot configuration from clients/<client_id>/config.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_CLIENTS_DIR = Path(__file__).resolve().parent.parent / "clients"
OPTIONAL_SUFFIX = "_optional"


@dataclass(frozen=True)
class Action:
    name: str
    description: str
    required: tuple[str, ...]
    optional: tuple[str, ...]

    @property
    def fields(self) -> tuple[str, ...]:
        return self.required + self.optional


@dataclass(frozen=True)
class ClientConfig:
    client_id: str
    display_name: str
    bot_name: str
    tone: str
    audience: str
    search_index: str
    allowed: tuple[str, ...]
    refuse: tuple[str, ...]
    never_collect: tuple[str, ...]
    actions: tuple[Action, ...]
    handoff_phone: str
    handoff_email: str
    safeguarding_response: str | None = None

    def get_action(self, name: str) -> Action | None:
        return next((a for a in self.actions if a.name == name), None)


def _parse_action(raw: dict) -> Action:
    required, optional = [], []
    for field in raw.get("collect", []):
        if field.endswith(OPTIONAL_SUFFIX):
            optional.append(field[: -len(OPTIONAL_SUFFIX)])
        else:
            required.append(field)
    return Action(
        name=raw["name"],
        description=raw["description"],
        required=tuple(required),
        optional=tuple(optional),
    )


def parse_client(raw: dict) -> ClientConfig:
    scope = raw.get("scope", {})
    contact = raw.get("handoff_contact", {})
    safeguarding = raw.get("safeguarding") or {}
    return ClientConfig(
        client_id=raw["client_id"],
        display_name=raw["display_name"],
        bot_name=raw["bot_name"],
        tone=raw["tone"],
        audience=raw["audience"],
        search_index=raw["search_index"],
        allowed=tuple(scope.get("allowed", [])),
        refuse=tuple(scope.get("refuse", [])),
        never_collect=tuple(raw.get("never_collect", [])),
        actions=tuple(_parse_action(a) for a in raw.get("actions", [])),
        handoff_phone=str(contact.get("phone", "")),
        handoff_email=str(contact.get("email", "")),
        safeguarding_response=(safeguarding.get("response") or "").strip() or None,
    )


def load_clients(clients_dir: Path | None = None) -> dict[str, ClientConfig]:
    clients_dir = Path(clients_dir or os.getenv("CLIENTS_DIR") or DEFAULT_CLIENTS_DIR)
    clients: dict[str, ClientConfig] = {}
    for config_path in sorted(clients_dir.glob("*/config.yaml")):
        client = parse_client(yaml.safe_load(config_path.read_text(encoding="utf-8")))
        if client.client_id != config_path.parent.name:
            raise ValueError(
                f"{config_path}: client_id '{client.client_id}' must match folder name"
            )
        clients[client.client_id] = client
    return clients
