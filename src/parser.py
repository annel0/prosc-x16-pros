from .lexer import Token, TT
from .ast_nodes import *


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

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
            decls.extend(self._top_decl())
        return Program(decls)

    def _top_decl(self) -> list:
        is_extern = False
        if self.match(TT.KW_EXTERN):
            self.eat(); is_extern = True

        is_static = False
        if self.match(TT.KW_STATIC):
            self.eat(); is_static = True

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
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth, array_sizes)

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

    def _init_value(self, typ: CType):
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
        else:
            tok = self.peek()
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
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth + 1)
        return Param(typ, name)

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
                       TT.KW_CONST, TT.KW_STATIC):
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
            if self.match(TT.KW_INT, TT.KW_CHAR, TT.KW_UNSIGNED):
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

    def _local_decl(self):
        if self.match(TT.KW_STATIC):
            self.eat()
        if self.match(TT.KW_CONST):
            self.eat()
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
            typ = CType(typ.base, typ.unsigned, typ.ptr_depth, array_sizes)
        init = None
        if self.match(TT.EQ):
            self.eat(); init = self._init_value(typ)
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
            elif self.match(TT.ARROW):
                self.eat(); field = self.eat(TT.IDENT).value
                expr = Deref(BinOp('+', expr, IntLit(0)))  # simplified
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
