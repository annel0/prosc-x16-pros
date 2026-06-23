from .ast_nodes import *
from .lexer import _unescape


class CodegenError(Exception):
    pass


class Codegen:
    def __init__(self, program: Program):
        self.program = program
        self.out = []          # asm lines
        self.data = []         # data section lines
        self._label_n = 0
        self._str_n = 0
        self._strings = {}     # raw -> label

        # Symbol tables
        self.globals: dict[str, GlobalVar] = {}
        self.funcs: dict[str, FuncDecl] = {}
        self.locals: dict[str, tuple[int, CType]] = {}  # name -> (bp_offset, type)
        self.local_size = 0

        # Loop context stack: (continue_label, break_label)
        self._loops: list[tuple[str, str]] = []

    # ── Helpers ──────────────────────────────────────────────────────────

    def emit(self, line: str = ''):
        self.out.append(line)

    def label(self) -> str:
        self._label_n += 1
        return f'__L{self._label_n}'

    def str_label(self, raw: str) -> str:
        if raw not in self._strings:
            lbl = f'__S{self._str_n}'
            self._str_n += 1
            self._strings[raw] = lbl
            # Encode bytes
            bs = _unescape(raw)
            byte_str = ', '.join(str(b) for b in bs) + ', 0'
            self.data.append(f'{lbl}: db {byte_str}')
        return self._strings[raw]

    def _sym_type(self, name: str) -> CType:
        if name in self.locals:
            return self.locals[name][1]
        if name in self.globals:
            return self.globals[name].type
        raise CodegenError(f"Unknown symbol: {name}")

    def _expr_type(self, expr) -> CType:
        if isinstance(expr, IntLit):
            return CType('int')
        if isinstance(expr, StrLit):
            return CType('char', ptr_depth=1)
        if isinstance(expr, Var):
            try:
                return self._sym_type(expr.name)
            except CodegenError:
                return CType('int')
        if isinstance(expr, Deref):
            t = self._expr_type(expr.expr)
            return t.deref()
        if isinstance(expr, AddrOf):
            t = self._expr_type(expr.expr)
            return CType(t.base, t.unsigned, t.ptr_depth + 1)
        if isinstance(expr, Index):
            t = self._expr_type(expr.array)
            return t.deref()
        if isinstance(expr, Cast):
            return expr.type
        if isinstance(expr, Call):
            f = self.funcs.get(expr.name)
            return f.ret_type if f else CType('int')
        if isinstance(expr, BinOp):
            if expr.op in ('==','!=','<','>','<=','>=','&&','||'):
                return CType('int')
            return self._expr_type(expr.left)
        return CType('int')

    def _sizeof_expr(self, expr) -> int:
        return self._expr_type(expr).sizeof()

    # ── Load address of lvalue into BX ───────────────────────────────────

    def _lvalue_addr(self, expr):
        if isinstance(expr, Var):
            name = expr.name
            if name in self.locals:
                off, typ = self.locals[name]
                self.emit(f'    lea bx, [bp{off:+d}]')
            elif name in self.globals:
                self.emit(f'    mov bx, _{name}')
            else:
                raise CodegenError(f"Unknown variable: {name}")
        elif isinstance(expr, Deref):
            self._emit_expr(expr.expr)
            self.emit('    mov bx, ax')
        elif isinstance(expr, Index):
            self._emit_expr(expr.array)
            self.emit('    push ax')
            self._emit_expr(expr.idx)
            # scale by element size
            t = self._expr_type(expr.array)
            esz = t.deref().sizeof()
            if esz == 2:
                self.emit('    shl ax, 1')
            elif esz > 2:
                self.emit(f'    mov cx, {esz}')
                self.emit('    mul cx')
            self.emit('    pop bx')
            self.emit('    add bx, ax')
        else:
            raise CodegenError(f"Not an lvalue: {type(expr).__name__}")

    # ── Emit expression, result in AX ────────────────────────────────────

    def _emit_expr(self, expr):
        if isinstance(expr, IntLit):
            self.emit(f'    mov ax, {expr.value & 0xFFFF}')

        elif isinstance(expr, StrLit):
            lbl = self.str_label(expr.raw)
            self.emit(f'    mov ax, {lbl}')

        elif isinstance(expr, Var):
            name = expr.name
            if name in self.locals:
                off, typ = self.locals[name]
                if typ.is_char() and not typ.array_sizes:
                    self.emit(f'    xor ah, ah')
                    self.emit(f'    mov al, [bp{off:+d}]')
                else:
                    self.emit(f'    mov ax, [bp{off:+d}]')
            elif name in self.globals:
                gv = self.globals[name]
                if gv.type.array_sizes:
                    self.emit(f'    mov ax, _{name}')   # array decays to pointer
                elif gv.type.is_char():
                    self.emit(f'    xor ah, ah')
                    self.emit(f'    mov al, [_{name}]')
                else:
                    self.emit(f'    mov ax, [_{name}]')
            elif name in self.funcs:
                self.emit(f'    mov ax, _{name}')
            else:
                raise CodegenError(f"Unknown identifier: {name}")

        elif isinstance(expr, StrLit):
            lbl = self.str_label(expr.raw)
            self.emit(f'    mov ax, {lbl}')

        elif isinstance(expr, AddrOf):
            self._lvalue_addr(expr.expr)
            self.emit('    mov ax, bx')

        elif isinstance(expr, Deref):
            self._emit_expr(expr.expr)
            t = self._expr_type(expr)
            if t.is_char():
                self.emit('    mov bx, ax')
                self.emit('    xor ah, ah')
                self.emit('    mov al, [bx]')
            else:
                self.emit('    mov bx, ax')
                self.emit('    mov ax, [bx]')

        elif isinstance(expr, Index):
            self._lvalue_addr(expr)
            t = self._expr_type(expr)
            if t.is_char():
                self.emit('    xor ah, ah')
                self.emit('    mov al, [bx]')
            else:
                self.emit('    mov ax, [bx]')

        elif isinstance(expr, Cast):
            self._emit_expr(expr.expr)
            if expr.type.is_char():
                self.emit('    and ax, 0xFF')

        elif isinstance(expr, Call):
            self._emit_call(expr)

        elif isinstance(expr, Assign):
            self._emit_assign(expr)

        elif isinstance(expr, UnaryOp):
            self._emit_unary(expr)

        elif isinstance(expr, BinOp):
            self._emit_binop(expr)

        elif isinstance(expr, Ternary):
            lelse = self.label()
            lend = self.label()
            self._emit_expr(expr.cond)
            self.emit('    test ax, ax')
            self.emit(f'    jz {lelse}')
            self._emit_expr(expr.then)
            self.emit(f'    jmp {lend}')
            self.emit(f'{lelse}:')
            self._emit_expr(expr.else_)
            self.emit(f'{lend}:')

        else:
            raise CodegenError(f"Unknown expr type: {type(expr).__name__}")

    def _emit_call(self, expr: Call):
        # Push args right-to-left
        for arg in reversed(expr.args):
            self._emit_expr(arg)
            self.emit('    push ax')
        self.emit(f'    call _{expr.name}')
        if expr.args:
            self.emit(f'    add sp, {len(expr.args) * 2}')

    def _emit_assign(self, expr: Assign):
        if expr.op == '=':
            self._emit_expr(expr.value)
            self.emit('    push ax')
            self._lvalue_addr(expr.target)
            self.emit('    pop ax')
        else:
            # compound: load current, apply op, store
            self._emit_expr(expr.target)
            self.emit('    push ax')
            self._emit_expr(expr.value)
            self.emit('    mov cx, ax')
            self.emit('    pop ax')
            op_map = {'+=': 'add', '-=': 'sub', '&=': 'and', '|=': 'or', '^=': 'xor'}
            if expr.op in op_map:
                self.emit(f'    {op_map[expr.op]} ax, cx')
            elif expr.op == '*=':
                self.emit('    imul cx')
            elif expr.op in ('/=', '%='):
                self.emit('    cwd')
                self.emit('    idiv cx')
                if expr.op == '%=':
                    self.emit('    mov ax, dx')
            elif expr.op == '<<=':
                self.emit('    mov cl, cl')
                self.emit('    shl ax, cl')
            elif expr.op == '>>=':
                self.emit('    sar ax, cl')
            self.emit('    push ax')
            self._lvalue_addr(expr.target)
            self.emit('    pop ax')

        # Store result
        t = self._expr_type(expr.target)
        if t.is_char() and not t.is_ptr():
            self.emit('    mov [bx], al')
        else:
            self.emit('    mov [bx], ax')

    def _emit_unary(self, expr: UnaryOp):
        if expr.prefix:
            if expr.op == '-':
                self._emit_expr(expr.expr)
                self.emit('    neg ax')
            elif expr.op == '!':
                self._emit_expr(expr.expr)
                self.emit('    test ax, ax')
                self.emit('    setz al')
                self.emit('    xor ah, ah')
            elif expr.op == '~':
                self._emit_expr(expr.expr)
                self.emit('    not ax')
            elif expr.op in ('++', '--'):
                ins = 'inc' if expr.op == '++' else 'dec'
                t = self._expr_type(expr.expr)
                sz = t.deref().sizeof() if t.is_ptr() else 1
                self._lvalue_addr(expr.expr)
                self.emit('    push bx')
                if t.is_char():
                    self.emit('    mov al, [bx]')
                    self.emit('    xor ah, ah')
                else:
                    self.emit('    mov ax, [bx]')
                if t.is_ptr() and sz > 1:
                    delta = sz if expr.op == '++' else -sz
                    self.emit(f'    add ax, {delta}')
                else:
                    self.emit(f'    {ins} ax')
                self.emit('    pop bx')
                if t.is_char():
                    self.emit('    mov [bx], al')
                else:
                    self.emit('    mov [bx], ax')
        else:
            # postfix: load, save old, inc/dec, store, return old
            t = self._expr_type(expr.expr)
            self._lvalue_addr(expr.expr)
            self.emit('    push bx')
            if t.is_char():
                self.emit('    xor ah, ah')
                self.emit('    mov al, [bx]')
            else:
                self.emit('    mov ax, [bx]')
            self.emit('    push ax')  # old value
            if t.is_ptr():
                sz = t.deref().sizeof()
                delta = sz if expr.op == '++' else -sz
                self.emit(f'    add ax, {delta}')
            elif expr.op == '++':
                self.emit('    inc ax')
            else:
                self.emit('    dec ax')
            self.emit('    pop cx')   # old value
            self.emit('    pop bx')   # address
            if t.is_char():
                self.emit('    mov [bx], al')
            else:
                self.emit('    mov [bx], ax')
            self.emit('    mov ax, cx')  # return old value

    def _emit_binop(self, expr: BinOp):
        op = expr.op

        # Short-circuit for && and ||
        if op == '&&':
            lfalse = self.label(); lend = self.label()
            self._emit_expr(expr.left)
            self.emit('    test ax, ax')
            self.emit(f'    jz {lfalse}')
            self._emit_expr(expr.right)
            self.emit('    test ax, ax')
            self.emit(f'    jz {lfalse}')
            self.emit('    mov ax, 1')
            self.emit(f'    jmp {lend}')
            self.emit(f'{lfalse}:')
            self.emit('    xor ax, ax')
            self.emit(f'{lend}:')
            return

        if op == '||':
            ltrue = self.label(); lend = self.label()
            self._emit_expr(expr.left)
            self.emit('    test ax, ax')
            self.emit(f'    jnz {ltrue}')
            self._emit_expr(expr.right)
            self.emit('    test ax, ax')
            self.emit(f'    jnz {ltrue}')
            self.emit('    xor ax, ax')
            self.emit(f'    jmp {lend}')
            self.emit(f'{ltrue}:')
            self.emit('    mov ax, 1')
            self.emit(f'{lend}:')
            return

        self._emit_expr(expr.left)
        self.emit('    push ax')
        self._emit_expr(expr.right)
        self.emit('    mov cx, ax')
        self.emit('    pop ax')

        arith = {'+': 'add', '-': 'sub', '&': 'and', '|': 'or', '^': 'xor'}
        cmp_ops = {'==': 'e', '!=': 'ne', '<': 'l', '>': 'g', '<=': 'le', '>=': 'ge'}

        if op == '+':
            lt = self._expr_type(expr.left)
            if lt.is_ptr():
                sz = lt.deref().sizeof()
                if sz > 1:
                    self.emit(f'    mov bx, {sz}')
                    self.emit('    push ax')
                    self.emit('    mov ax, cx')
                    self.emit('    imul bx')
                    self.emit('    mov cx, ax')
                    self.emit('    pop ax')
                self.emit('    add ax, cx')
            else:
                self.emit('    add ax, cx')
        elif op == '-':
            lt = self._expr_type(expr.left)
            if lt.is_ptr():
                sz = lt.deref().sizeof()
                self.emit('    sub ax, cx')
                if sz > 1:
                    self.emit(f'    mov cx, {sz}')
                    self.emit('    cwd')
                    self.emit('    idiv cx')
            else:
                self.emit('    sub ax, cx')
        elif op in arith:
            self.emit(f'    {arith[op]} ax, cx')
        elif op == '*':
            self.emit('    imul cx')
        elif op in ('/', '%'):
            self.emit('    cwd')
            self.emit('    idiv cx')
            if op == '%':
                self.emit('    mov ax, dx')
        elif op == '<<':
            self.emit('    shl ax, cl')
        elif op == '>>':
            self.emit('    sar ax, cl')
        elif op in cmp_ops:
            lbl_t = self.label(); lbl_e = self.label()
            self.emit('    cmp ax, cx')
            self.emit(f'    j{cmp_ops[op]} {lbl_t}')
            self.emit('    xor ax, ax')
            self.emit(f'    jmp {lbl_e}')
            self.emit(f'{lbl_t}:')
            self.emit('    mov ax, 1')
            self.emit(f'{lbl_e}:')
        else:
            raise CodegenError(f"Unknown binary op: {op}")

    # ── Statements ───────────────────────────────────────────────────────

    def _emit_stmt(self, stmt, ret_label: str):
        if isinstance(stmt, list):
            for s in stmt:
                self._emit_stmt(s, ret_label)
            return

        if isinstance(stmt, Block):
            for s in stmt.stmts:
                self._emit_stmt(s, ret_label)

        elif isinstance(stmt, VarDecl):
            self._alloc_local(stmt)

        elif isinstance(stmt, ExprStmt):
            self._emit_expr(stmt.expr)

        elif isinstance(stmt, ReturnStmt):
            if stmt.expr is not None:
                self._emit_expr(stmt.expr)
            self.emit(f'    jmp {ret_label}')

        elif isinstance(stmt, IfStmt):
            lelse = self.label()
            lend = self.label()
            self._emit_expr(stmt.cond)
            self.emit('    test ax, ax')
            self.emit(f'    jz {lelse}')
            self._emit_stmt(stmt.then, ret_label)
            self.emit(f'    jmp {lend}')
            self.emit(f'{lelse}:')
            if stmt.else_:
                self._emit_stmt(stmt.else_, ret_label)
            self.emit(f'{lend}:')

        elif isinstance(stmt, WhileStmt):
            lloop = self.label()
            lend = self.label()
            self._loops.append((lloop, lend))
            self.emit(f'{lloop}:')
            self._emit_expr(stmt.cond)
            self.emit('    test ax, ax')
            self.emit(f'    jz {lend}')
            self._emit_stmt(stmt.body, ret_label)
            self.emit(f'    jmp {lloop}')
            self.emit(f'{lend}:')
            self._loops.pop()

        elif isinstance(stmt, ForStmt):
            lloop = self.label()
            lcont = self.label()
            lend = self.label()
            if stmt.init:
                self._emit_stmt(stmt.init if not isinstance(stmt.init, ExprStmt)
                                else stmt.init, ret_label)
                if isinstance(stmt.init, ExprStmt):
                    self._emit_expr(stmt.init.expr)
            self._loops.append((lcont, lend))
            self.emit(f'{lloop}:')
            if stmt.cond:
                self._emit_expr(stmt.cond)
                self.emit('    test ax, ax')
                self.emit(f'    jz {lend}')
            self._emit_stmt(stmt.body, ret_label)
            self.emit(f'{lcont}:')
            if stmt.step:
                self._emit_expr(stmt.step)
            self.emit(f'    jmp {lloop}')
            self.emit(f'{lend}:')
            self._loops.pop()

        elif isinstance(stmt, BreakStmt):
            if not self._loops:
                raise CodegenError("break outside loop")
            self.emit(f'    jmp {self._loops[-1][1]}')

        elif isinstance(stmt, ContinueStmt):
            if not self._loops:
                raise CodegenError("continue outside loop")
            self.emit(f'    jmp {self._loops[-1][0]}')

        else:
            raise CodegenError(f"Unknown stmt: {type(stmt).__name__}")

    def _alloc_local(self, decl: VarDecl):
        sz = decl.type.sizeof()
        sz = (sz + 1) & ~1  # align to 2
        self.local_size += sz
        off = -self.local_size
        self.locals[decl.name] = (off, decl.type)
        if decl.init is not None:
            if isinstance(decl.init, str) and decl.type.array_sizes:
                # string init for char array
                lbl = self.str_label(decl.init)
                self.emit(f'    lea di, [bp{off:+d}]')
                self.emit(f'    mov si, {lbl}')
                self.emit(f'    mov cx, {sz}')
                self.emit('    rep movsb')
            else:
                self._emit_expr(decl.init)
                if decl.type.is_char():
                    self.emit(f'    mov [bp{off:+d}], al')
                else:
                    self.emit(f'    mov [bp{off:+d}], ax')

    # ── Functions ────────────────────────────────────────────────────────

    def _emit_func(self, func: FuncDecl):
        if func.body is None or func.is_extern:
            return

        self.locals = {}
        self.local_size = 0

        # Params: bp+4 = first, bp+6 = second, ...
        offset = 4
        for p in func.params:
            sz = 2  # all params passed as words on stack
            self.locals[p.name] = (offset, p.type)
            offset += sz

        ret_label = self.label()

        self.emit('')
        self.emit(f'_{func.name}:')
        self.emit('    push bp')
        self.emit('    mov bp, sp')

        # Reserve space for locals (two-pass would be nicer, but we patch)
        # We'll emit a placeholder and patch after scanning the body
        local_reserve_line = len(self.out)
        self.emit('    sub sp, 0   ; LOCAL_RESERVE')

        self._emit_stmt(func.body, ret_label)

        self.emit(f'{ret_label}:')
        self.emit('    mov sp, bp')
        self.emit('    pop bp')
        self.emit('    ret')

        # Patch the local reserve instruction
        if self.local_size > 0:
            sz = (self.local_size + 1) & ~1
            self.out[local_reserve_line] = f'    sub sp, {sz}'
        else:
            self.out[local_reserve_line] = ''

    # ── Globals ──────────────────────────────────────────────────────────

    def _emit_global(self, gv: GlobalVar):
        if gv.is_extern:
            return
        typ = gv.type
        sz = typ.sizeof()
        name = f'_{gv.name}'

        if isinstance(gv.init, str):
            # String initializer for char arrays / char*
            bs = _unescape(gv.init)
            byte_str = ', '.join(str(b) for b in bs) + ', 0'
            self.data.append(f'{name}: db {byte_str}')
        elif isinstance(gv.init, IntLit):
            val = gv.init.value & (0xFF if typ.is_char() else 0xFFFF)
            directive = 'db' if sz == 1 else 'dw'
            self.data.append(f'{name}: {directive} {val}')
        elif gv.init is None:
            if typ.array_sizes:
                self.data.append(f'{name}: times {sz} db 0')
            else:
                directive = 'db' if sz == 1 else 'dw'
                self.data.append(f'{name}: {directive} 0')
        else:
            # Expression initializer (only constants supported at global scope)
            self.data.append(f'{name}: dw 0  ; complex init unsupported')

    # ── Main entry ───────────────────────────────────────────────────────

    def generate(self, runtime_path: str) -> str:
        # First pass: register all declarations
        for decl in self.program.decls:
            if isinstance(decl, GlobalVar):
                self.globals[decl.name] = decl
            elif isinstance(decl, FuncDecl):
                self.funcs[decl.name] = decl

        self.emit('[BITS 16]')
        self.emit('[ORG 0x8000]')
        self.emit('')
        self.emit(f'%include "{runtime_path}"')
        self.emit('')

        # Emit functions
        for decl in self.program.decls:
            if isinstance(decl, FuncDecl):
                self._emit_func(decl)

        # Emit data section
        self.emit('')
        self.emit('; === data ===')
        for decl in self.program.decls:
            if isinstance(decl, GlobalVar):
                self._emit_global(decl)

        for line in self.data:
            self.emit(line)

        return '\n'.join(self.out)
