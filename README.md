# py2c — A Production-Style C Compiler Written in Python

`py2c` is a complete, modular C compiler implemented in Python. It compiles C source code through all standard compiler phases — preprocessing, lexing, parsing, semantic analysis, IR generation, optimization, x86-64 code generation, object file emission, and linking — producing native Linux executables.
 
 [I built this mostly for shits and giggles tho, just a fun project😋] 
---

## Architecture

```
C Source (.c)
      │
      ▼
┌─────────────────────┐
│   Preprocessor      │  #include, #define, #ifdef, macros
└─────────────────────┘
      │  preprocessed text
      ▼
┌─────────────────────┐
│   Lexer             │  tokenize into Token stream
└─────────────────────┘
      │  []Token
      ▼
┌─────────────────────┐
│   Parser            │  recursive descent → AST
└─────────────────────┘
      │  TranslationUnit AST
      ▼
┌─────────────────────┐
│  Semantic Analyzer  │  type checking, symbol resolution
└─────────────────────┘
      │  annotated AST
      ▼
┌─────────────────────┐
│   IR Builder        │  three-address code IR
└─────────────────────┘
      │  IRModule
      ▼
┌─────────────────────┐
│  Optimizer          │  constant folding, DCE, strength reduction
└─────────────────────┘
      │  optimized IRModule
      ▼
┌─────────────────────┐
│  x86-64 CodeGen     │  GAS assembly output
└─────────────────────┘
      │  .s assembly
      ▼
┌─────────────────────┐
│  ELF Writer         │  invokes GNU 'as' → .o object file
└─────────────────────┘
      │  .o object file
      ▼
┌─────────────────────┐
│  Linker Interface   │  invokes gcc/ld → executable
└─────────────────────┘
      │
      ▼
  Executable
```

---

## Installation

```bash
git clone https://github.com/example/py2c
cd py2c
pip install -e .
```

**Requirements:**
- Python 3.10+
- GNU binutils (`as`, `ld`) for object file emission
- `gcc` or `cc` for linking (handles C runtime startup)

---

## Usage

```bash
# Compile and link a C program
py2c hello.c

# Compile to object file only
py2c -c hello.c -o hello.o

# Output assembly only
py2c -S hello.c

# Preprocess only
py2c -E hello.c

# With optimization
py2c -O2 -o myprogram main.c util.c

# Debug: dump IR
py2c --dump-ir hello.c

# Debug: dump AST
py2c --dump-ast hello.c

# With include paths and defines
py2c -I./include -DDEBUG=1 -o prog main.c
```

---

## Supported C Features

### Types
| Type | Supported |
|------|-----------|
| `void` | ✅ |
| `char`, `unsigned char` | ✅ |
| `short`, `unsigned short` | ✅ |
| `int`, `unsigned int` | ✅ |
| `long`, `unsigned long` | ✅ |
| `float`, `double` | ✅ (parse/semantic) |
| Pointers `T*` | ✅ |
| Arrays `T[N]` | ✅ |
| `struct` | ✅ |
| `union` | ✅ |
| `enum` | ✅ |
| `typedef` | ✅ |

### Expressions
- Arithmetic: `+ - * / %`
- Bitwise: `& | ^ ~ << >>`
- Logical: `&& || !` (with short-circuit)
- Comparison: `== != < > <= >=`
- Assignment: `= += -= *= /= %= &= |= ^= <<= >>=`
- Increment/decrement: `++ --` (prefix and postfix)
- Address-of: `&`, dereference: `*`
- Member access: `.` and `->`
- Array subscript: `[]`
- Function calls
- Cast: `(type) expr`
- sizeof
- Ternary: `? :`
- Comma operator

### Statements
- `if`/`else`
- `while`
- `do`/`while`
- `for`
- `switch`/`case`/`default`
- `break`, `continue`
- `return`
- `goto` and labels

### Preprocessor
- `#include <...>` and `#include "..."`
- `#define` (object-like and function-like macros)
- `#undef`
- `#ifdef`, `#ifndef`, `#if`, `#elif`, `#else`, `#endif`
- `#error`, `#warning`
- Built-in headers: `stdio.h`, `stdlib.h`, `string.h`, `math.h`, `stdbool.h`, `stddef.h`, `limits.h`

---

## Project Structure

