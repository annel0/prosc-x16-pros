import struct
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROSC = ROOT / "prosc"


class CompilerRegressionTests(unittest.TestCase):
    def compile_source(self, source: str, *, ple: bool = False,
                       headers: dict[str, str] | None = None,
                       logo: bytes | None = None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name)
        src = work / "test.c"
        out = work / ("test.ple" if ple else "test.bin")
        src.write_text(source, encoding="utf-8")

        cmd = [str(PROSC), str(src), "-o", str(out), "--asm"]
        if headers:
            include_dir = work / "include"
            include_dir.mkdir()
            for name, contents in headers.items():
                header = include_dir / name
                header.parent.mkdir(parents=True, exist_ok=True)
                header.write_text(contents, encoding="utf-8")
            cmd.extend(["-I", str(include_dir)])
        if ple:
            cmd.append("--ple")
        if logo is not None:
            logo_path = work / "logo.raw"
            logo_path.write_bytes(logo)
            cmd.extend(["--logo", str(logo_path)])
        result = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return out.read_bytes(), out.with_suffix(".asm").read_text(encoding="utf-8")

    def test_language_extensions_compile(self):
        source = r"""
enum Mode { MODE_ZERO, MODE_TWO = 2 };
struct Pair { int x; int y; };

int add(int a, int b) { return a + b; }

int main() {
    int values[3] = {1, 2, 3};
    struct Pair pair;
    int (*operation)(int, int) = add;
    int i = 0;

    pair.x = sizeof(struct Pair);
    pair.y = MODE_TWO;
    do {
        i++;
    } while (i < 2);

    switch (pair.y) {
        case MODE_ZERO: goto done;
        case MODE_TWO: pair.x += values[1]; break;
        default: pair.x = 0;
    }
done:
    return operation(pair.x, pair.y);
}
"""
        _, asm = self.compile_source(source)
        self.assertIn("call bx", asm)
        self.assertIn("__UL_done:", asm)

    def test_long_codegen_survives_ple_merge(self):
        source = r"""
long add_long(long left, long right) {
    return left + right;
}

int main() {
    long value = 70000;
    value = add_long(value, 2);
    return value > 65536;
}
"""
        for ple in (False, True):
            with self.subTest(ple=ple):
                _, asm = self.compile_source(source, ple=ple)
                self.assertIn("adc dx, cx", asm)
                self.assertIn("mov [bx+2], dx", asm)
                self.assertIn("add sp, 8", asm)

    def test_ple_header_and_load_table(self):
        source = r"""
int main() {
    int segment = pros_malloc(16);
    char entries[72];
    char task_name[16];
    long total_size;
    int task_base;
    pros_flist(entries, &total_size);
    pros_query_task(0, &task_base);
    pros_task_name(0, task_name);
    pros_free(segment);
    return 0;
}
"""
        logo = bytes(range(64))
        data, asm = self.compile_source(source, ple=True, logo=logo)

        self.assertEqual(data[:4], b"PLE\x01")
        self.assertEqual(data[64:64 + len(logo)], logo)
        self.assertEqual(data[64 + len(logo):64 + 4096], bytes(4096 - len(logo)))
        self.assertEqual(struct.unpack_from("<H", data, 4)[0], 1)
        self.assertEqual(struct.unpack_from("<H", data, 10)[0], 0)
        self.assertEqual(struct.unpack_from("<H", data, 14)[0], 2)

        table_offset = 64 + 4096
        code_segment, code_offset, code_size = struct.unpack_from(
            "<HIH", data, table_offset
        )
        data_segment, data_offset, data_size = struct.unpack_from(
            "<HIH", data, table_offset + 8
        )
        self.assertEqual(code_segment, 0)
        self.assertEqual(data_segment, 1)
        self.assertEqual(code_offset, table_offset + 16)
        self.assertEqual(code_offset % 16, 0)
        self.assertEqual(data_offset % 16, 0)
        self.assertGreater(data_offset, code_offset)
        self.assertLessEqual(code_size, data_offset - code_offset)
        self.assertLess(data_offset - code_offset - code_size, 16)
        self.assertEqual(data_size, len(data) - data_offset)
        self.assertIn("_pros_malloc:", asm)
        self.assertIn("_pros_mouse_state:", asm)
        self.assertIn("_pros_flist:", asm)
        self.assertIn("_pros_query_task:", asm)

    def test_full_long_arithmetic_and_fnptr_typedef(self):
        source = r"""
typedef long (*LongOp)(long, long);

long multiply(long left, long right) { return left * right; }
long divide(long left, long right) { return left / right; }
long remainder(long left, long right) { return left % right; }
unsigned long unsigned_divide(unsigned long left, unsigned long right) {
    return left / right;
}

int main() {
    LongOp operation = multiply;
    long product = operation(70000, 70000);
    long quotient = divide(product, 70000);
    long rest = remainder(product, 70000);
    unsigned long wide = unsigned_divide(4000000000, 70000);
    return quotient > rest && wide > 0;
}
"""
        _, asm = self.compile_source(source)
        self.assertIn("call __long_mul", asm)
        self.assertIn("call __long_divmod", asm)
        self.assertIn("call __ulong_divmod", asm)
        self.assertIn("call bx", asm)

    def test_include_search_path(self):
        header = r"""
#ifndef FEATURE_H
#define FEATURE_H
#define FEATURE_VALUE 7
typedef int FeatureValue;
#endif
"""
        source = r"""
#include <feature.h>
int main() {
    FeatureValue value = FEATURE_VALUE;
    return value;
}
"""
        _, asm = self.compile_source(source, headers={"feature.h": header})
        self.assertIn("mov ax, 7", asm)

    def test_struct_union_and_nested_initializers(self):
        source = r"""
struct Inner { char tag; long value; };
struct Outer { int count; struct Inner items[2]; };
union Number { char byte; long wide; };

struct Outer global_outer = {2, {{1, 70000}, {2, 80000}}};
union Number global_number = {3};

int main() {
    struct Outer local_outer = {1, {{4, 90000}}};
    union Number local_number = {5};
    return sizeof(union Number) == 4 &&
           global_outer.items[1].value == 80000 &&
           local_outer.items[1].value == 0 &&
           local_number.byte == 5;
}
"""
        _, asm = self.compile_source(source)
        self.assertIn("_global_outer:", asm)
        self.assertIn("    dd 70000", asm)
        self.assertIn("    dd 80000", asm)
        self.assertIn("_global_number:", asm)

    def test_ple_data_can_exceed_old_single_segment_budget(self):
        source = r"""
char payload[40000];
int main() {
    payload[39999] = 1;
    return payload[39999];
}
"""
        data, _ = self.compile_source(source, ple=True)
        table_offset = 64 + 4096
        _, code_offset, code_size = struct.unpack_from("<HIH", data, table_offset)
        _, data_offset, data_size = struct.unpack_from("<HIH", data, table_offset + 8)
        self.assertLess(code_size, 0xF000)
        self.assertGreaterEqual(data_size, 40000)
        self.assertGreater(data_offset, code_offset)


if __name__ == "__main__":
    unittest.main()
