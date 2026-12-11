"""UTF-8 encoding hardening for subprocess execution on Windows.

Problem
-------
The deepagents/langchain file-search middleware invokes ripgrep through
``subprocess.run(text=True)`` without an explicit ``encoding``. On Windows
with a GBK/CP936 locale, ripgrep's UTF-8 output then raises
``UnicodeDecodeError: 'gbk' codec can't decode byte ...`` and the tool call
crashes.

The first fix patched ``site-packages`` directly, but that patch is lost
whenever the virtual environment is rebuilt. This module applies the same
hardening at application startup so it survives venv rebuilds.

What it does
------------
1. ``apply_subprocess_utf8_patch()`` wraps ``subprocess.Popen.__init__`` so
   that text-mode (``text=True`` / ``universal_newlines=True``) calls with no
   explicit encoding default to UTF-8 with ``errors="replace"``. This fixes
   the parent-side decoding of child output.
2. ``apply_child_process_env()`` sets ``PYTHONIOENCODING=utf-8`` and
   ``PYTHONUTF8=1`` (with ``setdefault`` so user overrides win) so any child
   Python processes emit UTF-8 on their stdio and run in UTF-8 mode.

Both operations are idempotent.
"""

import os
import subprocess

_applied = False


def apply_child_process_env() -> None:
    """Make child processes inherit UTF-8 stdio settings.

    Uses ``setdefault`` so values already provided by the user are kept.
    """
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")


def apply_subprocess_utf8_patch() -> None:
    """Default text-mode subprocess decoding to UTF-8/replace.

    Only keyword usage of ``text``/``universal_newlines`` is intercepted,
    which is how the affected call sites invoke Popen. Calls that already
    pass ``encoding`` are left untouched.
    """
    global _applied
    if _applied:
        return

    original_init = subprocess.Popen.__init__

    def _utf8_aware_init(self, *args, **kwargs):
        # Only patch text mode without an explicit encoding.
        if (kwargs.get("text") or kwargs.get("universal_newlines")) and kwargs.get(
            "encoding"
        ) is None:
            kwargs["encoding"] = "utf-8"
            if kwargs.get("errors") is None:
                kwargs["errors"] = "replace"
        original_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = _utf8_aware_init
    _applied = True


def apply_all() -> None:
    """Apply the child-process environment and the Popen patch together."""
    apply_child_process_env()
    apply_subprocess_utf8_patch()


__all__ = [
    "apply_child_process_env",
    "apply_subprocess_utf8_patch",
    "apply_all",
]
