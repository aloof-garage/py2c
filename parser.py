"""
Recursive descent C parser.
Implements a full grammar for a large subset of C.
Produces an Abstract Syntax Tree (AST).
"""
from typing import List, Optional, Union
from ..lexer.tokens import Token, TokenKind, TYPE_SPECIFIER_TOKENS, STORAGE_CLASS_TOKENS, TYPE_QUALIFIER_TOKENS
from ..utils.diagnostics import DiagnosticsEngine, CompileError
from .ast_nodes import *


class Parser:
    """
    Recursive descent parser for C.
    Grammar follows the C11 standard with simplifications.
    """

    def __init__(self, tokens: List[Token], filename: str = "<unknown>",
                 diag: DiagnosticsEngine = None):
        self.tokens = tokens
        self.pos = 0
        self.filename = filename
        self.diag = diag or DiagnosticsEngine(filename)
        self.typedef_names: set = set()  # track typedefs for disambiguation

    # ─── Token navigation ────────────────────────────────────────────────

    def peek(self, offset: int = 0) -> Token:
        idx = self.pos + offset
        if idx < len(self.tokens):
            return self.tokens[idx]
        return self.tokens[-1]  # EOF

    def current(self) -> Token:
        return self.peek(0)

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def check(self, *kinds: TokenKind) -> bool:
        return self.current().kind in kinds

    def match(self, *kinds: TokenKind) -> Optional[Token]:
        if self.current().kind in kinds:
            return self.advance()
        return None

    def expect(self, kind: TokenKind, message: str = None) -> Token:
        if self.current().kind != kind:
            tok = self.current()
            msg = message or f"expected {kind.name}, got {tok.value!r}"
            self.diag.error(msg, tok.line, tok.col)
            raise CompileError(msg, tok.line, tok.col)
        return self.advance()

    def error(self, msg: str, tok: Token = None):
        t = tok or self.current()
        self.diag.error(msg, t.line, t.col)
        raise CompileError(msg, t.line, t.col)

    # ─── Type parsing ────────────────────────────────────────────────────

    def is_type_start(self) -> bool:
        tok = self.current()
        if tok.kind in TYPE_SPECIFIER_TOKENS:
            return True
        if tok.kind in STORAGE_CLASS_TOKENS:
            return True
        if tok.kind in TYPE_QUALIFIER_TOKENS:
            return True
        if tok.kind == TokenKind.IDENTIFIER and tok.value in self.typedef_names:
            return True
        return False

    def parse_type_qualifiers(self) -> tuple:
        const = False
        volatile = False
        restrict = False
        while self.current().kind in TYPE_QUALIFIER_TOKENS:
            tok = self.advance()
            if tok.kind == TokenKind.CONST:
                const = True
            elif tok.kind == TokenKind.VOLATILE:
                volatile = True
            elif tok.kind == TokenKind.RESTRICT:
                restrict = True
        return const, volatile, restrict

    def parse_base_type(self) -> TypeSpec:
        """Parse base type specifier (int, char, struct X, etc.)."""
        tok = self.current()
        unsigned = False
        signed_flag = False
        long_count = 0
        base_name = "int"  # default

        # collect type specifiers
        seen_specifiers = []
        while self.current().kind in TYPE_SPECIFIER_TOKENS or \
              (self.current().kind == TokenKind.IDENTIFIER and self.current().value in self.typedef_names):

            ctok = self.current()

            if ctok.kind == TokenKind.UNSIGNED:
                unsigned = True
                self.advance()
            elif ctok.kind == TokenKind.SIGNED:
                signed_flag = True
                self.advance()
            elif ctok.kind == TokenKind.LONG:
                long_count += 1
                self.advance()
            elif ctok.kind == TokenKind.SHORT:
                base_name = "short"
                self.advance()
            elif ctok.kind == TokenKind.INT:
                base_name = "int"
                self.advance()
            elif ctok.kind == TokenKind.CHAR:
                base_name = "char"
                self.advance()
            elif ctok.kind == TokenKind.VOID:
                base_name = "void"
                self.advance()
            elif ctok.kind == TokenKind.FLOAT:
                base_name = "float"
                self.advance()
            elif ctok.kind == TokenKind.DOUBLE:
                base_name = "double"
                self.advance()
            elif ctok.kind == TokenKind.STRUCT:
                return self.parse_struct_type()
            elif ctok.kind == TokenKind.UNION:
                return self.parse_union_type()
            elif ctok.kind == TokenKind.ENUM:
                return self.parse_enum_type()
            elif ctok.kind == TokenKind.IDENTIFIER and ctok.value in self.typedef_names:
                self.advance()
                return TypedefType(ctok.value)
            else:
                break

        return BaseType(base_name, unsigned, signed_flag, long_count)

    def parse_struct_type(self) -> StructType:
        self.expect(TokenKind.STRUCT)
        name = None
        if self.check(TokenKind.IDENTIFIER):
            name = self.advance().value
        fields = None
        if self.match(TokenKind.LBRACE):
            fields = []
            while not self.check(TokenKind.RBRACE, TokenKind.EOF):
                fields.extend(self.parse_field_decls())
            self.expect(TokenKind.RBRACE)
        return StructType(name, fields)

    def parse_union_type(self) -> UnionType:
        self.expect(TokenKind.UNION)
        name = None
        if self.check(TokenKind.IDENTIFIER):
            name = self.advance().value
        fields = None
        if self.match(TokenKind.LBRACE):
            fields = []
            while not self.check(TokenKind.RBRACE, TokenKind.EOF):
                fields.extend(self.parse_field_decls())
            self.expect(TokenKind.RBRACE)
        return UnionType(name, fields)

    def parse_enum_type(self) -> EnumType:
        self.expect(TokenKind.ENUM)
        name = None
        if self.check(TokenKind.IDENTIFIER):
            name = self.advance().value
        enumerators = None
        if self.match(TokenKind.LBRACE):
            enumerators = []
            while not self.check(TokenKind.RBRACE, TokenKind.EOF):
                tok = self.expect(TokenKind.IDENTIFIER)
                value = None
                if self.match(TokenKind.EQ):
                    value = self.parse_conditional_expr()
                enumerators.append(Enumerator(tok.value, value, tok.line, tok.col))
                if not self.match(TokenKind.COMMA):
                    break
            self.expect(TokenKind.RBRACE)
        return EnumType(name, enumerators)

    def parse_field_decls(self) -> List[FieldDecl]:
        self.parse_type_qualifiers()
        base = self.parse_base_type()
        self.parse_type_qualifiers()
        fields = []
        while True:
            typ, name = self.parse_declarator_suffix(base)
            bitfield = None
            if self.match(TokenKind.COLON):
                bitfield = self.parse_conditional_expr()
            tok = self.current()
            fields.append(FieldDecl(typ, name or "", bitfield, tok.line, tok.col))
            if not self.match(TokenKind.COMMA):
                break
        self.expect(TokenKind.SEMICOLON)
        return fields

    def parse_type_spec_full(self) -> TypeSpec:
        """Parse complete type including pointers."""
        self.parse_type_qualifiers()
        base = self.parse_base_type()
        self.parse_type_qualifiers()
        while self.match(TokenKind.STAR):
            self.parse_type_qualifiers()
            base = PointerType(base)
        return base

    def parse_declarator_suffix(self, base: TypeSpec) -> tuple:
        """Parse pointer/array/function suffixes. Returns (type, name)."""
        # pointers
        while self.match(TokenKind.STAR):
            self.parse_type_qualifiers()
            base = PointerType(base)

        name = None
        if self.check(TokenKind.IDENTIFIER):
            name = self.advance().value

        # array brackets
        while self.match(TokenKind.LBRACKET):
            size = None
            if not self.check(TokenKind.RBRACKET):
                size = self.parse_assignment_expr()
            self.expect(TokenKind.RBRACKET)
            base = ArrayType(base, size)

        return base, name

    # ─── Declarations ────────────────────────────────────────────────────

    def parse_storage_class(self) -> Optional[str]:
        tok = self.current()
        if tok.kind in STORAGE_CLASS_TOKENS:
            self.advance()
            return tok.value
        return None

    def parse_declaration(self) -> Union[VarDecl, FuncDecl, TypedefDecl]:
        """Parse a top-level or local declaration."""
        tok = self.current()
        line, col = tok.line, tok.col

        storage = self.parse_storage_class()

        # typedef
        if storage == "typedef":
            return self.parse_typedef(line, col)

        self.parse_type_qualifiers()
        base_type = self.parse_base_type()
        self.parse_type_qualifiers()

        # collect declarators
        declarators = []

        # Parse first declarator
        typ, name = self.parse_declarator_suffix(base_type)

        if name is None and self.check(TokenKind.SEMICOLON):
            # Anonymous struct/union/enum
            self.expect(TokenKind.SEMICOLON)
            return VarDecl(storage, typ, [], line, col)

        # Function definition/declaration
        if self.check(TokenKind.LPAREN) and isinstance(typ, (BaseType, PointerType, TypedefType)):
            # It could be: int name(params) { ... }
            # The name was already parsed above as part of declarator suffix
            # Let's back up and re-parse as function
            return self.parse_func_decl(storage, base_type, name, line, col)

        # Variable declaration
        init = None
        if self.match(TokenKind.EQ):
            init = self.parse_initializer()
        declarators.append(Declarator(name or "_anon", typ, init, line, col))

        while self.match(TokenKind.COMMA):
            typ2, name2 = self.parse_declarator_suffix(base_type)
            init2 = None
            if self.match(TokenKind.EQ):
                init2 = self.parse_initializer()
            declarators.append(Declarator(name2 or "_anon", typ2, init2, line, col))

        self.expect(TokenKind.SEMICOLON)
        return VarDecl(storage, base_type, declarators, line, col)

    def parse_typedef(self, line: int, col: int) -> TypedefDecl:
        self.parse_type_qualifiers()
        base = self.parse_base_type()
        self.parse_type_qualifiers()
        typ, name = self.parse_declarator_suffix(base)
        if name is None:
            self.error("typedef requires a name")
        self.expect(TokenKind.SEMICOLON)
        self.typedef_names.add(name)
        return TypedefDecl(typ, name, line, col)

    def parse_func_decl(self, storage, return_type, name, line, col) -> FuncDecl:
        """Parse function declaration or definition."""
        self.expect(TokenKind.LPAREN)
        params, variadic = self.parse_params()
        self.expect(TokenKind.RPAREN)

        body = None
        if self.check(TokenKind.LBRACE):
            body = self.parse_compound_stmt()
        else:
            self.expect(TokenKind.SEMICOLON)

        return FuncDecl(storage, return_type, name, params, variadic, body, line, col)

    def parse_params(self) -> tuple:
        """Returns (params, variadic)."""
        params = []
        variadic = False

        if self.check(TokenKind.RPAREN):
            return params, variadic

        if self.check(TokenKind.VOID) and self.peek(1).kind == TokenKind.RPAREN:
            self.advance()
            return params, variadic

        while True:
            if self.match(TokenKind.ELLIPSIS):
                variadic = True
                break

            if not self.is_type_start():
                break

            tok = self.current()
            self.parse_type_qualifiers()
            base = self.parse_base_type()
            self.parse_type_qualifiers()
            typ, name = self.parse_declarator_suffix(base)
            params.append(Param(typ, name, tok.line, tok.col))

            if not self.match(TokenKind.COMMA):
                break

        return params, variadic

    def parse_initializer(self) -> Expr:
        """Parse variable initializer (= <expr> or = { ... })."""
        if self.check(TokenKind.LBRACE):
            return self.parse_initializer_list()
        return self.parse_assignment_expr()

    def parse_initializer_list(self) -> InitializerList:
        tok = self.current()
        self.expect(TokenKind.LBRACE)
        items = []
        while not self.check(TokenKind.RBRACE, TokenKind.EOF):
            items.append(self.parse_assignment_expr())
            if not self.match(TokenKind.COMMA):
                break
        self.expect(TokenKind.RBRACE)
        return InitializerList(items, tok.line, tok.col)

    # ─── Statements ──────────────────────────────────────────────────────

    def parse_stmt(self) -> Stmt:
        tok = self.current()

        if tok.kind == TokenKind.LBRACE:
            return self.parse_compound_stmt()
        elif tok.kind == TokenKind.IF:
            return self.parse_if()
        elif tok.kind == TokenKind.WHILE:
            return self.parse_while()
        elif tok.kind == TokenKind.DO:
            return self.parse_do_while()
        elif tok.kind == TokenKind.FOR:
            return self.parse_for()
        elif tok.kind == TokenKind.SWITCH:
            return self.parse_switch()
        elif tok.kind == TokenKind.RETURN:
            return self.parse_return()
        elif tok.kind == TokenKind.BREAK:
            self.advance()
            self.expect(TokenKind.SEMICOLON)
            return BreakStmt(tok.line, tok.col)
        elif tok.kind == TokenKind.CONTINUE:
            self.advance()
            self.expect(TokenKind.SEMICOLON)
            return ContinueStmt(tok.line, tok.col)
        elif tok.kind == TokenKind.GOTO:
            self.advance()
            label = self.expect(TokenKind.IDENTIFIER).value
            self.expect(TokenKind.SEMICOLON)
            return GotoStmt(label, tok.line, tok.col)
        elif tok.kind == TokenKind.CASE:
            self.advance()
            val = self.parse_conditional_expr()
            self.expect(TokenKind.COLON)
            return CaseStmt(val, tok.line, tok.col)
        elif tok.kind == TokenKind.DEFAULT:
            self.advance()
            self.expect(TokenKind.COLON)
            return DefaultStmt(tok.line, tok.col)
        elif tok.kind == TokenKind.IDENTIFIER and self.peek(1).kind == TokenKind.COLON:
            # Label
            name = self.advance().value
            self.advance()  # colon
            stmt = self.parse_stmt()
            return LabelStmt(name, stmt, tok.line, tok.col)
        elif tok.kind == TokenKind.SEMICOLON:
            self.advance()
            return ExprStmt(None, tok.line, tok.col)
        else:
            expr = self.parse_expr()
            self.expect(TokenKind.SEMICOLON)
            return ExprStmt(expr, tok.line, tok.col)

    def parse_compound_stmt(self) -> CompoundStmt:
        tok = self.current()
        self.expect(TokenKind.LBRACE)
        items = []
        while not self.check(TokenKind.RBRACE, TokenKind.EOF):
            if self.is_type_start():
                items.append(self.parse_declaration())
            else:
                items.append(self.parse_stmt())
        self.expect(TokenKind.RBRACE)
        return CompoundStmt(items, tok.line, tok.col)

    def parse_if(self) -> IfStmt:
        tok = self.advance()  # if
        self.expect(TokenKind.LPAREN)
        cond = self.parse_expr()
        self.expect(TokenKind.RPAREN)
        then_body = self.parse_stmt()
        else_body = None
        if self.match(TokenKind.ELSE):
            else_body = self.parse_stmt()
        return IfStmt(cond, then_body, else_body, tok.line, tok.col)

    def parse_while(self) -> WhileStmt:
        tok = self.advance()
        self.expect(TokenKind.LPAREN)
        cond = self.parse_expr()
        self.expect(TokenKind.RPAREN)
        body = self.parse_stmt()
        return WhileStmt(cond, body, tok.line, tok.col)

    def parse_do_while(self) -> DoWhileStmt:
        tok = self.advance()
        body = self.parse_stmt()
        self.expect(TokenKind.WHILE)
        self.expect(TokenKind.LPAREN)
        cond = self.parse_expr()
        self.expect(TokenKind.RPAREN)
        self.expect(TokenKind.SEMICOLON)
        return DoWhileStmt(body, cond, tok.line, tok.col)

    def parse_for(self) -> ForStmt:
        tok = self.advance()
        self.expect(TokenKind.LPAREN)

        init = None
        if not self.check(TokenKind.SEMICOLON):
            if self.is_type_start():
                init = self.parse_declaration()
            else:
                expr = self.parse_expr()
                self.expect(TokenKind.SEMICOLON)
                init = ExprStmt(expr)
        else:
            self.expect(TokenKind.SEMICOLON)

        cond = None
        if not self.check(TokenKind.SEMICOLON):
            cond = self.parse_expr()
        self.expect(TokenKind.SEMICOLON)

        update = None
        if not self.check(TokenKind.RPAREN):
            update = self.parse_expr()
        self.expect(TokenKind.RPAREN)

        body = self.parse_stmt()
        return ForStmt(init, cond, update, body, tok.line, tok.col)

    def parse_switch(self) -> SwitchStmt:
        tok = self.advance()
        self.expect(TokenKind.LPAREN)
        expr = self.parse_expr()
        self.expect(TokenKind.RPAREN)
        body = self.parse_stmt()
        return SwitchStmt(expr, body, tok.line, tok.col)

    def parse_return(self) -> ReturnStmt:
        tok = self.advance()
        value = None
        if not self.check(TokenKind.SEMICOLON):
            value = self.parse_expr()
        self.expect(TokenKind.SEMICOLON)
        return ReturnStmt(value, tok.line, tok.col)

    # ─── Expressions (Pratt-style precedence climbing) ────────────────────

    def parse_expr(self) -> Expr:
        return self.parse_comma_expr()

    def parse_comma_expr(self) -> Expr:
        exprs = [self.parse_assignment_expr()]
        while self.match(TokenKind.COMMA):
            exprs.append(self.parse_assignment_expr())
        if len(exprs) == 1:
            return exprs[0]
        tok = self.current()
        return CommaExpr(exprs, tok.line, tok.col)

    ASSIGN_OPS = {
        TokenKind.EQ, TokenKind.PLUS_EQ, TokenKind.MINUS_EQ,
        TokenKind.STAR_EQ, TokenKind.SLASH_EQ, TokenKind.PERCENT_EQ,
        TokenKind.AMP_EQ, TokenKind.PIPE_EQ, TokenKind.CARET_EQ,
        TokenKind.LSHIFT_EQ, TokenKind.RSHIFT_EQ,
    }

    def parse_assignment_expr(self) -> Expr:
        left = self.parse_conditional_expr()
        tok = self.current()
        if tok.kind in self.ASSIGN_OPS:
            op = tok.value
            self.advance()
            right = self.parse_assignment_expr()  # right-associative
            return Assignment(op, left, right, tok.line, tok.col)
        return left

    def parse_conditional_expr(self) -> Expr:
        cond = self.parse_logical_or()
        if self.match(TokenKind.QUESTION):
            then_expr = self.parse_expr()
            self.expect(TokenKind.COLON)
            else_expr = self.parse_conditional_expr()
            return TernaryOp(cond, then_expr, else_expr)
        return cond

    def parse_logical_or(self) -> Expr:
        return self._parse_binop(self.parse_logical_and,
                                 {TokenKind.PIPE_PIPE: '||'})

    def parse_logical_and(self) -> Expr:
        return self._parse_binop(self.parse_bitwise_or,
                                 {TokenKind.AND_AND: '&&'})

    def parse_bitwise_or(self) -> Expr:
        return self._parse_binop(self.parse_bitwise_xor,
                                 {TokenKind.PIPE: '|'})

    def parse_bitwise_xor(self) -> Expr:
        return self._parse_binop(self.parse_bitwise_and,
                                 {TokenKind.CARET: '^'})

    def parse_bitwise_and(self) -> Expr:
        return self._parse_binop(self.parse_equality,
                                 {TokenKind.AMPERSAND: '&'})

    def parse_equality(self) -> Expr:
        return self._parse_binop(self.parse_relational,
                                 {TokenKind.EQ_EQ: '==', TokenKind.BANG_EQ: '!='})

    def parse_relational(self) -> Expr:
        return self._parse_binop(self.parse_shift,
                                 {TokenKind.LT: '<', TokenKind.GT: '>',
                                  TokenKind.LT_EQ: '<=', TokenKind.GT_EQ: '>='})

    def parse_shift(self) -> Expr:
        return self._parse_binop(self.parse_additive,
                                 {TokenKind.LSHIFT: '<<', TokenKind.RSHIFT: '>>'})

    def parse_additive(self) -> Expr:
        return self._parse_binop(self.parse_multiplicative,
                                 {TokenKind.PLUS: '+', TokenKind.MINUS: '-'})

    def parse_multiplicative(self) -> Expr:
        return self._parse_binop(self.parse_cast_expr,
                                 {TokenKind.STAR: '*', TokenKind.SLASH: '/',
                                  TokenKind.PERCENT: '%'})

    def _parse_binop(self, sub, ops: dict) -> Expr:
        left = sub()
        while self.current().kind in ops:
            tok = self.advance()
            op = ops[tok.kind]
            right = sub()
            left = BinaryOp(op, left, right, tok.line, tok.col)
        return left

    def parse_cast_expr(self) -> Expr:
        # cast: (type) expr
        if self.check(TokenKind.LPAREN) and self._is_cast():
            tok = self.advance()
            typ = self.parse_type_spec_full()
            self.expect(TokenKind.RPAREN)
            operand = self.parse_cast_expr()
            return Cast(typ, operand, tok.line, tok.col)
        return self.parse_unary()

    def _is_cast(self) -> bool:
        """Look-ahead to determine if (X) is a cast or grouping."""
        saved = self.pos
        try:
            self.advance()  # (
            if not self.is_type_start():
                return False
            # Try to parse a type
            self._skip_type()
            result = self.check(TokenKind.RPAREN)
            return result
        except Exception:
            return False
        finally:
            self.pos = saved

    def _skip_type(self):
        """Skip over a type for look-ahead."""
        self.parse_type_qualifiers()
        self.parse_base_type()
        self.parse_type_qualifiers()
        while self.match(TokenKind.STAR):
            self.parse_type_qualifiers()

    def parse_unary(self) -> Expr:
        tok = self.current()

        if tok.kind == TokenKind.PLUS_PLUS:
            self.advance()
            operand = self.parse_unary()
            return UnaryOp('++', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.MINUS_MINUS:
            self.advance()
            operand = self.parse_unary()
            return UnaryOp('--', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.AMPERSAND:
            self.advance()
            operand = self.parse_cast_expr()
            return UnaryOp('&', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.STAR:
            self.advance()
            operand = self.parse_cast_expr()
            return UnaryOp('*', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.PLUS:
            self.advance()
            operand = self.parse_cast_expr()
            return UnaryOp('+', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.MINUS:
            self.advance()
            operand = self.parse_cast_expr()
            return UnaryOp('-', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.TILDE:
            self.advance()
            operand = self.parse_cast_expr()
            return UnaryOp('~', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.BANG:
            self.advance()
            operand = self.parse_cast_expr()
            return UnaryOp('!', operand, True, tok.line, tok.col)

        elif tok.kind == TokenKind.SIZEOF:
            return self.parse_sizeof()

        return self.parse_postfix()

    def parse_sizeof(self) -> SizeofExpr:
        tok = self.advance()  # sizeof
        if self.check(TokenKind.LPAREN) and self._is_cast():
            self.advance()
            typ = self.parse_type_spec_full()
            self.expect(TokenKind.RPAREN)
            return SizeofExpr(typ, True, tok.line, tok.col)
        operand = self.parse_unary()
        return SizeofExpr(operand, False, tok.line, tok.col)

    def parse_postfix(self) -> Expr:
        expr = self.parse_primary()

        while True:
            tok = self.current()
            if tok.kind == TokenKind.LBRACKET:
                self.advance()
                index = self.parse_expr()
                self.expect(TokenKind.RBRACKET)
                expr = ArraySubscript(expr, index, tok.line, tok.col)

            elif tok.kind == TokenKind.LPAREN:
                self.advance()
                args = []
                if not self.check(TokenKind.RPAREN):
                    args.append(self.parse_assignment_expr())
                    while self.match(TokenKind.COMMA):
                        args.append(self.parse_assignment_expr())
                self.expect(TokenKind.RPAREN)
                expr = FunctionCall(expr, args, tok.line, tok.col)

            elif tok.kind == TokenKind.DOT:
                self.advance()
                member = self.expect(TokenKind.IDENTIFIER).value
                expr = MemberAccess(expr, member, False, tok.line, tok.col)

            elif tok.kind == TokenKind.ARROW:
                self.advance()
                member = self.expect(TokenKind.IDENTIFIER).value
                expr = MemberAccess(expr, member, True, tok.line, tok.col)

            elif tok.kind == TokenKind.PLUS_PLUS:
                self.advance()
                expr = UnaryOp('++', expr, False, tok.line, tok.col)

            elif tok.kind == TokenKind.MINUS_MINUS:
                self.advance()
                expr = UnaryOp('--', expr, False, tok.line, tok.col)

            else:
                break

        return expr

    def parse_primary(self) -> Expr:
        tok = self.current()

        if tok.kind == TokenKind.INTEGER_LITERAL:
            self.advance()
            return IntLiteral(tok.value, tok.line, tok.col)

        elif tok.kind == TokenKind.FLOAT_LITERAL:
            self.advance()
            return FloatLiteral(tok.value, tok.line, tok.col)

        elif tok.kind == TokenKind.CHAR_LITERAL:
            self.advance()
            return CharLiteral(tok.value, tok.line, tok.col)

        elif tok.kind == TokenKind.STRING_LITERAL:
            # Concatenate adjacent string literals
            parts = [tok.value]
            self.advance()
            while self.check(TokenKind.STRING_LITERAL):
                parts.append(self.advance().value)
            return StringLiteral(''.join(parts), tok.line, tok.col)

        elif tok.kind == TokenKind.IDENTIFIER:
            self.advance()
            return Identifier(tok.value, tok.line, tok.col)

        elif tok.kind == TokenKind.LPAREN:
            self.advance()
            expr = self.parse_expr()
            self.expect(TokenKind.RPAREN)
            return expr

        elif tok.kind == TokenKind.LBRACE:
            return self.parse_initializer_list()

        else:
            self.error(f"unexpected token in expression: {tok.value!r}", tok)

    # ─── Translation Unit ─────────────────────────────────────────────────

    def parse(self) -> TranslationUnit:
        decls = []
        while not self.check(TokenKind.EOF):
            try:
                decls.append(self.parse_declaration())
            except CompileError:
                # Error recovery: skip to next semicolon or brace
                while not self.check(TokenKind.EOF, TokenKind.SEMICOLON, TokenKind.RBRACE):
                    self.advance()
                self.match(TokenKind.SEMICOLON)

        return TranslationUnit(decls, self.filename)
