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

- `int`, `char`, pointers, arrays, globals and locals;
- functions and stack-based calls;
- `if`, `while`, `for`, `break`, `continue`, `return`;
- arithmetic, comparisons, bitwise operators, assignment and `++`/`--`;
- string literals and simple integer `#define` constants.

There is no full C standard library, optimizer, struct support, or preprocessor.

## Quick Start

Compile a C example to an x16-PRos `.BIN`:

```sh
./prosc examples/cube3d.c -o examples/cube3d.bin --asm -v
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
                       16-bit runtime and x16-PRos API wrappers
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

## Validation

Recent smoke checks:

```sh
./prosc examples/cube3d.c -o examples/cube3d.bin --asm -v
```

The generated cube demo is under the 32 KiB native BIN limit and has been checked
visually in QEMU using `screendump`.
