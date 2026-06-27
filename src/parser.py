from .lexer import Token, TT
from .ast_nodes import *


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        self.typedefs: dict[str, CType] = {}
        # struct_defs: name -> list of (field_name, CType)
        self.struct_defs: dict[str, list] = {}
        self.struct_kinds: dict[str, str] = {}
        self.enum_consts: dict[str, int] = {}

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def peek2(self) -> Token:
        p = self.pos + 1
        return self.tokens[p] if p < len(self.tokens) else self.tokens[-1]

    def eat(self, tt: TT = None) -> Token:
        tok = self.tokens[self.pos]
        if tt is not None and tok.type != tt:
            raise ParseError(f"Line {tok.line}: expected {tt}, got {tok.type} ({tok.value!r})")
        self.pos += 1
        return tok

    def match(self, *types) -> bool:
        return self.peek().type in types

    # ── Top level ──────────────────────────────────────────────────────────

    def parse(self) -> Program:
        decls = []
        while not self.match(TT.EOF):
            result = self._top_decl()
            if result is not None:
                decls.extend(result)
        prog = Program(decls)
        prog.struct_defs = self.struct_defs
        prog.struct_kinds = self.struct_kinds
        return prog

    def _top_decl(self) -> list:
        # enum
        if self.match(TT.KW_ENUM):
            return self._enum_decl()

        # typedef
        if self.match(TT.KW_TYPEDEF):
            self.eat()
            # typedef struct { ... } Name;
            if self.match(TT.KW_STRUCT, TT.KW_UNION):
                kind = self.eat().value  # 'struct' or 'union'
                struct_name = None
                if self.match(TT.IDENT):
                    struct_name = self.eat().value
                if self.match(TT.LBRACE):
                    fields = self._parse_struct_body()
                    # Use alias as struct name if no tag given
                    alias = self.eat(TT.IDENT).value
                    name = struct_name if struct_name else alias
                    self.struct_defs[name] = fields
                    self.struct_kinds[name] = kind
                    self.typedefs[alias] = CType(base=kind, struct_name=name)
                    self.eat(TT.SEMI)
                    return []
                else:
                    # typedef struct Foo Bar;
                    alias = self.eat(TT.IDENT).value
                    sname = struct_name if struct_name else alias
                    self.typedefs[alias] = CType(base=kind, struct_name=sname)
                    self.eat(TT.SEMI)
                    return []
            else:
                typ = self._type()
                if self.match(TT.LPAREN):
                    # typedef int (*BinaryOp)(int, int);
                    self.eat(TT.LPAREN)
                    self.eat(TT.STAR)
                    alias = self.eat(TT.IDENT).value
                    self.eat(TT.RPAREN)
                    self.eat(TT.LPAREN)
                    fn_params = self._fnptr_param_types()
                    self.eat(TT.RPAREN)
                    self.typedefs[alias] = CType(
                        'int', is_fnptr=True, fn_ret=typ, fn_params=fn_params)
                else:
                    alias = self.eat(TT.IDENT).value
                    self.typedefs[alias] = typ
                self.eat(TT.SEMI)
                return []

        # struct/union declaration at top level
        if self.match(TT.KW_STRUCT, TT.KW_UNION):
            return self._top_struct_decl()

        is_extern = False
        if self.match(TT.KW_EXTERN):
            self.eat(); is_extern = True

        is_static = False
        if self.match(TT.KW_STATIC):
            self.eat(); is_static = True

        # Try function pointer global declaration: ret_type (*name)(params);
        saved_pos = self.pos
        try:
            ret_type = self._type()
            if not self.match(TT.LPAREN):
                raise ParseError("not a fnptr")
            self.eat()
            if self.match(TT.STAR):
                self.eat()
                fp_name = self.eat(TT.IDENT).value
                self.eat(TT.RPAREN)
                self.eat(TT.LPAREN)
                fn_params = self._fnptr_param_types()
                self.eat(TT.RPAREN)
                fnptr_type = CType('int', is_fnptr=True, fn_ret=ret_type, fn_params=fn_params)
                fp_init = None
                if self.match(TT.EQ):
                    self.eat(); fp_init = self._expr()
                self.eat(TT.SEMI)
                return [GlobalVar(fnptr_type, fp_name, fp_init, is_extern)]
            else:
                raise ParseError("not a fnptr")
        except ParseError:
            self.pos = saved_pos

        typ = self._type()
        name = self.eat(TT.IDENT).value

        # Array declarator
        array_sizes = []
        while self.match(TT.LBRACKET):
            self.eat()
            if self.match(TT.RBRACKET):
                array_sizes.append(0)
                self.eat()
            else:
                array_sizes.append(self._const_int())
                self.eat(TT.RBRACKET)
        if array_sizes:
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth, array_sizes, typ.struct_name)

        # Function declaration
        if self.match(TT.LPAREN):
            self.eat()
            params = self._param_list()
            self.eat(TT.RPAREN)
            if self.match(TT.SEMI):
                self.eat()
                return [FuncDecl(typ, name, params, None, is_extern)]
            body = self._block()
            return [FuncDecl(typ, name, params, body, is_extern)]

        # Global variable(s)
        result = []
        init = None
        if self.match(TT.EQ):
            self.eat()
            init = self._init_value(typ)
        # Auto-size: int arr[] = {1,2,3} -> array_sizes[0] = 3
        if isinstance(init, InitList) and typ.array_sizes and typ.array_sizes[0] == 0:
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth,
                        [len(init.items)] + list(typ.array_sizes[1:]),
                        getattr(typ, 'struct_name', ''))
        result.append(GlobalVar(typ, name, init, is_extern))

        while self.match(TT.COMMA):
            self.eat()
            extra_name = self.eat(TT.IDENT).value
            extra_init = None
            if self.match(TT.EQ):
                self.eat()
                extra_init = self._init_value(typ)
            result.append(GlobalVar(typ, extra_name, extra_init, is_extern))

        self.eat(TT.SEMI)
        return result

    def _top_struct_decl(self) -> list:
        """Parse a top-level struct/union definition or variable declaration."""
        kind = self.eat().value  # 'struct' or 'union'
        struct_name = None
        if self.match(TT.IDENT):
            struct_name = self.eat().value

        if self.match(TT.LBRACE):
            fields = self._parse_struct_body()
            if struct_name:
                self.struct_defs[struct_name] = fields
                self.struct_kinds[struct_name] = kind

            # Could be followed by variable name(s) or just semicolon
            if self.match(TT.SEMI):
                self.eat()
                return []

        # One or more variables, optionally initialized.
        base_type = CType(base=kind, struct_name=struct_name or '')
        result = []
        while True:
            var_name = self.eat(TT.IDENT).value
            array_sizes = []
            while self.match(TT.LBRACKET):
                self.eat()
                if self.match(TT.RBRACKET):
                    array_sizes.append(0)
                else:
                    array_sizes.append(self._const_int())
                self.eat(TT.RBRACKET)
            typ = base_type
            if array_sizes:
                typ = CType(base_type.base, base_type.unsigned, base_type.ptr_depth,
                            array_sizes, base_type.struct_name)
            init = None
            if self.match(TT.EQ):
                self.eat()
                init = self._init_value(typ)
            if isinstance(init, InitList) and typ.array_sizes and typ.array_sizes[0] == 0:
                typ = CType(typ.base, typ.unsigned, typ.ptr_depth,
                            [len(init.items)] + list(typ.array_sizes[1:]),
                            typ.struct_name)
            result.append(GlobalVar(typ, var_name, init, False))
            if not self.match(TT.COMMA):
                break
            self.eat()
        self.eat(TT.SEMI)
        return result

    def _parse_struct_body(self) -> list:
        """Parse { field; field; } and return list of (name, CType)."""
        self.eat(TT.LBRACE)
        fields = []
        while not self.match(TT.RBRACE) and not self.match(TT.EOF):
            ftyp = self._type()
            fname = self.eat(TT.IDENT).value
            # optional array
            array_sizes = []
            while self.match(TT.LBRACKET):
                self.eat()
                if self.match(TT.RBRACKET):
                    array_sizes.append(0); self.eat()
                else:
                    array_sizes.append(self._const_int()); self.eat(TT.RBRACKET)
            if array_sizes:
                ftyp = CType(ftyp.base, ftyp.unsigned, ftyp.ptr_depth, array_sizes, ftyp.struct_name)
            fields.append((fname, ftyp))
            self.eat(TT.SEMI)
        self.eat(TT.RBRACE)
        return fields

    def _enum_decl(self) -> list:
        self.eat(TT.KW_ENUM)
        if self.match(TT.IDENT):
            self.eat()   # optional tag name
        self.eat(TT.LBRACE)
        counter = 0
        while not self.match(TT.RBRACE):
            name = self.eat(TT.IDENT).value
            if self.match(TT.EQ):
                self.eat()
                counter = self._const_int()
            self.enum_consts[name] = counter
            counter += 1
            if self.match(TT.COMMA):
                self.eat()
        self.eat(TT.RBRACE)
        if self.match(TT.IDENT):
            self.eat()   # optional typedef alias
        self.eat(TT.SEMI)
        return []

    def _init_value(self, typ: CType):
        if self.match(TT.LBRACE):
            self.eat(TT.LBRACE)
            items = []
            while not self.match(TT.RBRACE) and not self.match(TT.EOF):
                items.append(self._init_value(typ))
                if self.match(TT.COMMA):
                    self.eat()
            self.eat(TT.RBRACE)
            return InitList(items)
        if self.match(TT.STR_LIT):
            return self.eat().value
        return self._expr()

    def _const_int(self) -> int:
        tok = self.eat(TT.INT_LIT)
        return tok.value

    def _type(self) -> CType:
        unsigned = False
        if self.match(TT.KW_CONST):
            self.eat()
        if self.match(TT.KW_UNSIGNED):
            self.eat(); unsigned = True
        if self.match(TT.KW_CONST):
            self.eat()

        if self.match(TT.KW_INT):
            base = 'int'; self.eat()
        elif self.match(TT.KW_CHAR):
            base = 'char'; self.eat()
        elif self.match(TT.KW_VOID):
            base = 'void'; self.eat()
        elif self.match(TT.KW_LONG):
            base = 'long'; self.eat()
            if self.match(TT.KW_INT):
                self.eat()  # consume optional 'int' in 'long int'
        elif self.match(TT.KW_STRUCT, TT.KW_UNION):
            kind = self.eat().value  # 'struct' or 'union'
            struct_name = self.eat(TT.IDENT).value
            ptr_depth = 0
            while self.match(TT.STAR):
                self.eat(); ptr_depth += 1
            return CType(base=kind, ptr_depth=ptr_depth, struct_name=struct_name)
        else:
            tok = self.peek()
            # typedef alias?
            if tok.type == TT.IDENT and tok.value in self.typedefs:
                self.eat()
                resolved = self.typedefs[tok.value]
                ptr_depth = resolved.ptr_depth
                while self.match(TT.STAR):
                    self.eat(); ptr_depth += 1
                return CType(resolved.base, resolved.unsigned, ptr_depth,
                             list(resolved.array_sizes), resolved.struct_name,
                             resolved.is_fnptr, resolved.fn_ret,
                             list(resolved.fn_params or []))
            raise ParseError(f"Line {tok.line}: expected type, got {tok.value!r}")

        ptr_depth = 0
        while self.match(TT.STAR):
            self.eat(); ptr_depth += 1

        return CType(base, unsigned, ptr_depth)

    def _param_list(self) -> list[Param]:
        if self.match(TT.RPAREN):
            return []
        if self.match(TT.KW_VOID) and self.peek2().type == TT.RPAREN:
            self.eat()
            return []
        params = [self._param()]
        while self.match(TT.COMMA):
            self.eat()
            params.append(self._param())
        return params

    def _param(self) -> Param:
        # Try function pointer param: ret_type (*name)(params)
        saved = self.pos
        try:
            ret_type = self._type()
            if not self.match(TT.LPAREN):
                raise ParseError("not a fnptr")
            self.eat()
            if self.match(TT.STAR):
                self.eat()
                pname = ''
                if self.match(TT.IDENT):
                    pname = self.eat().value
                self.eat(TT.RPAREN)
                self.eat(TT.LPAREN)
                fn_params = self._fnptr_param_types()
                self.eat(TT.RPAREN)
                fnptr_type = CType('int', is_fnptr=True, fn_ret=ret_type, fn_params=fn_params)
                return Param(fnptr_type, pname)
            else:
                raise ParseError("not a fnptr")
        except ParseError:
            self.pos = saved

        typ = self._type()
        name = ''
        if self.match(TT.IDENT):
            name = self.eat().value
        # array param: int arr[]
        if self.match(TT.LBRACKET):
            self.eat()
            if not self.match(TT.RBRACKET):
                self._const_int()
            self.eat(TT.RBRACKET)
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth + 1,
                        [], typ.struct_name)
        return Param(typ, name)

    def _fnptr_param_types(self) -> list:
        """Parse only types (no names required) inside fnptr parameter list."""
        types = []
        if self.match(TT.RPAREN):
            return types
        if self.match(TT.KW_VOID) and self.peek2().type == TT.RPAREN:
            self.eat()
            return types
        types.append(self._type())
        if self.match(TT.IDENT):
            self.eat()
        while self.match(TT.COMMA):
            self.eat()
            types.append(self._type())
            if self.match(TT.IDENT):
                self.eat()
        return types

    # ── Statements ─────────────────────────────────────────────────────────

    def _block(self) -> Block:
        self.eat(TT.LBRACE)
        stmts = []
        while not self.match(TT.RBRACE) and not self.match(TT.EOF):
            stmts.append(self._stmt())
        self.eat(TT.RBRACE)
        return Block(stmts)

    def _stmt(self):
        tok = self.peek()

        if self.match(TT.LBRACE):
            return self._block()

        if self.match(TT.KW_IF):
            return self._if()

        if self.match(TT.KW_WHILE):
            self.eat()
            self.eat(TT.LPAREN)
            cond = self._expr()
            self.eat(TT.RPAREN)
            body = self._stmt()
            return WhileStmt(cond, body)

        if self.match(TT.KW_FOR):
            return self._for()

        if self.match(TT.KW_RETURN):
            self.eat()
            expr = None
            if not self.match(TT.SEMI):
                expr = self._expr()
            self.eat(TT.SEMI)
            return ReturnStmt(expr)

        if self.match(TT.KW_BREAK):
            self.eat(); self.eat(TT.SEMI)
            return BreakStmt()

        if self.match(TT.KW_CONTINUE):
            self.eat(); self.eat(TT.SEMI)
            return ContinueStmt()

        # Local variable declaration
        if self.match(TT.KW_INT, TT.KW_CHAR, TT.KW_VOID, TT.KW_UNSIGNED,
                       TT.KW_CONST, TT.KW_STATIC, TT.KW_LONG):
            return self._local_decl()

        if self.match(TT.KW_DO):
            self.eat()
            body = self._stmt()
            self.eat(TT.KW_WHILE)
            self.eat(TT.LPAREN)
            cond = self._expr()
            self.eat(TT.RPAREN)
            self.eat(TT.SEMI)
            return DoWhileStmt(body, cond)

        if self.match(TT.KW_SWITCH):
            return self._switch()

        if self.match(TT.KW_GOTO):
            self.eat()
            name = self.eat(TT.IDENT).value
            self.eat(TT.SEMI)
            return GotoStmt(name)

        # Label detection: IDENT followed by COLON (not typedef, not local var)
        if self.match(TT.IDENT) and self.peek2().type == TT.COLON and tok.value not in self.typedefs:
            name = self.eat(TT.IDENT).value
            self.eat(TT.COLON)
            s = self._stmt()
            return LabelStmt(name, s)

        # struct/union local variable
        if self.match(TT.KW_STRUCT, TT.KW_UNION):
            return self._local_decl()

        # typedef alias as local variable type
        if self.match(TT.IDENT) and tok.value in self.typedefs:
            return self._local_decl()

        expr = self._expr()
        self.eat(TT.SEMI)
        return ExprStmt(expr)

    def _if(self) -> IfStmt:
        self.eat(TT.KW_IF)
        self.eat(TT.LPAREN)
        cond = self._expr()
        self.eat(TT.RPAREN)
        then = self._stmt()
        else_ = None
        if self.match(TT.KW_ELSE):
            self.eat()
            else_ = self._stmt()
        return IfStmt(cond, then, else_)

    def _for(self) -> ForStmt:
        self.eat(TT.KW_FOR)
        self.eat(TT.LPAREN)
        init = None
        if not self.match(TT.SEMI):
            if self.match(TT.KW_INT, TT.KW_CHAR, TT.KW_UNSIGNED, TT.KW_LONG):
                typ = self._type()
                name = self.eat(TT.IDENT).value
                iv = None
                if self.match(TT.EQ):
                    self.eat(); iv = self._expr()
                init = VarDecl(typ, name, iv)
            else:
                init = ExprStmt(self._expr())
        self.eat(TT.SEMI)
        cond = None if self.match(TT.SEMI) else self._expr()
        self.eat(TT.SEMI)
        step = None if self.match(TT.RPAREN) else self._expr()
        self.eat(TT.RPAREN)
        body = self._stmt()
        return ForStmt(init, cond, step, body)

    def _switch(self):
        self.eat(TT.KW_SWITCH)
        self.eat(TT.LPAREN)
        expr = self._expr()
        self.eat(TT.RPAREN)
        self.eat(TT.LBRACE)
        cases = []
        while not self.match(TT.RBRACE) and not self.match(TT.EOF):
            if self.match(TT.KW_CASE):
                self.eat()
                val = self._expr()
                self.eat(TT.COLON)
                stmts = []
                while not self.match(TT.KW_CASE, TT.KW_DEFAULT, TT.RBRACE, TT.EOF):
                    stmts.append(self._stmt())
                cases.append((CaseClause(val), stmts))
            elif self.match(TT.KW_DEFAULT):
                self.eat()
                self.eat(TT.COLON)
                stmts = []
                while not self.match(TT.KW_CASE, TT.KW_DEFAULT, TT.RBRACE, TT.EOF):
                    stmts.append(self._stmt())
                cases.append((CaseClause(None), stmts))
            else:
                break
        self.eat(TT.RBRACE)
        return SwitchStmt(expr, cases)

    def _local_decl(self):
        if self.match(TT.KW_STATIC):
            self.eat()
        if self.match(TT.KW_CONST):
            self.eat()

        # Try function pointer local: ret_type (*name)(params) [= init];
        saved_pos = self.pos
        try:
            ret_type = self._type()
            if not self.match(TT.LPAREN):
                raise ParseError("not a fnptr")
            self.eat()
            if self.match(TT.STAR):
                self.eat()
                fp_name = self.eat(TT.IDENT).value
                self.eat(TT.RPAREN)
                self.eat(TT.LPAREN)
                fn_params = self._fnptr_param_types()
                self.eat(TT.RPAREN)
                fnptr_type = CType('int', is_fnptr=True, fn_ret=ret_type, fn_params=fn_params)
                fp_init = None
                if self.match(TT.EQ):
                    self.eat(); fp_init = self._expr()
                self.eat(TT.SEMI)
                return VarDecl(fnptr_type, fp_name, fp_init)
            else:
                raise ParseError("not a fnptr")
        except ParseError:
            self.pos = saved_pos

        typ = self._type()
        stmts = []
        name = self.eat(TT.IDENT).value
        # Array
        array_sizes = []
        while self.match(TT.LBRACKET):
            self.eat()
            if self.match(TT.RBRACKET):
                array_sizes.append(0); self.eat()
            else:
                array_sizes.append(self._const_int()); self.eat(TT.RBRACKET)
        if array_sizes:
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth, array_sizes, typ.struct_name)
        init = None
        if self.match(TT.EQ):
            self.eat(); init = self._init_value(typ)
        # Auto-size: char msg[] = {'H','i',0}
        if isinstance(init, InitList) and typ.array_sizes and typ.array_sizes[0] == 0:
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth,
                        [len(init.items)] + list(typ.array_sizes[1:]),
                        getattr(typ, 'struct_name', ''))
        stmts.append(VarDecl(typ, name, init))
        while self.match(TT.COMMA):
            self.eat()
            n2 = self.eat(TT.IDENT).value
            i2 = None
            if self.match(TT.EQ):
                self.eat(); i2 = self._expr()
            stmts.append(VarDecl(typ, n2, i2))
        self.eat(TT.SEMI)
        return stmts[0] if len(stmts) == 1 else Block(stmts)

    # ── Expressions ────────────────────────────────────────────────────────

    def _expr(self):
        return self._assign()

    def _assign(self):
        left = self._ternary()
        ops = {TT.EQ: '=', TT.PLUSEQ: '+=', TT.MINUSEQ: '-=',
               TT.STAREQ: '*=', TT.SLASHEQ: '/=', TT.PERCENTEQ: '%=',
               TT.AMPEQ: '&=', TT.PIPEEQ: '|=', TT.CARETEQ: '^=',
               TT.LSHIFTEQ: '<<=', TT.RSHIFTEQ: '>>='}
        if self.peek().type in ops:
            op = ops[self.eat().type]
            right = self._assign()
            return Assign(op, left, right)
        return left

    def _ternary(self):
        cond = self._or()
        if self.match(TT.QUESTION):
            self.eat()
            then = self._expr()
            self.eat(TT.COLON)
            else_ = self._ternary()
            return Ternary(cond, then, else_)
        return cond

    def _or(self):
        left = self._and()
        while self.match(TT.PIPEPIPE):
            self.eat(); right = self._and()
            left = BinOp('||', left, right)
        return left

    def _and(self):
        left = self._bitor()
        while self.match(TT.AMPAMP):
            self.eat(); right = self._bitor()
            left = BinOp('&&', left, right)
        return left

    def _bitor(self):
        left = self._bitxor()
        while self.match(TT.PIPE):
            self.eat(); right = self._bitxor()
            left = BinOp('|', left, right)
        return left

    def _bitxor(self):
        left = self._bitand()
        while self.match(TT.CARET):
            self.eat(); right = self._bitand()
            left = BinOp('^', left, right)
        return left

    def _bitand(self):
        left = self._eq()
        while self.match(TT.AMP):
            self.eat(); right = self._eq()
            left = BinOp('&', left, right)
        return left

    def _eq(self):
        left = self._rel()
        while self.match(TT.EQEQ, TT.NEQ):
            op = self.eat().value; right = self._rel()
            left = BinOp(op, left, right)
        return left

    def _rel(self):
        left = self._shift()
        while self.match(TT.LT, TT.GT, TT.LEQ, TT.GEQ):
            op = self.eat().value; right = self._shift()
            left = BinOp(op, left, right)
        return left

    def _shift(self):
        left = self._add()
        while self.match(TT.LSHIFT, TT.RSHIFT):
            op = self.eat().value; right = self._add()
            left = BinOp(op, left, right)
        return left

    def _add(self):
        left = self._mul()
        while self.match(TT.PLUS, TT.MINUS):
            op = self.eat().value; right = self._mul()
            left = BinOp(op, left, right)
        return left

    def _mul(self):
        left = self._cast()
        while self.match(TT.STAR, TT.SLASH, TT.PERCENT):
            op = self.eat().value; right = self._cast()
            left = BinOp(op, left, right)
        return left

    def _cast(self):
        # (type) expr
        if self.match(TT.LPAREN):
            saved = self.pos
            try:
                self.eat()
                typ = self._type()
                self.eat(TT.RPAREN)
                expr = self._cast()
                return Cast(typ, expr)
            except ParseError:
                self.pos = saved
        return self._unary()

    def _unary(self):
        if self.match(TT.KW_SIZEOF):
            return self._sizeof()
        if self.match(TT.BANG):
            self.eat(); return UnaryOp('!', self._cast())
        if self.match(TT.TILDE):
            self.eat(); return UnaryOp('~', self._cast())
        if self.match(TT.MINUS):
            self.eat(); return UnaryOp('-', self._cast())
        if self.match(TT.PLUS):
            self.eat(); return self._cast()
        if self.match(TT.STAR):
            self.eat(); return Deref(self._cast())
        if self.match(TT.AMP):
            self.eat(); return AddrOf(self._cast())
        if self.match(TT.PLUSPLUS):
            self.eat(); return UnaryOp('++', self._unary())
        if self.match(TT.MINUSMINUS):
            self.eat(); return UnaryOp('--', self._unary())
        return self._postfix()

    def _sizeof(self):
        self.eat(TT.KW_SIZEOF)
        if self.match(TT.LPAREN):
            saved = self.pos
            try:
                self.eat()  # consume '('
                typ = self._type()
                self.eat(TT.RPAREN)
                return SizeofExpr(typ)
            except ParseError:
                self.pos = saved
                self.eat(TT.LPAREN)
                expr = self._expr()
                self.eat(TT.RPAREN)
                return SizeofExpr(expr)
        else:
            expr = self._unary()
            return SizeofExpr(expr)

    def _postfix(self):
        expr = self._primary()
        while True:
            if self.match(TT.LBRACKET):
                self.eat(); idx = self._expr(); self.eat(TT.RBRACKET)
                expr = Index(expr, idx)
            elif self.match(TT.PLUSPLUS):
                self.eat(); expr = UnaryOp('++', expr, prefix=False)
            elif self.match(TT.MINUSMINUS):
                self.eat(); expr = UnaryOp('--', expr, prefix=False)
            elif self.match(TT.DOT):
                self.eat(); field = self.eat(TT.IDENT).value
                expr = FieldAccess(expr, field)
            elif self.match(TT.ARROW):
                self.eat(); field = self.eat(TT.IDENT).value
                expr = FieldAccess(Deref(expr), field)
            elif self.match(TT.LPAREN):
                # indirect call: expr(args) — fnptr variable or (*fp)(args)
                self.eat()
                args = []
                if not self.match(TT.RPAREN):
                    args.append(self._expr())
                    while self.match(TT.COMMA):
                        self.eat(); args.append(self._expr())
                self.eat(TT.RPAREN)
                expr = IndirectCall(expr, args)
            else:
                break
        return expr

    def _primary(self):
        tok = self.peek()

        if tok.type == TT.INT_LIT:
            self.eat(); return IntLit(tok.value)

        if tok.type == TT.CHAR_LIT:
            self.eat(); return IntLit(tok.value)

        if tok.type == TT.STR_LIT:
            self.eat(); return StrLit(tok.value)

        if tok.type == TT.IDENT:
            name = self.eat().value
            if name in self.enum_consts:
                return IntLit(self.enum_consts[name])
            if self.match(TT.LPAREN):
                self.eat()
                args = []
                if not self.match(TT.RPAREN):
                    args.append(self._expr())
                    while self.match(TT.COMMA):
                        self.eat(); args.append(self._expr())
                self.eat(TT.RPAREN)
                return Call(name, args)
            return Var(name)

        if tok.type == TT.LPAREN:
            self.eat(); expr = self._expr(); self.eat(TT.RPAREN)
            return expr

        raise ParseError(f"Line {tok.line}: unexpected {tok.type} ({tok.value!r})")
