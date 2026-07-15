"""Minimal, deliberately-scoped YAML serializer.

We avoid a PyYAML dependency because the data we emit is fully controlled by
this codebase: plain scalars, string lists, and at most a couple of levels of
nested dicts (services -> service -> environment/healthcheck). There are no
anchors, no block scalars, and no arbitrary user-authored free text — every
raw string that reaches `dump()` originates from catalog.py or validated
int/str inputs in wizard.py.

The one real risk is under-quoting scalars that contain YAML-significant
characters (':', '$', '{', '}', '#', ...) — e.g. "${VAR:-default}" or
"postgresql://user:pass@host:5432/db". `_needs_quoting` is intentionally
conservative: it quotes anything that isn't obviously a bare word.
"""

from typing import Any, List

_BOOL_NULL_LOOKALIKES = {
    "true", "false", "yes", "no", "on", "off", "null", "~", "none",
}
_UNSAFE_CHARS = set(":#{}[],&*!|>'\"%@`\\")
_LEADING_UNSAFE = set("-?:,[]{}#&*!|>'\"%@`")


def dump(document: dict) -> str:
    lines: List[str] = []
    _dump_mapping(document, indent=0, lines=lines)
    return "\n".join(lines) + "\n"


def _dump_mapping(mapping: dict, indent: int, lines: List[str]) -> None:
    pad = "  " * indent
    for key, value in mapping.items():
        if isinstance(value, dict):
            if not value:
                lines.append(f"{pad}{key}: {{}}")
            else:
                lines.append(f"{pad}{key}:")
                _dump_mapping(value, indent + 1, lines)
        elif isinstance(value, (list, tuple)):
            if not value:
                lines.append(f"{pad}{key}: []")
            else:
                lines.append(f"{pad}{key}:")
                _dump_sequence(list(value), indent + 1, lines)
        else:
            lines.append(f"{pad}{key}: {_scalar(value)}")


def _dump_sequence(sequence: list, indent: int, lines: List[str]) -> None:
    pad = "  " * indent
    for item in sequence:
        if isinstance(item, dict):
            item_lines: List[str] = []
            _dump_mapping(item, indent + 1, item_lines)
            inner_pad = "  " * (indent + 1)
            first = item_lines[0]
            assert first.startswith(inner_pad)
            lines.append(f"{pad}- {first[len(inner_pad):]}")
            lines.extend(item_lines[1:])
        elif isinstance(item, (list, tuple)):
            raise TypeError("nested sequences are not supported by this writer")
        else:
            lines.append(f"{pad}- {_scalar(item)}")


def _scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return _quote(value) if _needs_quoting(value) else value
    raise TypeError(f"unsupported scalar type for YAML output: {type(value)!r}")


def _needs_quoting(s: str) -> bool:
    if s == "":
        return True
    if s != s.strip():
        return True
    if s.lower() in _BOOL_NULL_LOOKALIKES:
        return True
    try:
        float(s)
        return True
    except ValueError:
        pass
    if s[0] in _LEADING_UNSAFE:
        return True
    if any(c in _UNSAFE_CHARS for c in s):
        return True
    return False


def _quote(s: str) -> str:
    escaped = s.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
