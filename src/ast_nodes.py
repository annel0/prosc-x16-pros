from dataclasses import dataclass, field
from typing import Optional, List, Any


# ── Types ────────────────────────────────────────────────────────────────────

@dataclass
class CType:
    base: str          # 'int' | 'char' | 'void' | 'unsigned'
    unsigned: bool = False
    ptr_depth: int = 0
    array_sizes: List[int] = field(default_factory=list)

    def deref(self) -> 'CType':
        if self.array_sizes:
            return CType(self.base, self.unsigned, self.ptr_depth,
                         self.array_sizes[1:])
        return CType(self.base, self.unsigned, self.ptr_depth - 1)

    def sizeof(self) -> int:
        if self.array_sizes:
            inner = CType(self.base, self.unsigned, self.ptr_depth,
                          self.array_sizes[1:])
            return self.array_sizes[0] * inner.sizeof()
        if self.ptr_depth > 0:
            return 2
        return 1 if self.base == 'char' else 2

    def is_ptr(self) -> bool:
        return self.ptr_depth > 0 or bool(self.array_sizes)

    def is_char(self) -> bool:
        return self.base == 'char' and self.ptr_depth == 0 and not self.array_sizes

    def __str__(self):
        s = ('unsigned ' if self.unsigned else '') + self.base
        s += '*' * self.ptr_depth
        for sz in self.array_sizes:
            s += f'[{sz}]'
        return s


# ── Declarations ─────────────────────────────────────────────────────────────

@dataclass
class Param:
    type: CType
    name: str


@dataclass
class FuncDecl:
    ret_type: CType
    name: str
    params: List[Param]
    body: Optional['Block']   # None = forward declaration
    is_extern: bool = False


@dataclass
class GlobalVar:
    type: CType
    name: str
    init: Optional[Any] = None   # int literal or string literal (bytes)
    is_extern: bool = False


@dataclass
class Program:
    decls: List[Any]  # FuncDecl | GlobalVar


# ── Statements ───────────────────────────────────────────────────────────────

@dataclass
class Block:
    stmts: List[Any]

@dataclass
class VarDecl:
    type: CType
    name: str
    init: Optional[Any] = None

@dataclass
class IfStmt:
    cond: Any
    then: Any
    else_: Optional[Any]

@dataclass
class WhileStmt:
    cond: Any
    body: Any

@dataclass
class ForStmt:
    init: Optional[Any]
    cond: Optional[Any]
    step: Optional[Any]
    body: Any

@dataclass
class ReturnStmt:
    expr: Optional[Any]

@dataclass
class BreakStmt:
    pass

@dataclass
class ContinueStmt:
    pass

@dataclass
class ExprStmt:
    expr: Any


# ── Expressions ──────────────────────────────────────────────────────────────

@dataclass
class IntLit:
    value: int

@dataclass
class StrLit:
    raw: str       # original string content (unescaped later)

@dataclass
class Var:
    name: str

@dataclass
class BinOp:
    op: str
    left: Any
    right: Any

@dataclass
class UnaryOp:
    op: str
    expr: Any
    prefix: bool = True

@dataclass
class Assign:
    op: str        # '=' '+=' etc.
    target: Any
    value: Any

@dataclass
class Call:
    name: str
    args: List[Any]

@dataclass
class Index:
    array: Any
    idx: Any

@dataclass
class Deref:
    expr: Any

@dataclass
class AddrOf:
    expr: Any

@dataclass
class Ternary:
    cond: Any
    then: Any
    else_: Any

@dataclass
class Cast:
    type: CType
    expr: Any
