"""
Conversation history management

Loads, saves, and updates conversation history.
"""

import os
import json
from datetime import datetime

from Financial_Agent.config import Config


def has_conversation_history(conversation_name: str | None = None) -> bool:
    """Check whether a conversation-history file exists.

    Args:
        conversation_name: Conversation name, or None for the default history.

    Returns:
        True if the history file exists, otherwise False.
    """
    history_file = Config.get_conversation_history_file(conversation_name)
    return os.path.exists(history_file)


def load_conversation_history(
    conversation_name: str | None = None,
) -> list[dict[str, any]]:
    """Load a conversation history.

    Args:
        conversation_name: Conversation name, or None for the default history.

    Returns:
        A list of conversation-history records.
    """
    history_file = Config.get_conversation_history_file(conversation_name)

    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[WARN] Failed to load conversation history: {e}")
            return []
    return []


def _dedupe_consecutive(
    history: list[dict[str, any]],
) -> list[dict[str, any]]:
    """Remove adjacent records with an identical role and content.

    Keeps the first occurrence (with its original timestamp). This makes the
    history idempotent against repeated writes, such as a SubAgent applying
    the same edit_file change more than once.
    """
    deduped: list[dict[str, any]] = []
    for record in history:
        if deduped:
            last = deduped[-1]
            if (
                last.get("role") == record.get("role")
                and last.get("content") == record.get("content")
            ):
                # Identical adjacent record; skip the duplicate.
                continue
        deduped.append(record)
    return deduped


def save_conversation_history(
    new_history: list[dict[str, any]], conversation_name: str | None = None
) -> None:
    """Save new conversation-history records.

    Args:
        new_history: Records to save.
        conversation_name: Conversation name, or None for the default history.
    """
    try:
        history_file = Config.get_conversation_history_file(conversation_name)

        # Load the existing history first.
        existing_history = load_conversation_history(conversation_name)

        # Identify new records by role and content to avoid duplicates.
        saved_contents = {(h.get("role"), h.get("content")) for h in existing_history}

        # Preserve existing records and append new records.
        merged_history = existing_history.copy()
        for item in new_history:
            key = (item.get("role"), item.get("content"))
            if key not in saved_contents:
                merged_history.append(item)

        # Drop adjacent exact duplicates that may come from repeated
        # edit_file writes to the history file itself.
        merged_history = _dedupe_consecutive(merged_history)

        # Keep only the 100 most recent records.
        if len(merged_history) > 100:
            merged_history = merged_history[-100:]

        # Ensure the parent directory exists.
        os.makedirs(os.path.dirname(history_file), exist_ok=True)
        with open(history_file, "w", encoding="utf-8") as f:
            json.dump(merged_history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[WARN] Failed to save conversation history: {e}")


def add_to_history(
    history: list[dict[str, any]], role: str, content: any
) -> list[dict[str, any]]:
    """Append a message to the history and keep the latest 100 records.

    Idempotent for consecutive duplicates: appending the same role and
    content as the last record is a no-op, so repeated processing of one
    message cannot inflate the history.
    """
    content_str = content if isinstance(content, str) else str(content)

    # Skip when the last record is an exact match (idempotency guard).
    if history:
        last = history[-1]
        if last.get("role") == role and last.get("content") == content_str:
            return history

    history.append(
        {
            "role": role,
            "content": content_str,
            "timestamp": datetime.now().isoformat(),
        }
    )
    # Keep only the 100 most recent records.
    if len(history) > 100:
        history = history[-100:]
    return history


__all__ = [
    "has_conversation_history",
    "load_conversation_history",
    "save_conversation_history",
    "add_to_history",
]
