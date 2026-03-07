"""
Test suite for the py2c compiler.
Tests each compilation phase independently.
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from py2c.lexer import Lexer
from py2c.lexer.tokens import TokenKind
from py2c.parser import Parser
from py2c.parser.ast_nodes import *
from py2c.semantic import SemanticAnalyzer
from py2c.ir import IRBuilder
from py2c.optimizer import OptimizationPipeline
from py2c.codegen import X86CodeGen
from py2c.preprocessor import Preprocessor
from py2c.utils.diagnostics import DiagnosticsEngine


class TestLexer(unittest.TestCase):

    def lex(self, source):
        lexer = Lexer(source, "<test>")
        return lexer.tokenize()

    def test_integer_literal(self):
        tokens = self.lex("42")
        self.assertEqual(tokens[0].kind, TokenKind.INTEGER_LITERAL)
        self.assertEqual(tokens[0].value, 42)

    def test_hex_literal(self):
        tokens = self.lex("0xFF")
        self.assertEqual(tokens[0].value, 255)

    def test_string_literal(self):
        tokens = self.lex('"hello"')
        self.assertEqual(tokens[0].kind, TokenKind.STRING_LITERAL)
        self.assertEqual(tokens[0].value, "hello")

    def test_char_literal(self):
        tokens = self.lex("'A'")
        self.assertEqual(tokens[0].kind, TokenKind.CHAR_LITERAL)

    def test_escape_sequence(self):
        tokens = self.lex(r'"hello\n"')
        self.assertIn('\n', tokens[0].value)

    def test_keywords(self):
        tokens = self.lex("int if else while return for")
        kinds = [t.kind for t in tokens if t.kind != TokenKind.EOF]
        self.assertIn(TokenKind.INT, kinds)
        self.assertIn(TokenKind.IF, kinds)
        self.assertIn(TokenKind.WHILE, kinds)
        self.assertIn(TokenKind.RETURN, kinds)

    def test_operators(self):
        tokens = self.lex("+ - * / % == != <= >= && ||")
        kinds = [t.kind for t in tokens if t.kind != TokenKind.EOF]
        self.assertIn(TokenKind.PLUS, kinds)
        self.assertIn(TokenKind.EQ_EQ, kinds)
        self.assertIn(TokenKind.AND_AND, kinds)

    def test_line_comment(self):
        tokens = self.lex("int // this is a comment\nfloat")
        kinds = [t.kind for t in tokens if t.kind != TokenKind.EOF]
        self.assertEqual(kinds, [TokenKind.INT, TokenKind.FLOAT])

    def test_block_comment(self):
        tokens = self.lex("int /* comment */ float")
        kinds = [t.kind for t in tokens if t.kind != TokenKind.EOF]
        self.assertEqual(kinds, [TokenKind.INT, TokenKind.FLOAT])

    def test_string_concat(self):
        tokens = self.lex('"hello" " world"')
        # Adjacent string literals remain separate in lexer, merged in parser
        self.assertEqual(tokens[0].kind, TokenKind.STRING_LITERAL)

    def test_eof(self):
        tokens = self.lex("")
        self.assertEqual(tokens[-1].kind, TokenKind.EOF)


class TestParser(unittest.TestCase):

    def parse(self, source):
        diag = DiagnosticsEngine("<test>", source)
        lexer = Lexer(source, "<test>", diag)
        tokens = lexer.tokenize()
        parser = Parser(tokens, "<test>", diag)
        return parser.parse(), diag

    def test_hello_world(self):
        ast, diag = self.parse("""
        #include <stdio.h>
        int main(void) {
            return 0;
        }
        """)
        self.assertFalse(diag.has_errors())
        self.assertEqual(len(ast.declarations), 1)
        self.assertIsInstance(ast.declarations[0], FuncDecl)

    def test_variable_declaration(self):
        ast, diag = self.parse("int x = 42;")
        self.assertFalse(diag.has_errors())
        self.assertIsInstance(ast.declarations[0], VarDecl)

    def test_struct_declaration(self):
        ast, diag = self.parse("""
        struct Point {
            int x;
            int y;
        };
        """)
        self.assertFalse(diag.has_errors())

    def test_function_with_params(self):
        ast, diag = self.parse("""
        int add(int a, int b) {
            return a + b;
        }
        """)
        self.assertFalse(diag.has_errors())
        func = ast.declarations[0]
        self.assertIsInstance(func, FuncDecl)
        self.assertEqual(len(func.params), 2)

    def test_if_else(self):
        ast, diag = self.parse("""
        int abs_val(int x) {
            if (x < 0) {
                return -x;
            } else {
                return x;
            }
        }
        """)
        self.assertFalse(diag.has_errors())

    def test_for_loop(self):
        ast, diag = self.parse("""
        int sum(int n) {
            int s = 0;
            int i;
            for (i = 0; i < n; i++) {
                s += i;
            }
            return s;
        }
        """)
        self.assertFalse(diag.has_errors())

    def test_while_loop(self):
        ast, diag = self.parse("""
        int countdown(int n) {
            while (n > 0) { n--; }
            return n;
        }
        """)
        self.assertFalse(diag.has_errors())

    def test_pointer_types(self):
        ast, diag = self.parse("int *p; char **pp; void (*fp)(int);")
        # Basic pointer parsing

    def test_array_declaration(self):
        ast, diag = self.parse("int arr[10]; char buf[256];")

    def test_typedef(self):
        ast, diag = self.parse("typedef unsigned long size_t;")
        self.assertFalse(diag.has_errors())

    def test_switch(self):
        ast, diag = self.parse("""
        int test(int x) {
            switch (x) {
                case 0: return 0;
                case 1: return 1;
                default: return -1;
            }
        }
        """)
        self.assertFalse(diag.has_errors())


class TestSemanticAnalyzer(unittest.TestCase):

    def analyze(self, source):
        diag = DiagnosticsEngine("<test>", source)
        lexer = Lexer(source, "<test>", diag)
        tokens = lexer.tokenize()
        parser = Parser(tokens, "<test>", diag)
        ast = parser.parse()
        analyzer = SemanticAnalyzer("<test>", diag)
        result = analyzer.analyze(ast)
        return result, diag

    def test_valid_program(self):
        ok, diag = self.analyze("""
        int x = 5;
        int main(void) {
            int y = x + 1;
            return y;
        }
        """)
        self.assertFalse(diag.has_errors())

    def test_undefined_variable(self):
        ok, diag = self.analyze("""
        int main(void) {
            return undefined_var;
        }
        """)
        self.assertTrue(diag.has_errors())

    def test_break_outside_loop(self):
        ok, diag = self.analyze("""
        int main(void) {
            break;
            return 0;
        }
        """)
        self.assertTrue(diag.has_errors())

    def test_function_call(self):
        ok, diag = self.analyze("""
        int add(int a, int b) { return a + b; }
        int main(void) {
            int r = add(1, 2);
            return r;
        }
        """)
        self.assertFalse(diag.has_errors())


class TestIRBuilder(unittest.TestCase):

    def build_ir(self, source):
        diag = DiagnosticsEngine("<test>", source)
        lexer = Lexer(source, "<test>", diag)
        tokens = lexer.tokenize()
        parser = Parser(tokens, "<test>", diag)
        ast = parser.parse()
        analyzer = SemanticAnalyzer("<test>", diag)
        analyzer.analyze(ast)
        builder = IRBuilder("<test>")
        return builder.build(ast)

    def test_simple_function(self):
        mod = self.build_ir("int main(void) { return 42; }")
        self.assertEqual(len(mod.functions), 1)
        self.assertEqual(mod.functions[0].name, "main")

    def test_arithmetic(self):
        mod = self.build_ir("""
        int add(int a, int b) { return a + b; }
        """)
        func = mod.functions[0]
        # Should have ADD instruction somewhere
        all_instrs = [i for bb in func.blocks for i in bb.instructions]
        from py2c.ir.ir_nodes import IROpcode
        opcodes = [i.opcode for i in all_instrs]
        self.assertIn(IROpcode.ADD, opcodes)

    def test_if_branches(self):
        mod = self.build_ir("""
        int max(int a, int b) {
            if (a > b) return a;
            return b;
        }
        """)
        func = mod.functions[0]
        # Should have multiple blocks
        self.assertGreater(len(func.blocks), 1)


class TestOptimizer(unittest.TestCase):

    def test_constant_folding(self):
        from py2c.optimizer.constant_folding import ConstantFolder
        from py2c.ir.ir_nodes import (IRModule, IRFunction, BasicBlock,
                                        IRInstr, IROpcode, IRConst, TempVar)

        func = IRFunction("test", [], [], "i32")
        bb = func.new_block("entry")
        dest = TempVar("t0")
        bb.append(IRInstr(IROpcode.ADD, dest,
                           IRConst(2), IRConst(3)))

        mod = IRModule("test")
        mod.functions.append(func)

        folder = ConstantFolder()
        n = folder.run(mod)
        self.assertGreater(n, 0)

        # The result should be 5
        instr = bb.instructions[0]
        if instr.opcode == IROpcode.CONST:
            self.assertEqual(instr.op1.value, 5)

    def test_dead_code_elimination(self):
        from py2c.optimizer.dead_code_elimination import DeadCodeEliminator
        from py2c.ir.ir_nodes import (IRModule, IRFunction, BasicBlock,
                                        IRInstr, IROpcode, IRConst, TempVar)

        func = IRFunction("test", [], [], "i32")
        bb = func.new_block("entry")
        # Dead instruction: result never used
        dead_dest = TempVar("dead")
        bb.append(IRInstr(IROpcode.ADD, dead_dest, IRConst(1), IRConst(2)))
        # Return instruction (side effect, not dead)
        bb.append(IRInstr(IROpcode.RETURN, op1=IRConst(0)))

        mod = IRModule("test")
        mod.functions.append(func)

        dce = DeadCodeEliminator()
        n = dce.run(mod)
        self.assertGreater(n, 0)


class TestCodeGen(unittest.TestCase):

    def compile_to_asm(self, source):
        diag = DiagnosticsEngine("<test>", source)
        lexer = Lexer(source, "<test>", diag)
        tokens = lexer.tokenize()
        parser = Parser(tokens, "<test>", diag)
        ast = parser.parse()
        SemanticAnalyzer("<test>", diag).analyze(ast)
        ir = IRBuilder("<test>").build(ast)
        OptimizationPipeline(1).run(ir)
        return X86CodeGen(ir).generate()

    def test_generates_asm(self):
        asm = self.compile_to_asm("int main(void) { return 0; }")
        self.assertIn(".globl\tmain", asm)
        self.assertIn("pushq\t%rbp", asm)
        self.assertIn("ret", asm)

    def test_function_prologue(self):
        asm = self.compile_to_asm("""
        int add(int a, int b) { return a + b; }
        """)
        self.assertIn("add:", asm)
        self.assertIn("pushq\t%rbp", asm)
        self.assertIn("movq\t%rsp, %rbp", asm)

    def test_return_value(self):
        asm = self.compile_to_asm("int answer(void) { return 42; }")
        self.assertIn("$42", asm)
        self.assertIn("rax", asm)


class TestPreprocessor(unittest.TestCase):

    def preprocess(self, source, defines=None):
        pp = Preprocessor("<test>", source, defines=defines or {})
        return pp.process()

    def test_define_object(self):
        result = self.preprocess("#define X 42\nint a = X;")
        self.assertIn("42", result)
        self.assertNotIn("X", result.replace("int a = 42", ""))

    def test_ifdef_true(self):
        result = self.preprocess("""
#define DEBUG 1
#ifdef DEBUG
int debug = 1;
#endif
""")
        self.assertIn("debug", result)

    def test_ifdef_false(self):
        result = self.preprocess("""
#ifdef NODEBUG
int nodebug = 1;
#endif
""")
        self.assertNotIn("nodebug", result)

    def test_ifndef(self):
        result = self.preprocess("""
#ifndef DEFINED
int x = 1;
#endif
""")
        self.assertIn("x = 1", result)

    def test_function_macro(self):
        result = self.preprocess("""
#define MAX(a, b) ((a) > (b) ? (a) : (b))
int m = MAX(3, 5);
""")
        self.assertIn("((3) > (5) ? (3) : (5))", result)

    def test_include_stdio(self):
        result = self.preprocess('#include <stdio.h>\n')
        self.assertIn("printf", result)

    def test_predefined_macros(self):
        result = self.preprocess("int x = __STDC__;")
        self.assertIn("1", result)


if __name__ == "__main__":
    # Run tests
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    test_classes = [
        TestLexer, TestParser, TestSemanticAnalyzer,
        TestIRBuilder, TestOptimizer, TestCodeGen, TestPreprocessor,
    ]

    for cls in test_classes:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