```
py2c/
├── README.md
├── pyproject.toml
├── py2c/
│   ├── cli/
│   │   └── main.py           ← Compiler driver / CLI
│   ├── preprocessor/
│   │   ├── preprocessor.py   ← Main preprocessor
│   │   ├── macros.py         ← Macro expansion
│   │   ├── includes.py       ← #include handling
│   │   └── conditional.py    ← #if/#ifdef/#ifndef
│   ├── lexer/
│   │   ├── tokenizer.py      ← Lexer (hand-written)
│   │   ├── tokens.py         ← Token type definitions
│   │   └── keywords.py       ← C keyword table
│   ├── parser/
│   │   ├── parser.py         ← Recursive descent parser
│   │   ├── ast_nodes.py      ← All AST node types
│   │   └── grammar.py        ← BNF grammar documentation
│   ├── semantic/
│   │   ├── semantic_analyzer.py  ← Type checker + symbol resolver
│   │   ├── symbol_table.py       ← Scoped symbol table
│   │   └── type_system.py        ← Type sizes, compatibility
│   ├── ir/
│   │   ├── ir_nodes.py       ← IR instruction/block/function/module
│   │   ├── ir_builder.py     ← AST → IR translation
│   │   └── control_flow_graph.py ← CFG construction
│   ├── optimizer/
│   │   ├── constant_folding.py      ← Fold compile-time constants
│   │   ├── dead_code_elimination.py ← Remove unreachable/unused code
│   │   ├── strength_reduction.py    ← Replace expensive ops
│   │   └── peephole.py              ← Local pattern matching
│   ├── codegen/
│   │   ├── x86_codegen.py    ← x86-64 GAS assembly generation
│   │   ├── register_allocator.py ← Stack-based allocation
│   │   └── stack_frame.py    ← Frame layout documentation
│   ├── backend/
│   │   ├── elf_writer.py     ← ELF object file generation
│   │   ├── relocation.py     ← Relocation entry types
│   │   └── linker_interface.py ← Invoke ld/gcc linker
│   └── utils/
│       ├── diagnostics.py    ← Error/warning reporting
│       └── source_map.py     ← Source location tracking
└── tests/
    ├── test_compiler.py      ← Unit test suite
    └── test_programs/
        ├── hello_world.c
        ├── factorial.c
        ├── fibonacci.c
        ├── arithmetic.c
        ├── pointers.c
        ├── structs.c
        └── bubblesort.c
```

---

## Intermediate Representation

py2c uses a three-address code (TAC) IR with basic blocks. Example:

```
define i32 @factorial(n):
entry:
  # alloca for n
  t0 = alloca  [name=n, size=8]
  # if (n <= 1) return 1
  t1 = load t0
  t2 = le t1, 1
  branch t2, then_0, else_0
then_0:
  return 1
else_0:
  # return n * factorial(n-1)
  t3 = load t0
  t4 = load t0
  t5 = sub t4, 1
  param t5
  t6 = call @factorial  [args=1]
  t7 = mul t3, t6
  return t7
```

---

## Generated x86-64 Assembly

For `int add(int a, int b) { return a + b; }`:

```asm
	.globl	add
	.type	add, @function
add:
	pushq	%rbp
	movq	%rsp, %rbp
	subq	$48, %rsp
	movq	%rdi, -8(%rbp)     # save arg a
	movq	%rsi, -16(%rbp)    # save arg b
	# load a, load b, add
	movq	-8(%rbp), %rax
	movq	-16(%rbp), %rcx
	addq	%rcx, %rax
	# return
	leave
	ret
	.size	add, .-add
```

---

## Optimization Passes

| Pass | Description |
|------|-------------|
| Constant Folding | `2 + 3` → `5` at compile time |
| Dead Code Elimination | Remove unused temporaries and unreachable blocks |
| Strength Reduction | `x * 4` → `x << 2`, `x / 2` → `x >> 1` |
| Peephole | Local instruction pattern simplification |

---

## ABI: System V AMD64

py2c follows the System V AMD64 Application Binary Interface:

- Integer/pointer arguments: `RDI, RSI, RDX, RCX, R8, R9`
- Return value: `RAX`
- Callee-saved: `RBX, R12-R15, RBP`
- Caller-saved: `RAX, RCX, RDX, RSI, RDI, R8-R11`
- Stack aligned to 16 bytes before `CALL`

---

## Running Tests

```bash
cd py2c
python tests/test_compiler.py
```

---

## Example: Compile Hello World

```bash
// # Write hello.c
// cat > hello.c << 'EOF'
#include <stdio.h>
int main(void) {
    printf("Hello, World!\n");
    return 0;
}
EOF

// # Compile with py2c
// py2c hello.c -o hello

// # Run
// ./hello
// # → Hello, World!

// # Inspect assembly
// py2c -S hello.c
// cat hello.s

// # Inspect IR
// py2c --dump-ir hello.c
```

---

## License

MIT License. See LICENSE file.
