"""
REPL logging and output utilities

Provide consistent log printing and formatted output.
"""

from enum import Enum


class LogLevel(Enum):
    """Log severity levels."""

    INFO = "INFO"
    WARN = "WARN"
    ERROR = "ERROR"


def log(level: LogLevel, text: str) -> None:
    """Print a consistently formatted log message.

    Args:
        level: Log severity level.
        text: Message to print.
    """
    from Financial_Agent.repl.colors import Colors

    if level == LogLevel.INFO:
        prefix = Colors.color(Colors.BRIGHT_CYAN, "[INFO]")
    elif level == LogLevel.WARN:
        prefix = Colors.color(Colors.BRIGHT_YELLOW, "[WARN]")
    else:
        prefix = Colors.color(Colors.BRIGHT_RED, "[ERROR]")

    print(f"{prefix} {text}")


def separator(length: int = 80) -> None:
    """Print a horizontal separator.

    Args:
        length: Number of characters in the separator.
    """
    from Financial_Agent.repl.colors import Colors

    print(Colors.color(Colors.BRIGHT_BLACK, "─" * length))


def header(text: str, length: int = 80) -> None:
    """Print a heading between separator lines.

    Args:
        text: Heading text.
        length: Number of characters in each separator.
    """
    from Financial_Agent.repl.colors import Colors

    print()
    separator(length)
    print(Colors.color(Colors.BRIGHT_CYAN, Colors.bold(text)))
    separator(length)


# Convenience functions
def info(text: str) -> None:
    """Print an informational message."""
    log(LogLevel.INFO, text)


def warning(text: str) -> None:
    """Print a warning message."""
    log(LogLevel.WARN, text)


def error(text: str) -> None:
    """Print an error message."""
    log(LogLevel.ERROR, text)
