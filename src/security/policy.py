"""Loader for the action boundary / escalation policy (configs/action_policy.yaml).

The path is resolved against the repository root rather than the CWD, so ``adk web``
or a script started from another directory still enforces the same policy. A missing
or unreadable policy degrades to deny-everything (fail closed), never to allow.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.core.logger import logger

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POLICY_PATH = REPO_ROOT / "configs" / "action_policy.yaml"

# Used only when the policy file is missing: no tool is allowed, every trigger fails closed.
FAIL_CLOSED_POLICY: dict[str, Any] = {
    "version": 0,
    "default": "DENY",
    "class_rules": {},
    "tools": {},
    "agents": {},
    "escalation": {},
}


def load_action_policy(path: str | Path | None = None) -> dict[str, Any]:
    """Loads the policy YAML; returns a deny-everything policy if it cannot be read."""
    policy_path = Path(path) if path else DEFAULT_POLICY_PATH
    if not policy_path.is_absolute() and not policy_path.exists():
        policy_path = REPO_ROOT / policy_path
    try:
        with open(policy_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except (OSError, yaml.YAMLError) as e:
        logger.error("Action policy unreadable at %s (%s): failing closed.", policy_path, e)
        return dict(FAIL_CLOSED_POLICY)
    if not isinstance(data, dict):
        logger.error("Action policy at %s is not a mapping: failing closed.", policy_path)
        return dict(FAIL_CLOSED_POLICY)
    return data


@lru_cache(maxsize=1)
def default_policy() -> dict[str, Any]:
    """Process-wide cached copy of the repository policy."""
    return load_action_policy()
