"""
Simple C preprocessor for prosc.
Handles: #include, #define NAME (flag), #ifdef, #ifndef, #else, #endif.
#define NAME value lines are passed through to the lexer unchanged.
"""

import re
from pathlib import Path


class PreprocessError(Exception):
    pass


_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*([<"])([^>"]+)[>"]\s*(?://.*)?$')


def expand_includes(src: str, source_path: str, include_dirs: list[str]) -> str:
    """Recursively inline C include files.

    Quoted includes search relative to the including file first. Angle-bracket
    includes search only the configured include directories. Recursive include
    cycles are rejected with a readable path chain.
    """
    include_roots = [Path(path).resolve() for path in include_dirs]

    def _expand(text: str, current_path: Path, stack: list[Path]) -> str:
        output = []
        for line_number, line in enumerate(text.splitlines(), 1):
            match = _INCLUDE_RE.match(line)
            if not match:
                output.append(line)
                continue

            delimiter, include_name = match.groups()
            candidates = []
            if delimiter == '"':
                candidates.append(current_path.parent / include_name)
            candidates.extend(root / include_name for root in include_roots)
            included_path = next((p.resolve() for p in candidates if p.is_file()), None)
            if included_path is None:
                raise PreprocessError(
                    f"{current_path}:{line_number}: include file not found: {include_name}")
            if included_path in stack:
                chain = ' -> '.join(str(path) for path in [*stack, included_path])
                raise PreprocessError(f"recursive include cycle: {chain}")

            try:
                included_src = included_path.read_text(encoding='utf-8', errors='replace')
            except OSError as exc:
                raise PreprocessError(f"cannot read include {included_path}: {exc}") from exc
            output.append(_expand(included_src, included_path, [*stack, included_path]))
        return '\n'.join(output)

    resolved_source = Path(source_path).resolve()
    return _expand(src, resolved_source, [resolved_source])


def preprocess(src: str) -> str:
    """
    Process conditional compilation directives.

    - #define NAME          → adds NAME to defined set (line removed from output)
    - #define NAME value    → passes through unchanged (lexer handles it)
    - #ifdef NAME           → activates/deactivates following block
    - #ifndef NAME          → activates/deactivates following block
    - #else                 → flips current block state
    - #endif                → ends current block
    """
    defined_macros: set = set()
    stack: list = []        # list of bool: is current level active?
    output_lines: list = []

    def _all_active() -> bool:
        return not stack or all(stack)

    for line in src.splitlines():
        stripped = line.strip()

        if stripped.startswith('#define'):
            parts = stripped.split(None, 2)   # ['#define', 'NAME', 'value?']
            if len(parts) == 2:
                # #define NAME  (no value → flag macro)
                if _all_active():
                    defined_macros.add(parts[1])
                # Don't emit the line — it was a flag-only define
            else:
                # #define NAME value → keep for lexer, but also register as defined flag
                if _all_active():
                    defined_macros.add(parts[1])
                    output_lines.append(line)

        elif stripped.startswith('#ifdef'):
            parts = stripped.split()
            name = parts[1] if len(parts) > 1 else ''
            stack.append(name in defined_macros)

        elif stripped.startswith('#ifndef'):
            parts = stripped.split()
            name = parts[1] if len(parts) > 1 else ''
            stack.append(name not in defined_macros)

        elif stripped.startswith('#else'):
            if stack:
                stack[-1] = not stack[-1]

        elif stripped.startswith('#endif'):
            if stack:
                stack.pop()

        else:
            if _all_active():
                output_lines.append(line)

    return '\n'.join(output_lines)
