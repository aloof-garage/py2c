"""
py2c compiler driver — main CLI entry point.

Usage:
  py2c [options] <source.c>

Options:
  -o <file>       Output file (default: a.out or <source>.o)
  -c              Compile only, do not link (output .o file)
  -S              Output assembly only (.s file)
  -E              Preprocess only (output preprocessed source)
  -O0 -O1 -O2    Optimization level (default: -O1)
  -I<dir>         Add include path
  -D<name>[=val]  Define preprocessor macro
  -v              Verbose output
  --dump-ir       Print intermediate representation
  --dump-ast      Print AST structure
  --dump-tokens   Print token stream
  --no-link       Same as -c
  --version       Print version

Examples:
  py2c hello.c                   # Compile and link
  py2c -c hello.c -o hello.o     # Compile to object file
  py2c -S hello.c                # Output assembly
  py2c -E hello.c                # Preprocess only
  py2c -O2 -o prog main.c util.c # Compile and link with optimization
"""

import os
import sys
import argparse
import tempfile
from typing import List, Optional

# Ensure the package is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from py2c import __version__
from py2c.utils.diagnostics import DiagnosticsEngine
from py2c.preprocessor import Preprocessor
from py2c.lexer import Lexer
from py2c.parser import Parser
from py2c.semantic import SemanticAnalyzer
from py2c.ir import IRBuilder
from py2c.optimizer import OptimizationPipeline
from py2c.codegen import X86CodeGen
from py2c.backend import ELFWriter, LinkerInterface


class CompilerDriver:
    """
    Orchestrates all compiler phases for one or more input files.
    """

    def __init__(self, args):
        self.args = args
        self.verbose = args.verbose

    def log(self, msg: str):
        if self.verbose:
            print(f"[py2c] {msg}", file=sys.stderr)

    def compile_file(self, source_path: str, output_path: str,
                      stop_at: str = "link") -> bool:
        """
        Compile a single C source file.
        stop_at: 'preprocess', 'lex', 'parse', 'ir', 'asm', 'object', 'link'
        """
        self.log(f"reading {source_path}")

        try:
            with open(source_path, 'r', encoding='utf-8') as f:
                source = f.read()
        except IOError as e:
            print(f"py2c: error: {e}", file=sys.stderr)
            return False

        filename = os.path.basename(source_path)
        diag = DiagnosticsEngine(source_path, source)

        # ──── Phase 1: Preprocessing ────────────────────────────────────
        self.log("preprocessing...")
        pp = Preprocessor(
            filename=source_path,
            source=source,
            include_paths=self.args.include_dirs,
            defines={d: '1' for d in self.args.defines},
            diag=diag,
        )
        preprocessed = pp.process()

        if stop_at == "preprocess":
            print(preprocessed)
            return True

        if self.args.dump_tokens or stop_at == "lex":
            pass  # fall through to lex

        # ──── Phase 2: Lexing ────────────────────────────────────────────
        self.log("lexing...")
        lexer = Lexer(preprocessed, source_path, diag)
        try:
            tokens = lexer.tokenize()
        except Exception as e:
            return False

        if self.args.dump_tokens:
            for tok in tokens:
                print(tok)
            return True

        if diag.has_errors():
            print(f"py2c: {diag.summary()}", file=sys.stderr)
            return False

        # ──── Phase 3: Parsing ───────────────────────────────────────────
        self.log("parsing...")
        parser = Parser(tokens, source_path, diag)
        try:
            ast = parser.parse()
        except Exception as e:
            if not diag.has_errors():
                print(f"py2c: internal parser error: {e}", file=sys.stderr)
            return False

        if self.args.dump_ast:
            self._dump_ast(ast)
            return True

        if diag.has_errors():
            print(f"py2c: {diag.summary()}", file=sys.stderr)
            return False

        # ──── Phase 4: Semantic Analysis ─────────────────────────────────
        self.log("semantic analysis...")
        analyzer = SemanticAnalyzer(source_path, diag)
        analyzer.analyze(ast)

        if diag.has_errors():
            print(f"py2c: {diag.summary()}", file=sys.stderr)
            return False

        # ──── Phase 5: IR Generation ─────────────────────────────────────
        self.log("generating IR...")
        module_name = os.path.splitext(filename)[0]
        ir_builder = IRBuilder(module_name, diag)
        ir_module = ir_builder.build(ast)

        if self.args.dump_ir:
            print(str(ir_module))

        # ──── Phase 6: Optimization ──────────────────────────────────────
        opt_level = self.args.opt_level
        self.log(f"optimizing (O{opt_level})...")
        pipeline = OptimizationPipeline(opt_level)
        stats = pipeline.run(ir_module)

        if self.verbose:
            for k, v in stats.items():
                if v:
                    self.log(f"  {k}: {v}")

        # ──── Phase 7: Code Generation ───────────────────────────────────
        self.log("generating x86-64 assembly...")
        codegen = X86CodeGen(ir_module)
        asm_source = codegen.generate()

        if stop_at == "asm":
            if output_path.endswith('.s') or output_path == '-':
                if output_path == '-':
                    print(asm_source)
                else:
                    with open(output_path, 'w') as f:
                        f.write(asm_source)
            else:
                # Default .s output
                s_path = os.path.splitext(output_path)[0] + '.s'
                with open(s_path, 'w') as f:
                    f.write(asm_source)
                print(f"Assembly written to {s_path}")
            return True

        # ──── Phase 8: Object File Emission ─────────────────────────────
        self.log("assembling...")
        elf_writer = ELFWriter(diag)
        elf_writer.write_asm_file(asm_source,
                                   output_path.replace('.o', '') + '.s')

        success = elf_writer.write_object(asm_source, output_path)
        if not success:
            return False

        self.log(f"object file written: {output_path}")
        return True

    def _dump_ast(self, ast):
        """Simple AST printer."""
        def _print(node, indent=0):
            prefix = "  " * indent
            if node is None:
                print(f"{prefix}None")
                return
            name = type(node).__name__
            attrs = {}
            for k, v in vars(node).items():
                if k in ('line', 'col', 'resolved_type', 'symbol'):
                    continue
                attrs[k] = v
            print(f"{prefix}{name}", end="")
            simple = {k: v for k, v in attrs.items()
                      if not hasattr(v, '__dict__') and not isinstance(v, list)}
            if simple:
                parts = ', '.join(f"{k}={v!r}" for k, v in
                                  list(simple.items())[:3])
                print(f"({parts})", end="")
            print()
            for k, v in attrs.items():
                if hasattr(v, '__dict__'):
                    _print(v, indent + 1)
                elif isinstance(v, list):
                    for item in v[:10]:
                        _print(item, indent + 1)

        _print(ast)


