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

        # Struct definitions: name -> list of (field_name, CType)
        self.struct_defs: dict[str, list] = {}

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

    def _struct_sizeof(self, name: str) -> int:
        """Return packed size of a struct (sum of all field sizes)."""
        fields = self.struct_defs.get(name)
        if fields is None:
            raise CodegenError(f"Unknown struct: {name}")
        total = 0
        for fname, ftyp in fields:
            if ftyp.base in ('struct', 'union') and not ftyp.ptr_depth:
                total += self._struct_sizeof(ftyp.struct_name)
            else:
                sz = ftyp.sizeof()
                if sz == 0:
                    sz = self._struct_sizeof(ftyp.struct_name)
                total += sz
        return total

    def _field_offset(self, struct_name: str, field_name: str) -> tuple[int, CType]:
        """Return (byte_offset, field_type) for field in struct."""
        fields = self.struct_defs.get(struct_name)
        if fields is None:
            raise CodegenError(f"Unknown struct: {struct_name}")
        offset = 0
        for fname, ftyp in fields:
            if fname == field_name:
                return offset, ftyp
            if ftyp.base in ('struct', 'union') and not ftyp.ptr_depth:
                offset += self._struct_sizeof(ftyp.struct_name)
            else:
                sz = ftyp.sizeof()
                if sz == 0:
                    sz = self._struct_sizeof(ftyp.struct_name)
                offset += sz
        raise CodegenError(f"Unknown field '{field_name}' in struct '{struct_name}'")

    def _ctype_sizeof(self, typ: CType) -> int:
        """sizeof that resolves struct types via struct_defs."""
        if typ.array_sizes:
            inner = CType(typ.base, typ.unsigned, typ.ptr_depth,
                          typ.array_sizes[1:], typ.struct_name)
            return typ.array_sizes[0] * self._ctype_sizeof(inner)
        if typ.ptr_depth > 0:
            return 2
        if typ.base in ('struct', 'union'):
            return self._struct_sizeof(typ.struct_name)
        if typ.base == 'char':
            return 1
        if typ.base == 'long':
            return 4
        return 2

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
            return CType(t.base, t.unsigned, t.ptr_depth + 1,
                         list(t.array_sizes), t.struct_name)
        if isinstance(expr, Index):
            t = self._expr_type(expr.array)
            return t.deref()
        if isinstance(expr, Cast):
            return expr.type
        if isinstance(expr, Call):
            # Check if it's a function pointer variable call
            if expr.name in self.locals:
                _, typ = self.locals[expr.name]
                if typ.is_fnptr and typ.fn_ret:
                    return typ.fn_ret
            if expr.name in self.globals:
                typ = self.globals[expr.name].type
                if typ.is_fnptr and typ.fn_ret:
                    return typ.fn_ret
            f = self.funcs.get(expr.name)
            return f.ret_type if f else CType('int')
        if isinstance(expr, IndirectCall):
            pt = self._expr_type(expr.ptr_expr)
            if pt.is_fnptr and pt.fn_ret:
                return pt.fn_ret
            return CType('int')
        if isinstance(expr, BinOp):
            if expr.op in ('==','!=','<','>','<=','>=','&&','||'):
                return CType('int')
            lt = self._expr_type(expr.left)
            rt = self._expr_type(expr.right)
            if lt.base == 'long' or rt.base == 'long':
                return CType('long')
            return lt
        if isinstance(expr, FieldAccess):
            obj_type = self._expr_type(expr.obj)
            struct_name = obj_type.struct_name
            _, ftyp = self._field_offset(struct_name, expr.field)
            return ftyp
        if isinstance(expr, SizeofExpr):
            return CType('int')
        return CType('int')

    def _sizeof_expr(self, expr) -> int:
        return self._ctype_sizeof(self._expr_type(expr))

    def _is_long(self, expr) -> bool:
        """Return True if expression has type long (32-bit)."""
        return self._expr_type(expr).base == 'long'

    def _emit_load_long(self, name: str, off_or_global: object):
        """Load a long variable into DX:AX. 
        off_or_global: int (bp offset) for locals, str (name) for globals."""
        if isinstance(off_or_global, int):
            off = off_or_global
            self.emit(f'    mov ax, [bp{off:+d}]')
            self.emit(f'    mov dx, [bp{off+2:+d}]')
        else:
            gname = off_or_global
            self.emit(f'    mov ax, [{gname}]')
            self.emit(f'    mov dx, [{gname}+2]')

    def _emit_store_long(self, name: str, off_or_global: object):
        """Store DX:AX into a long variable."""
        if isinstance(off_or_global, int):
            off = off_or_global
            self.emit(f'    mov [bp{off:+d}], ax')
            self.emit(f'    mov [bp{off+2:+d}], dx')
        else:
            gname = off_or_global
            self.emit(f'    mov [{gname}], ax')
            self.emit(f'    mov [{gname}+2], dx')

    def _emit_widen_to_long(self):
        """Sign-extend AX into DX:AX (int -> long promotion)."""
        self.emit('    cwd')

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
            esz = self._ctype_sizeof(t.deref())
            if esz == 2:
                self.emit('    shl ax, 1')
            elif esz > 2:
                self.emit(f'    mov cx, {esz}')
                self.emit('    mul cx')
            self.emit('    pop bx')
            self.emit('    add bx, ax')
        elif isinstance(expr, FieldAccess):
            # Get base address of obj
            self._lvalue_addr(expr.obj)
            obj_type = self._expr_type(expr.obj)
            struct_name = obj_type.struct_name
            offset, _ = self._field_offset(struct_name, expr.field)
            if offset != 0:
                self.emit(f'    add bx, {offset}')
        else:
            raise CodegenError(f"Not an lvalue: {type(expr).__name__}")

    # ── Emit expression, result in AX ────────────────────────────────────

    def _emit_expr(self, expr):
        if isinstance(expr, IntLit):
            lo = expr.value & 0xFFFF
            hi = (expr.value >> 16) & 0xFFFF
            self.emit(f'    mov ax, {lo}')
            if hi:
                self.emit(f'    mov dx, {hi}')
            else:
                self.emit(f'    xor dx, dx')

        elif isinstance(expr, StrLit):
            lbl = self.str_label(expr.raw)
            self.emit(f'    mov ax, {lbl}')

        elif isinstance(expr, Var):
            name = expr.name
            if name in self.locals:
                off, typ = self.locals[name]
                if typ.base == 'long' and not typ.ptr_depth:
                    self._emit_load_long(name, off)
                elif typ.is_char() and not typ.array_sizes:
                    self.emit(f'    xor ah, ah')
                    self.emit(f'    mov al, [bp{off:+d}]')
                elif typ.array_sizes or (typ.base in ('struct', 'union') and not typ.ptr_depth):
                    # array or struct: load address (decay)
                    self.emit(f'    lea ax, [bp{off:+d}]')
                else:
                    self.emit(f'    mov ax, [bp{off:+d}]')
            elif name in self.globals:
                gv = self.globals[name]
                if gv.type.base == 'long' and not gv.type.ptr_depth:
                    self._emit_load_long(name, f'_{name}')
                elif gv.type.array_sizes:
                    self.emit(f'    mov ax, _{name}')   # array decays to pointer
                elif gv.type.is_char():
                    self.emit(f'    xor ah, ah')
                    self.emit(f'    mov al, [_{name}]')
                elif gv.type.base in ('struct', 'union') and not gv.type.ptr_depth:
                    self.emit(f'    mov ax, _{name}')   # struct address
                else:
                    self.emit(f'    mov ax, [_{name}]')
            elif name in self.funcs:
                self.emit(f'    mov ax, _{name}')
            else:
                raise CodegenError(f"Unknown identifier: {name}")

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

        elif isinstance(expr, SizeofExpr):
            operand = expr.operand
            if isinstance(operand, CType):
                sz = self._ctype_sizeof(operand)
            else:
                sz = self._sizeof_expr(operand)
            self.emit(f'    mov ax, {sz}')

        elif isinstance(expr, FieldAccess):
            self._lvalue_addr(expr)
            ftyp = self._expr_type(expr)
            if ftyp.is_char():
                self.emit('    xor ah, ah')
                self.emit('    mov al, [bx]')
            else:
                self.emit('    mov ax, [bx]')

        elif isinstance(expr, IndirectCall):
            self._emit_indirect_call(expr)

        elif isinstance(expr, InitList):
            raise CodegenError("InitList used in expression context (only valid as initializer)")

        else:
            raise CodegenError(f"Unknown expr type: {type(expr).__name__}")

    def _emit_call(self, expr: Call):
        # Check if this name refers to a function-pointer variable
        fnptr_type = None
        if expr.name in self.locals:
            _, typ = self.locals[expr.name]
            if typ.is_fnptr:
                fnptr_type = typ
        elif expr.name in self.globals:
            typ = self.globals[expr.name].type
            if typ.is_fnptr:
                fnptr_type = typ

        # Push args right-to-left
        for arg in reversed(expr.args):
            self._emit_expr(arg)
            arg_type = self._expr_type(arg)
            if arg_type.base == 'long' and not arg_type.ptr_depth:
                # long arg: push hi (DX) then lo (AX) → lo at lower offset in callee
                self.emit('    push dx')  # hi
                self.emit('    push ax')  # lo
            else:
                self.emit('    push ax')

        if fnptr_type is not None:
            # Indirect call via function pointer variable
            if expr.name in self.locals:
                off, _ = self.locals[expr.name]
                self.emit(f'    mov bx, [bp{off:+d}]')
            else:
                self.emit(f'    mov bx, [_{expr.name}]')
            self.emit('    call bx')
        else:
            self.emit(f'    call _{expr.name}')

        if expr.args:
            total_sz = 0
            for arg in expr.args:
                at = self._expr_type(arg)
                total_sz += 4 if (at.base == 'long' and not at.ptr_depth) else 2
            self.emit(f'    add sp, {total_sz}')

    def _emit_indirect_call(self, expr: IndirectCall):
        """Emit code for (*fp)(args) or expr(args) indirect call."""
        # Push args right-to-left
        for arg in reversed(expr.args):
            self._emit_expr(arg)
            arg_type = self._expr_type(arg)
            if arg_type.base == 'long' and not arg_type.ptr_depth:
                # long arg: push hi (DX) then lo (AX) → lo at lower offset in callee
                self.emit('    push dx')  # hi
                self.emit('    push ax')  # lo
            else:
                self.emit('    push ax')
        # Evaluate ptr_expr -> AX, then call via BX
        self._emit_expr(expr.ptr_expr)
        self.emit('    mov bx, ax')
        self.emit('    call bx')
        if expr.args:
            total_sz = 0
            for arg in expr.args:
                at = self._expr_type(arg)
                total_sz += 4 if (at.base == 'long' and not at.ptr_depth) else 2
            self.emit(f'    add sp, {total_sz}')

    def _emit_assign(self, expr: Assign):
        t = self._expr_type(expr.target)
        is_long_assign = (t.base == 'long' and not t.ptr_depth)

        if expr.op == '=':
            self._emit_expr(expr.value)
            # For long: DX:AX; for others: AX
            if is_long_assign:
                self.emit('    push dx')
                self.emit('    push ax')
                self._lvalue_addr(expr.target)
                self.emit('    pop ax')
                self.emit('    pop dx')
            else:
                self.emit('    push ax')
                self._lvalue_addr(expr.target)
                self.emit('    pop ax')
        else:
            if is_long_assign:
                # compound long ops: load current long into DX:AX
                self._emit_expr(expr.target)  # -> DX:AX
                # save left operand on stack: push DX then AX
                self.emit('    push dx')
                self.emit('    push ax')
                self._emit_expr(expr.value)   # -> right in DX:AX (or AX if int)
                # promote right to long if needed
                vt = self._expr_type(expr.value)
                if vt.base != 'long':
                    self._emit_widen_to_long()
                # right: DX:AX; move to CX:BX
                self.emit('    mov cx, dx')
                self.emit('    mov bx, ax')
                # restore left: AX=lo, DX=hi
                self.emit('    pop ax')
                self.emit('    pop dx')
                if expr.op == '+=':
                    self.emit('    add ax, bx')
                    self.emit('    adc dx, cx')
                elif expr.op == '-=':
                    self.emit('    sub ax, bx')
                    self.emit('    sbb dx, cx')
                elif expr.op == '*=':
                    # simplified: 16x16->32 via MUL (only lo words)
                    self.emit('    imul bx')  # DX:AX = AX * BX (signed 16x16->32)
                else:
                    raise CodegenError(f"Long compound op '{expr.op}' not supported")
                self.emit('    push dx')
                self.emit('    push ax')
                self._lvalue_addr(expr.target)
                self.emit('    pop ax')
                self.emit('    pop dx')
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
        if is_long_assign:
            self.emit('    mov [bx], ax')
            self.emit('    mov [bx+2], dx')
        elif t.is_char() and not t.is_ptr():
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

        lt = self._expr_type(expr.left)
        rt = self._expr_type(expr.right)
        is_long_op = (lt.base == 'long' or rt.base == 'long') and not lt.is_ptr()

        if is_long_op:
            # ── 32-bit operations: left -> DX:AX, right -> CX:BX ────────────
            self._emit_expr(expr.left)
            if lt.base != 'long':
                self._emit_widen_to_long()
            # save left DX:AX on stack (push DX first, then AX)
            self.emit('    push dx')
            self.emit('    push ax')
            self._emit_expr(expr.right)
            if rt.base != 'long':
                self._emit_widen_to_long()
            # right operand in DX:AX -> move to CX:BX
            self.emit('    mov cx, dx')
            self.emit('    mov bx, ax')
            # restore left: pop AX then DX
            self.emit('    pop ax')
            self.emit('    pop dx')

            arith32 = {'+': ('add', 'adc'), '-': ('sub', 'sbb')}
            cmp_ops = {'==': 'e', '!=': 'ne', '<': 'l', '>': 'g', '<=': 'le', '>=': 'ge'}

            if op in arith32:
                lo_ins, hi_ins = arith32[op]
                self.emit(f'    {lo_ins} ax, bx')
                self.emit(f'    {hi_ins} dx, cx')
            elif op == '*':
                # 16x16->32 signed multiply (simplified: only lo words)
                # AX = AX_lo (already in ax), BX = BX (lo of right)
                self.emit('    imul bx')  # DX:AX = AX * BX signed 16x16->32
            elif op in ('/', '%'):
                # 32/16: dividend DX:AX, divisor BX (lo word of right)
                # If BX is 0 this would trap, but that's C-standard UB
                self.emit('    idiv bx')  # AX=quotient, DX=remainder
                if op == '%':
                    self.emit('    mov ax, dx')
                    self.emit('    xor dx, dx')  # sign-extend quotient to DX:AX
                else:
                    self.emit('    xor dx, dx')
            elif op == '<<':
                # DX:AX << CL
                self.emit('    mov cl, bl')   # count in CL
                self.emit('    shld dx, ax, cl')
                self.emit('    shl ax, cl')
            elif op == '>>':
                # DX:AX >> CL (arithmetic)
                self.emit('    mov cl, bl')
                self.emit('    shrd ax, dx, cl')
                self.emit('    sar dx, cl')
            elif op in cmp_ops:
                # 32-bit signed comparison
                lbl_t = self.label(); lbl_e = self.label()
                lbl_hi_eq = self.label()
                # compare high words
                self.emit('    cmp dx, cx')
                if op in ('==', '!='):
                    # equal only if both hi and lo equal
                    self.emit(f'    jne {lbl_hi_eq}')
                    self.emit('    cmp ax, bx')
                    self.emit(f'{lbl_hi_eq}:')
                    self.emit(f'    j{cmp_ops[op]} {lbl_t}')
                elif op in ('<', '<='):
                    self.emit(f'    jl {lbl_t}')   # hi < cx_hi → true
                    self.emit(f'    jg {lbl_e}')   # hi > cx_hi → false
                    self.emit('    cmp ax, bx')    # hi equal → compare lo
                    self.emit(f'    j{"b" if op == "<" else "be"} {lbl_t}')
                elif op in ('>', '>='):
                    self.emit(f'    jg {lbl_t}')   # hi > cx_hi → true
                    self.emit(f'    jl {lbl_e}')   # hi < cx_hi → false
                    self.emit('    cmp ax, bx')    # hi equal → compare lo
                    self.emit(f'    j{"a" if op == ">" else "ae"} {lbl_t}')
                self.emit(f'{lbl_e}:')
                self.emit('    xor ax, ax')
                self.emit(f'    jmp {lbl_e}_end')
                self.emit(f'{lbl_t}:')
                self.emit('    mov ax, 1')
                self.emit(f'{lbl_e}_end:')
                self.emit('    xor dx, dx')
            else:
                raise CodegenError(f"Long binary op '{op}' not supported")
            return

        # ── 16-bit operations ────────────────────────────────────────────────
        self._emit_expr(expr.left)
        self.emit('    push ax')
        self._emit_expr(expr.right)
        self.emit('    mov cx, ax')
        self.emit('    pop ax')

        arith = {'+': 'add', '-': 'sub', '&': 'and', '|': 'or', '^': 'xor'}
        cmp_ops = {'==': 'e', '!=': 'ne', '<': 'l', '>': 'g', '<=': 'le', '>=': 'ge'}

        if op == '+':
            if lt.is_ptr():
                sz = self._ctype_sizeof(lt.deref())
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
            if lt.is_ptr():
                sz = self._ctype_sizeof(lt.deref())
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
            if self._is_long(stmt.cond):
                self.emit('    or ax, dx')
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
                self._emit_stmt(stmt.init, ret_label)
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

        elif isinstance(stmt, DoWhileStmt):
            lloop = self.label()
            lcont = self.label()
            lend  = self.label()
            self._loops.append((lcont, lend))
            self.emit(f'{lloop}:')
            self._emit_stmt(stmt.body, ret_label)
            self.emit(f'{lcont}:')
            self._emit_expr(stmt.cond)
            self.emit('    test ax, ax')
            self.emit(f'    jnz {lloop}')
            self.emit(f'{lend}:')
            self._loops.pop()

        elif isinstance(stmt, SwitchStmt):
            lend = self.label()
            self._loops.append((lend, lend))   # break → lend
            self._emit_expr(stmt.expr)
            self.emit('    mov cx, ax')         # cx = switch value
            # Emit comparison jumps
            case_labels = []
            default_label = None
            for (clause, _) in stmt.cases:
                lbl = self.label()
                case_labels.append(lbl)
                if clause.value is None:
                    default_label = lbl
                else:
                    self._emit_expr(clause.value)
                    self.emit('    cmp cx, ax')
                    self.emit(f'    je {lbl}')
            if default_label:
                self.emit(f'    jmp {default_label}')
            else:
                self.emit(f'    jmp {lend}')
            # Emit case bodies
            for i, (clause, stmts) in enumerate(stmt.cases):
                self.emit(f'{case_labels[i]}:')
                for s in stmts:
                    self._emit_stmt(s, ret_label)
            self.emit(f'{lend}:')
            self._loops.pop()

        elif isinstance(stmt, GotoStmt):
            self.emit(f'    jmp __UL_{stmt.label}')

        elif isinstance(stmt, LabelStmt):
            self.emit(f'__UL_{stmt.label}:')
            self._emit_stmt(stmt.stmt, ret_label)

        else:
            raise CodegenError(f"Unknown stmt: {type(stmt).__name__}")

    def _alloc_local(self, decl: VarDecl):
        typ = decl.type
        sz = self._ctype_sizeof(typ)
        sz = (sz + 1) & ~1  # align to 2
        self.local_size += sz
        off = -self.local_size
        self.locals[decl.name] = (off, typ)
        if decl.init is not None:
            if isinstance(decl.init, InitList):
                # Array initializer: store each element
                is_char = typ.base == 'char' and typ.ptr_depth == 0
                esz = 1 if is_char else 2
                base_off = off
                for i, item in enumerate(decl.init.items):
                    elem_off = base_off + i * esz
                    self._emit_expr(item)
                    if is_char:
                        self.emit(f'    mov [bp{elem_off:+d}], al')
                    else:
                        self.emit(f'    mov [bp{elem_off:+d}], ax')
            elif isinstance(decl.init, str) and typ.array_sizes:
                # string init for char array
                lbl = self.str_label(decl.init)
                self.emit(f'    lea di, [bp{off:+d}]')
                self.emit(f'    mov si, {lbl}')
                self.emit(f'    mov cx, {sz}')
                self.emit('    rep movsb')
            else:
                self._emit_expr(decl.init)
                if typ.base == 'long' and not typ.ptr_depth:
                    # promote int init to long if needed
                    init_type = self._expr_type(decl.init)
                    if init_type.base != 'long':
                        self._emit_widen_to_long()
                    self.emit(f'    mov [bp{off:+d}], ax')
                    self.emit(f'    mov [bp{off+2:+d}], dx')
                elif typ.is_char():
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
            sz = 4 if (p.type.base == 'long' and not p.type.ptr_depth) else 2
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
        sz = self._ctype_sizeof(typ)
        name = f'_{gv.name}'

        if isinstance(gv.init, str):
            # String initializer for char arrays / char*
            bs = _unescape(gv.init)
            byte_str = ', '.join(str(b) for b in bs) + ', 0'
            self.data.append(f'{name}: db {byte_str}')
        elif isinstance(gv.init, InitList):
            # Array initializer {1, 2, 3}
            is_char = typ.base == 'char' and typ.ptr_depth == 0
            directive = 'db' if is_char else 'dw'
            parts = []
            for item in gv.init.items:
                if isinstance(item, IntLit):
                    mask = 0xFF if is_char else 0xFFFF
                    parts.append(str(item.value & mask))
                elif isinstance(item, UnaryOp) and item.op == '-' and isinstance(item.expr, IntLit):
                    val = (-item.expr.value) & (0xFF if is_char else 0xFFFF)
                    parts.append(str(val))
                else:
                    parts.append('0  ; non-constant')
            self.data.append(f'{name}: {directive} {", ".join(parts)}')
        elif isinstance(gv.init, IntLit):
            if typ.base == 'long' and not typ.ptr_depth:
                lo = gv.init.value & 0xFFFF
                hi = (gv.init.value >> 16) & 0xFFFF
                self.data.append(f'{name}: dw {lo}, {hi}')
            else:
                val = gv.init.value & (0xFF if typ.is_char() else 0xFFFF)
                directive = 'db' if sz == 1 else 'dw'
                self.data.append(f'{name}: {directive} {val}')
        elif gv.init is None:
            if typ.base == 'long' and not typ.ptr_depth:
                self.data.append(f'{name}: dd 0')
            elif typ.array_sizes or (typ.base in ('struct', 'union') and not typ.ptr_depth):
                self.data.append(f'{name}: times {sz} db 0')
            else:
                directive = 'db' if sz == 1 else 'dw'
                self.data.append(f'{name}: {directive} 0')
        else:
            # Expression initializer (only constants supported at global scope)
            self.data.append(f'{name}: dw 0  ; complex init unsupported')

    # ── Main entry ───────────────────────────────────────────────────────

    def generate(self, runtime_path: str) -> str:
        # First pass: collect struct definitions from parser (via program metadata)
        # Program decls may include struct defs attached as attributes
        if hasattr(self.program, 'struct_defs'):
            self.struct_defs.update(self.program.struct_defs)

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
