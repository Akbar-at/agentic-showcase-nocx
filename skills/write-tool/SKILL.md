---
name: write-tool
description: Develop and register a Python tool for the DeepAgents application when its existing tools do not meet a user requirement. Use for requests to add a new capability implemented as a tool function.
---

# Tool Writer

Use this workflow to design, implement, and validate a new native application tool.

## 1. Plan before coding

Clarify the requested behavior, inputs, outputs, and edge cases. Design a snake_case tool name, type-annotated parameters, a string return value, and a docstring that explains the function and its parameters. Plan the core logic, error handling, and any performance considerations.

## 2. Implement the tool

Add the function to `src/Financial_Agent/tools/tools.py` using the existing `@tool` pattern:

```python
@tool
def your_tool_name(param1: str = "default", param2: int = 10) -> str:
    """Describe the tool's behavior.

    Args:
        param1: Description of the first parameter.
        param2: Description of the second parameter.
    """
    # Implement the tool's behavior.
    return "Tool result"
```

Follow these conventions:

- Use the `@tool` decorator.
- Use the function name as the tool name, in snake_case.
- Add type annotations to all parameters and return a `str`.
- Document the behavior and parameters in the docstring.
- Prefer structured text such as JSON or a table when it improves usability.
- Register the tool through the repository's existing registry if automatic discovery does not cover it.

## 3. Validate the implementation

Check syntax, confirm the registry can discover the function, and exercise the tool with representative inputs, including relevant edge cases. Handle errors clearly and return a useful message when an operation cannot be completed.

Restart the running Agent instance if it does not reload the newly registered tool.

## Example tool shapes

### Data lookup

```python
@tool
def query_database(query: str) -> str:
    """Query a configured database.

    Args:
        query: A supported query or record identifier.
    """
    # Add the repository-specific lookup implementation.
    return "Query result"
```

### Calculation

```python
@tool
def calculate(expression: str) -> str:
    """Evaluate a supported arithmetic expression.

    Args:
        expression: An arithmetic expression such as "2 * 3 + 5".
    """
    # Use a restricted parser or a vetted calculator implementation.
    return "Calculation result"
```

### File processing

```python
@tool
def process_file(file_path: str, operation: str = "read") -> str:
    """Process a file using a supported operation.

    Args:
        file_path: Path to the file.
        operation: Supported operation, such as read, write, or analyze.
    """
    # Add the repository-specific file operation.
    return "Processing result"
```

## Example plan: password generator

Before implementation, specify a password length, whether special characters are included, and how invalid input is handled. Use a cryptographically secure random source for passwords:

```python
@tool
def generate_password(length: int = 12, include_special: bool = True) -> str:
    """Generate a random password.

    Args:
        length: Password length, defaulting to 12.
        include_special: Whether to include special characters.
    """
    import secrets
    import string

    if length < 1:
        return "Password length must be greater than zero."

    characters = string.ascii_letters + string.digits
    if include_special:
        characters += "!@#$%^&*"

    return "".join(secrets.choice(characters) for _ in range(length))
```

## Review checklist

- Avoid destructive operations and arbitrary code execution.
- Validate user-controlled input.
- Handle expected failures and provide a clear result.
- Avoid blocking operations when possible.
- Keep descriptions and parameter documentation complete.
- Test the new tool after adding it.

## Troubleshooting

**The tool does not appear in the available tool list.** Confirm that it uses `@tool`, has a valid name and annotations, and is reachable through the tool registry. Restart the Agent if required.

**How do I remove a tool?** Remove its function from `src/Financial_Agent/tools/tools.py` and update any explicit registry or references that depend on it.

**Can a tool call an external API?** Yes. Use the repository's configured credentials and handle timeouts, network errors, and invalid responses.
