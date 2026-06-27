import re
from enum import Enum, auto
from dataclasses import dataclass
from typing import Any


class TT(Enum):
    INT_LIT = auto(); STR_LIT = auto(); CHAR_LIT = auto(); IDENT = auto()
    KW_INT = auto(); KW_CHAR = auto(); KW_VOID = auto(); KW_UNSIGNED = auto()
    KW_IF = auto(); KW_ELSE = auto(); KW_WHILE = auto(); KW_FOR = auto()
    KW_RETURN = auto(); KW_BREAK = auto(); KW_CONTINUE = auto()
    KW_CONST = auto(); KW_STATIC = auto(); KW_EXTERN = auto()
    KW_DO = auto(); KW_SWITCH = auto(); KW_CASE = auto(); KW_DEFAULT = auto()
    KW_ENUM = auto(); KW_GOTO = auto()
    KW_SIZEOF = auto(); KW_TYPEDEF = auto(); KW_STRUCT = auto(); KW_UNION = auto()
    KW_LONG = auto()
    PLUS = auto(); MINUS = auto(); STAR = auto(); SLASH = auto(); PERCENT = auto()
    AMP = auto(); PIPE = auto(); CARET = auto(); TILDE = auto(); BANG = auto()
    LT = auto(); GT = auto(); EQ = auto()
    PLUSEQ = auto(); MINUSEQ = auto(); STAREQ = auto(); SLASHEQ = auto(); PERCENTEQ = auto()
    LSHIFTEQ = auto(); RSHIFTEQ = auto(); AMPEQ = auto(); PIPEEQ = auto(); CARETEQ = auto()
    EQEQ = auto(); NEQ = auto(); LEQ = auto(); GEQ = auto()
    LSHIFT = auto(); RSHIFT = auto()
    AMPAMP = auto(); PIPEPIPE = auto()
    PLUSPLUS = auto(); MINUSMINUS = auto()
    ARROW = auto(); DOT = auto(); QUESTION = auto(); COLON = auto()
    SEMI = auto(); COMMA = auto()
    LPAREN = auto(); RPAREN = auto()
    LBRACE = auto(); RBRACE = auto()
    LBRACKET = auto(); RBRACKET = auto()
    EOF = auto()


KEYWORDS = {
    'int': TT.KW_INT, 'char': TT.KW_CHAR, 'void': TT.KW_VOID,
    'unsigned': TT.KW_UNSIGNED, 'if': TT.KW_IF, 'else': TT.KW_ELSE,
    'while': TT.KW_WHILE, 'for': TT.KW_FOR, 'return': TT.KW_RETURN,
    'break': TT.KW_BREAK, 'continue': TT.KW_CONTINUE,
    'const': TT.KW_CONST, 'static': TT.KW_STATIC, 'extern': TT.KW_EXTERN,
    'do': TT.KW_DO, 'switch': TT.KW_SWITCH, 'case': TT.KW_CASE,
    'default': TT.KW_DEFAULT, 'enum': TT.KW_ENUM, 'goto': TT.KW_GOTO,
    'sizeof': TT.KW_SIZEOF, 'typedef': TT.KW_TYPEDEF,
    'struct': TT.KW_STRUCT, 'union': TT.KW_UNION,
    'long': TT.KW_LONG,
}


@dataclass
class Token:
    type: TT
    value: Any
    line: int


class LexError(Exception):
    pass


def _unescape(s: str) -> bytes:
    result = []
    i = 0
    while i < len(s):
        if s[i] == '\\' and i + 1 < len(s):
            c = s[i + 1]
            i += 2
            result.append({'n': 10, 't': 9, 'r': 13, '0': 0, '\\': 92,
                           "'": 39, '"': 34, 'a': 7, 'b': 8}.get(c, ord(c)))
        else:
            result.append(ord(s[i]))
            i += 1
    return bytes(result)