def parse_args():
    parser = argparse.ArgumentParser(
        prog="py2c",
        description="A production-style C compiler written in Python",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument("inputs", nargs="+", metavar="file.c",
                        help="C source files to compile")
    parser.add_argument("-o", dest="output", default=None,
                        help="Output file")
    parser.add_argument("-c", dest="compile_only", action="store_true",
                        help="Compile only (produce .o file)")
    parser.add_argument("-S", dest="asm_only", action="store_true",
                        help="Compile to assembly (.s file)")
    parser.add_argument("-E", dest="preprocess_only", action="store_true",
                        help="Preprocess only")
    parser.add_argument("-O0", dest="opt_level", action="store_const",
                        const=0, default=1, help="No optimization")
    parser.add_argument("-O1", dest="opt_level", action="store_const",
                        const=1, help="Basic optimization (default)")
    parser.add_argument("-O2", dest="opt_level", action="store_const",
                        const=2, help="Full optimization")
    parser.add_argument("-I", dest="include_dirs", action="append",
                        metavar="DIR", default=[], help="Add include path")
    parser.add_argument("-D", dest="defines", action="append",
                        metavar="NAME[=val]", default=[], help="Define macro")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Verbose output")
    parser.add_argument("--dump-ir", action="store_true",
                        help="Print IR to stdout")
    parser.add_argument("--dump-ast", action="store_true",
                        help="Print AST to stdout")
    parser.add_argument("--dump-tokens", action="store_true",
                        help="Print token stream")
    parser.add_argument("--no-link", action="store_true",
                        help="Same as -c")
    parser.add_argument("--version", action="version",
                        version=f"py2c {__version__}")

    return parser.parse_args()


def main():
    args = parse_args()

    if args.no_link:
        args.compile_only = True

    driver = CompilerDriver(args)
    object_files = []
    success = True

    # Determine stop phase
    if args.preprocess_only:
        stop_at = "preprocess"
    elif args.asm_only:
        stop_at = "asm"
    elif args.compile_only:
        stop_at = "object"
    else:
        stop_at = "object"  # then link below

    # Compile each input file
    for src in args.inputs:
        if not os.path.exists(src):
            print(f"py2c: error: file not found: {src}", file=sys.stderr)
            success = False
            continue

        base = os.path.splitext(os.path.basename(src))[0]

        # Determine output path for this file
        if len(args.inputs) == 1 and args.output:
            if stop_at in ("object", "asm", "preprocess"):
                out = args.output
            else:
                out = base + '.o'
        elif stop_at == "object":
            out = base + '.o'
        elif stop_at == "asm":
            out = base + '.s'
        else:
            out = args.output or '-'

        result = driver.compile_file(src, out, stop_at)
        if not result:
            success = False
        elif stop_at == "object":
            object_files.append(out)

    # Link phase
    if success and not args.compile_only and not args.asm_only \
            and not args.preprocess_only and object_files:
        output = args.output or "a.out"
        linker = LinkerInterface()

        driver.log(f"linking {object_files} → {output}")
        success = linker.link(object_files, output, use_gcc=True)
        if success:
            os.chmod(output, 0o755)
            driver.log(f"executable written: {output}")
            print(f"Compiled successfully: {output}")

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
