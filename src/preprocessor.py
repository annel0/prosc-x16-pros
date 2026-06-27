"""
Simple C preprocessor for prosc.
Handles: #define NAME (flag), #ifdef, #ifndef, #else, #endif.
#define NAME value lines are passed through to the lexer unchanged.
"""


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
