# prosc-x16-pros

`prosc-x16-pros` is a tiny experimental C compiler and graphics demo toolkit for
the original [x16-PRos](https://github.com/PRoX2011/x16-PRos) operating system by
PRoX2011.

It targets x16-PRos native 16-bit real-mode `.BIN` programs loaded at
`0x1000:0x8000`, and includes:

- a small C lexer/parser/code generator written in Python;
- a 16-bit NASM runtime with x16-PRos API wrappers;
- VGA mode `0x13` graphics helpers;
- C examples for text, graphics, Mandelbrot, and a shaded rotating 3D cube.

This is an independent companion project, not part of the upstream x16-PRos
repository.

## Status

Experimental. The compiler supports a deliberately small C subset:

- `int`, `char`, `long`, pointers, arrays, structs/unions, globals and locals;
- functions and stack-based calls;
- direct and indirect calls through function pointers;
- `if`, `while`, `do-while`, `for`, `switch`, `goto`, `break`, `continue`, `return`;
- arithmetic, comparisons, bitwise operators, assignment and `++`/`--`;
- string and array initializers, `enum`, `typedef`, and `sizeof`;
- integer `#define` constants and conditional `#ifdef`/`#ifndef` blocks;
- flat `.BIN` and two-segment `.PLE` output with optional splash logos;
- repeatable `-I` include paths and recursive quoted/angle-bracket includes.

There is no full C standard library, optimizer, linker, or complete C preprocessor.
Notable limitations include designated struct initializers, separate compilation,
and macro features beyond integer constants and conditional compilation.

## Quick Start

Compile a C example to an x16-PRos `.BIN`:

```sh
./prosc examples/cube3d.c -o examples/cube3d.bin --asm -v
```

Build a PLE with custom include directories and a splash logo:

```sh
./prosc app.c --ple -I include --logo logo.raw \
  --desc "My App" --author "dev" -o app.ple
```

Copy it into an x16-PRos floppy image:

```sh
mcopy -o -i ../disk_img/x16pros.img examples/cube3d.bin ::/BIN.DIR/CUBE3D.BIN
```

Boot x16-PRos and run:

```text
CUBE3D
```

## 3D Cube Demo

`examples/cube3d.c` renders a solid rotating cube in VGA mode `0x13` with:

- fixed-point-ish integer transforms;
- stable table-based sine/cosine rotation;
- perspective projection;
- backface culling;
- per-pixel face gradients over a grayscale palette;
- visible-face outlines;
- FPS HUD;
- simple camera controls.

Controls:

- `A` / `D`: rotate around Y
- `W` / `S`: rotate around X
- `Z` / `X`: zoom in/out
- `Space`: pause/resume auto-spin
- `Q` or `Esc`: exit

Example screenshots are in `reports/`.

## Project Layout

```text
prosc                  compiler CLI
src/                   lexer, parser, AST, code generator
runtime/pros_runtime.asm
runtime/pros_ple_runtime.asm
                       BIN and PLE runtimes with x16-PRos API wrappers
include/pros.h         declarations exposed to C programs
examples/              C examples
tools/                 QEMU monitor and screenshot helpers
reports/               captured demo screenshots
```

## Notes on x16-PRos ABI

x16-PRos loads native `.BIN` programs into segment `0x1000` at offset `0x8000`.
The runtime switches the program stack to the program segment so `CS=DS=ES=SS`
during compiled C execution. This matters in real mode because BP-relative local
accesses default to `SS`, while regular register-indirect accesses default to
`DS`.

PLE output uses separate code and data load-table entries. `CS=SS` selects the
code/stack segment, while `DS=ES` selects globals and runtime data. The compiler
reserves the top 4 KiB of the code segment for the stack and enforces the current
128 KiB loader-arena limit.

## Validation

Recent smoke checks:

```sh
python3 -m unittest discover -s tests -v
./prosc examples/cube3d.c -o /tmp/cube3d.bin -v
./prosc examples/cube3d.c --ple -o /tmp/cube3d.ple -v
```

The generated cube demo is under the 32 KiB native BIN limit and has been checked
visually in QEMU using `screendump`.
