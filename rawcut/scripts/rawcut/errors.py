"""Structured errors. Every failure the CLI reports carries a stable code and a hint."""
from __future__ import annotations


class StudioError(Exception):
    """A structured, user-reportable error.

    code    stable machine-readable identifier (E_*)
    message human-readable statement of what went wrong
    hint    what to do about it
    details optional dict with evidence (paths, stderr tail, ...)
    """

    def __init__(self, code: str, message: str, hint: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details or {}

    def to_dict(self) -> dict:
        d = {"error": self.code, "message": self.message}
        if self.hint:
            d["hint"] = self.hint
        if self.details:
            d["details"] = self.details
        return d

    def __str__(self) -> str:  # pragma: no cover - formatting only
        s = f"[{self.code}] {self.message}"
        if self.hint:
            s += f"\n  hint: {self.hint}"
        for k in ("errors", "problems", "stderr_tail"):
            if self.details.get(k):
                s += "\n  " + "\n  ".join(str(x) for x in list(self.details[k])[:5])
        return s


# Error codes (kept here so docs and tests can reference them)
E_TOOL_MISSING = "E_TOOL_MISSING"
E_PATH_UNSAFE = "E_PATH_UNSAFE"
E_NOT_FOUND = "E_NOT_FOUND"
E_PROJECT_AMBIGUOUS = "E_PROJECT_AMBIGUOUS"
E_MEDIA_DECODE = "E_MEDIA_DECODE"
E_MISSING_MEDIA = "E_MISSING_MEDIA"
E_VALIDATION = "E_VALIDATION"
E_RENDER = "E_RENDER"
E_EXISTS = "E_EXISTS"
E_TIMEOUT = "E_TIMEOUT"
E_PROCESS = "E_PROCESS"
E_STATE = "E_STATE"
E_PERMISSION = "E_PERMISSION"
E_PROTECTED = "E_PROTECTED"