def tokenize(src: str) -> list[Token]:
    tokens = []
    i = 0
    line = 1
    defines: dict[str, int] = {}   # simple integer #define constants

    while i < len(src):
        # Skip whitespace
        if src[i] in ' \t\r':
            i += 1
            continue
        if src[i] == '\n':
            line += 1
            i += 1
            continue

        # Line comment
        if src[i:i+2] == '//':
            while i < len(src) and src[i] != '\n':
                i += 1
            continue

        # Block comment
        if src[i:i+2] == '/*':
            i += 2
            while i < len(src) and src[i:i+2] != '*/':
                if src[i] == '\n':
                    line += 1
                i += 1
            i += 2
            continue

        # Preprocessor directive
        if src[i] == '#':
            j = i + 1
            while j < len(src) and src[j] in ' \t':
                j += 1
            m = re.match(r'define\s+([A-Za-z_]\w*)\s+(.+)', src[j:])
            if m:
                name = m.group(1)
                val_str = m.group(2)
                val_str = re.sub(r'/\*.*?\*/', '', val_str)
                val_str = val_str.split('//')[0].strip()
                try:
                    defines[name] = int(val_str, 0)
                except ValueError:
                    pass
            while i < len(src) and src[i] != '\n':
                i += 1
            continue

        # String literal
        if src[i] == '"':
            j = i + 1
            while j < len(src) and src[j] != '"':
                if src[j] == '\\':
                    j += 1
                j += 1
            raw = src[i+1:j]
            tokens.append(Token(TT.STR_LIT, raw, line))
            i = j + 1
            continue

        # Char literal
        if src[i] == "'":
            j = i + 1
            if src[j] == '\\':
                j += 1
            j += 1
            raw = src[i+1:j]
            val = _unescape(raw)[0]
            tokens.append(Token(TT.CHAR_LIT, val, line))
            i = j + 1  # skip closing '
            continue

        # Number literal
        m = re.match(r'0[xX][0-9a-fA-F]+|0[0-7]*|[1-9][0-9]*', src[i:])
        if m:
            s = m.group()
            val = int(s, 0)
            tokens.append(Token(TT.INT_LIT, val, line))
            i += len(s)
            continue

        # Identifier, keyword, or #define constant
        m = re.match(r'[A-Za-z_]\w*', src[i:])
        if m:
            word = m.group()
            if word in defines:
                tokens.append(Token(TT.INT_LIT, defines[word], line))
            else:
                tt = KEYWORDS.get(word, TT.IDENT)
                tokens.append(Token(tt, word, line))
            i += len(word)
            continue

        # Two- and three-char operators
        two = src[i:i+2]
        three = src[i:i+3]
        matched = None
        for s, tt in [
            ('<<=' , TT.LSHIFTEQ), ('>>=' , TT.RSHIFTEQ),
            ('<<'  , TT.LSHIFT  ), ('>>'  , TT.RSHIFT  ),
            ('<='  , TT.LEQ     ), ('>='  , TT.GEQ     ),
            ('=='  , TT.EQEQ   ), ('!='  , TT.NEQ     ),
            ('&&'  , TT.AMPAMP ), ('||'  , TT.PIPEPIPE),
            ('++'  , TT.PLUSPLUS), ('--'  , TT.MINUSMINUS),
            ('->'  , TT.ARROW  ),
            ('+='  , TT.PLUSEQ ), ('-='  , TT.MINUSEQ ),
            ('*='  , TT.STAREQ ), ('/='  , TT.SLASHEQ ),
            ('%='  , TT.PERCENTEQ), ('&=' , TT.AMPEQ  ),
            ('|='  , TT.PIPEEQ ), ('^='  , TT.CARETEQ ),
        ]:
            if src[i:i+len(s)] == s:
                matched = (s, tt)
                break

        if matched:
            tokens.append(Token(matched[1], matched[0], line))
            i += len(matched[0])
            continue

        # Single-char operators
        single = {
            '+': TT.PLUS, '-': TT.MINUS, '*': TT.STAR, '/': TT.SLASH,
            '%': TT.PERCENT, '&': TT.AMP, '|': TT.PIPE, '^': TT.CARET,
            '~': TT.TILDE, '!': TT.BANG, '<': TT.LT, '>': TT.GT,
            '=': TT.EQ, ';': TT.SEMI, ',': TT.COMMA, '.': TT.DOT,
            '?': TT.QUESTION, ':': TT.COLON,
            '(': TT.LPAREN, ')': TT.RPAREN,
            '{': TT.LBRACE,  '}': TT.RBRACE,
            '[': TT.LBRACKET, ']': TT.RBRACKET,
        }
        if src[i] in single:
            tokens.append(Token(single[src[i]], src[i], line))
            i += 1
            continue

        raise LexError(f"Line {line}: unexpected character {src[i]!r}")

    tokens.append(Token(TT.EOF, None, line))
    return tokens
