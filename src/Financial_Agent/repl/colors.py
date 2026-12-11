"""
REPL color utilities

Provides shared ANSI color support for command-line output.
"""


import os

# Honor the NO_COLOR convention (https://no-color.org/). When the variable
# is set to any non-empty value, every styling helper returns plain text so
# piped output and non-ANSI consoles stay free of escape-sequence residue.
_COLOR_ENABLED = not os.environ.get("NO_COLOR")


class Colors:
    """ANSI color-code helpers."""

    # Reset and emphasis styles.
    RESET = "\033[0m"
    BOLD = "\033[1m"

    # Standard colors (30-37).
    BLACK = 30
    RED = 31
    GREEN = 32
    YELLOW = 33
    BLUE = 34
    PURPLE = 35
    CYAN = 36
    WHITE = 37

    # Bright colors (90-97).
    BRIGHT_BLACK = 90
    BRIGHT_RED = 91
    BRIGHT_GREEN = 92
    BRIGHT_YELLOW = 93
    BRIGHT_BLUE = 94
    BRIGHT_PURPLE = 95
    BRIGHT_CYAN = 96
    BRIGHT_WHITE = 97

    @classmethod
    def color(cls, color_code: int, text: str) -> str:
        """Apply an ANSI color code to text.

        Args:
            color_code: ANSI color code, such as Colors.GREEN.
            text: Text to color.

        Returns:
            Text wrapped in ANSI color codes, or plain text when NO_COLOR
            is set.
        """
        if not _COLOR_ENABLED:
            return text
        return f"\033[{color_code}m{text}\033[0m"

    @classmethod
    def styled(cls, color_code: int, text: str, bold: bool = False) -> str:
        """Apply a color code and optional bold emphasis to text.

        Args:
            color_code: ANSI color code, such as Colors.BRIGHT_CYAN.
            text: Text to style.
            bold: Whether to add bold emphasis.

        Returns:
            Text wrapped in the combined ANSI codes, or plain text when
            NO_COLOR is set.
        """
        if not _COLOR_ENABLED:
            return text
        # Combine numeric SGR parameters ("1" for bold). Do NOT use the
        # Colors.BOLD escape string here: embedding a full escape sequence
        # inside another produces a broken sequence such as
        # "\033[\033[1m;96m", which terminals render as literal "[;96m".
        codes = f"1;{color_code}" if bold else f"{color_code}"
        return f"\033[{codes}m{text}\033[0m"

    @classmethod
    def bold(cls, text: str) -> str:
        """Return bold text."""
        return f"{cls.BOLD}{text}{cls.RESET}"

    @classmethod
    def green(cls, text: str) -> str:
        """Return green text."""
        return cls.color(cls.GREEN, text)

    @classmethod
    def red(cls, text: str) -> str:
        """Return red text."""
        return cls.color(cls.RED, text)

    @classmethod
    def yellow(cls, text: str) -> str:
        """Return yellow text."""
        return cls.color(cls.YELLOW, text)

    @classmethod
    def cyan(cls, text: str) -> str:
        """Return cyan text."""
        return cls.color(cls.CYAN, text)

    @classmethod
    def blue(cls, text: str) -> str:
        """Return blue text."""
        return cls.color(cls.BLUE, text)

    @classmethod
    def bright_green(cls, text: str) -> str:
        """Return bright green text."""
        return cls.color(cls.BRIGHT_GREEN, text)

    @classmethod
    def bright_red(cls, text: str) -> str:
        """Return bright red text."""
        return cls.color(cls.BRIGHT_RED, text)

    @classmethod
    def bright_yellow(cls, text: str) -> str:
        """Return bright yellow text."""
        return cls.color(cls.BRIGHT_YELLOW, text)

    @classmethod
    def bright_cyan(cls, text: str) -> str:
        """Return bright cyan text."""
        return cls.color(cls.BRIGHT_CYAN, text)

    @classmethod
    def bright_white(cls, text: str) -> str:
        """Return bright white text."""
        return cls.color(cls.BRIGHT_WHITE, text)


class Icons:
    """Common terminal icons."""

    SUCCESS = "✓"
    ERROR = "✗"
    WARNING = "⚠"
    INFO = "ℹ"
    USER = "👤"
    AGENT = "🤖"
    TOOL = "🔧"
    LOADING = "◐"


class Formatters:
    """Common terminal formatters."""

    SEPARATOR = "─" * 80
    DOUBLE_SEPARATOR = "═" * 80

    @classmethod
    def header(cls, text: str) -> str:
        """Format a heading with separator lines."""
        return (
            f"\n{Colors.color(Colors.BRIGHT_BLACK, cls.SEPARATOR)}\n"
            f"{Colors.styled(Colors.BRIGHT_CYAN, text, bold=True)}\n"
            f"{Colors.color(Colors.BRIGHT_BLACK, cls.SEPARATOR)}"
        )

    @classmethod
    def section(cls, text: str) -> str:
        """Format a section heading."""
        return f"\n{Colors.styled(Colors.BRIGHT_YELLOW, text, bold=True)}"

    @classmethod
    def success(cls, text: str) -> str:
        """Format a success message."""
        return Colors.bright_green(f"{Icons.SUCCESS} {text}")

    @classmethod
    def error(cls, text: str) -> str:
        """Format an error message."""
        return Colors.bright_red(f"{Icons.ERROR} {text}")

    @classmethod
    def warning(cls, text: str) -> str:
        """Format a warning message."""
        return Colors.bright_yellow(f"{Icons.WARNING} {text}")

    @classmethod
    def info(cls, text: str) -> str:
        """Format an informational message."""
        return Colors.bright_cyan(f"{Icons.INFO} {text}")


__all__ = ["Colors", "Icons", "Formatters"]
