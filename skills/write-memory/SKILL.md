---
name: write-memory
description: Store user-provided preferences and non-sensitive facts in a structured, persistent memory file. Use when a user explicitly asks the agent to remember or save information for future conversations.
---

# Save a User Memory

Use this workflow when the user asks you to remember something. Confirm the exact information to be saved before writing it, even when the request sounds clear. Never store passwords, API keys, government ID numbers, payment-card details, or other sensitive credentials.

## Workflow

1. Identify the information the user wants retained.
2. Ask the user to confirm the exact detail to save and explain the selected memory file.
3. Choose a file under `/memories/` based on the information:
   - `/memories/user_info.txt` for a name, contact details, or location.
   - `/memories/preferences.txt` for response style or other preferences.
   - `/memories/project_context.txt` for ongoing project context.
4. Store the information as clear key-value pairs or a short labeled list.
5. Use `write_file` to save the memory under `/memories/`.
6. Confirm what was saved and identify the file.

Example memory format:

```text
Email: john@example.com
City: Shanghai
Response preferences: concise, no emoji, avoid unnecessary detail
```

## Example

When a user says, "Remember that my name is Alex and I prefer tea," confirm the two details and the target file before writing:

```python
write_file(
    file_path="/memories/user_info.txt",
    content="Name: Alex\nPreference: tea"
)
```

Then confirm that the information was saved for future conversations.

## Related capability

This skill covers writing memories. A future `read-memory` skill could provide a complementary retrieval workflow. Memory files under `/memories/` are intended to persist across conversations.
