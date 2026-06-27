from dataclasses import dataclass, field
from typing import Optional, List, Any


# ── Types ────────────────────────────────────────────────────────────────────

@dataclass
class CType:
    base: str          # 'int' | 'char' | 'void' | 'unsigned' | 'long' | 'struct' | 'union'
    unsigned: bool = False
    ptr_depth: int = 0
    array_sizes: List[int] = field(default_factory=list)
    struct_name: str = ''   # only used when base == 'struct' or 'union'
    # Function pointer support
    is_fnptr: bool = False
    fn_ret: Optional['CType'] = None
    fn_params: Optional[List['CType']] = None

    def deref(self) -> 'CType':
        if self.array_sizes:
            return CType(self.base, self.unsigned, self.ptr_depth,
                         self.array_sizes[1:], self.struct_name)
        return CType(self.base, self.unsigned, self.ptr_depth - 1,
                     [], self.struct_name)

    def sizeof(self) -> int:
        if self.is_fnptr:
            return 2   # near 16-bit pointer
        if self.array_sizes:
            inner = CType(self.base, self.unsigned, self.ptr_depth,
                          self.array_sizes[1:], self.struct_name)
            return self.array_sizes[0] * inner.sizeof()
        if self.ptr_depth > 0:
            return 2
        if self.base in ('struct', 'union'):
            return 0   # resolved at codegen time via _struct_sizeof
        if self.base == 'char':
            return 1
        if self.base == 'long':
            return 4
        return 2

    def is_ptr(self) -> bool:
        return self.is_fnptr or self.ptr_depth > 0 or bool(self.array_sizes)

    def is_char(self) -> bool:
        return self.base == 'char' and self.ptr_depth == 0 and not self.array_sizes and not self.is_fnptr

    def __str__(self):
        if self.is_fnptr:
            ret = str(self.fn_ret) if self.fn_ret else 'void'
            params = ', '.join(str(p) for p in (self.fn_params or []))
            return f'{ret} (*)({params})'
        if self.base in ('struct', 'union') and self.struct_name:
            s = f'{self.base} {self.struct_name}'
        else:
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


@dataclass
class DoWhileStmt:
    body: Any
    cond: Any

@dataclass
class CaseClause:
    value: Any   # None = default

@dataclass
class SwitchStmt:
    expr: Any
    cases: list  # list of (CaseClause, list[stmt])

@dataclass
class GotoStmt:
    label: str

@dataclass
class LabelStmt:
    label: str
    stmt: Any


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
class IndirectCall:
    ptr_expr: Any    # expression yielding the function pointer value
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

@dataclass
class SizeofExpr:
    operand: Any   # CType or expression

@dataclass
class FieldAccess:
    obj: Any
    field: str

@dataclass
class InitList:
    items: list   # list of expressions or nested InitList
