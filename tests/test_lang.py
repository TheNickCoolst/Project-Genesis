"""Genesis language compiler, type system, optimizer and runtime tests."""
from __future__ import annotations

import random
import unittest

from tests.helpers import run_program, compile_error
from genesis.lang import Compiler, CompileError
from genesis.cpu import EXC_BREAKPOINT


class TestLanguageExecution(unittest.TestCase):
    def test_arithmetic_precedence_and_folding(self):
        m, _ = run_program("""
        fn main() -> int {
            let a: int = 2 + 3 * 4;
            let b: int = (2 + 3) * 4;
            let c: int = 20 / 3;
            let d: int = 20 % 3;
            let e: int = 1 << 5;
            let f: int = -7 / 2;
            return (a + b + c + d + e + f) & 255;
        }
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, 71)

    def test_short_circuit_boolean_operators(self):
        m, _ = run_program("""
        var calls: int = 0;
        fn yes() -> bool { calls += 1; return true; }
        fn no() -> bool { calls += 1; return false; }
        fn main() -> int {
            if false && yes() { return 1; }
            if true || yes() { calls += 10; }
            if true && no() { return 2; }
            if no() || false { return 3; }
            return calls * 10 + 5;
        }
        """)
        # true || yes() skips yes(); the two no() calls run, then calls += 10.
        # calls = 12 -> return 125.
        self.assertEqual(m.exit_code, 125)

    def test_for_loop_break_continue_and_inclusive_range(self):
        m, _ = run_program("""
        fn main() -> int {
            let mut sum: int = 0;
            for i in 0..10 {
                if i == 3 { continue; }
                if i == 8 { break; }
                sum += i;
            }
            let mut k: int = 0;
            for j in 0..=4 { k += 1; }
            return sum + k;
        }
        """)
        self.assertEqual(m.exit_code, 30)

    def test_nested_loops_and_while(self):
        m, _ = run_program("""
        fn main() -> int {
            let mut count: int = 0;
            let mut i: int = 0;
            while i < 4 {
                let mut j: int = 0;
                while j < 4 {
                    if i == j { count += 1; }
                    j += 1;
                }
                i += 1;
            }
            let mut k: int = 0;
            for a in 0..3 {
                for b in 0..3 {
                    count += 1;
                    if b == 1 { break; }
                    k += 1;
                }
            }
            return count + k;
        }
        """)
        # count = 4 equal pairs + 3*(b=0 and b=1 before break) = 10; k = 3 (b=0 only) -> 13.
        self.assertEqual(m.exit_code, 13)

    def test_recursion_and_eight_argument_abi(self):
        m, _ = run_program("""
        fn factorial(n: int) -> int {
            if n <= 1 { return 1; }
            return n * factorial(n - 1);
        }
        fn weighted(a: int, b: int, c: int, d: int, e: int, f: int, g: int, h: int) -> int {
            return a + b*2 + c*3 + d*4 + e*5 + f*6 + g*7 + h*8;
        }
        fn main() -> int {
            let x: int = factorial(5);
            let y: int = weighted(1, 2, 3, 4, 5, 6, 7, 8);
            return (x + y) & 255;
        }
        """)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, (120 + 204) & 255)

    def test_globals_local_arrays_and_compound_assignment(self):
        m, _ = run_program("""
        var table: [int; 4] = [3, 1, 4, 1];
        var counter: int = 5;
        fn bump() -> int {
            counter += 2;
            return counter;
        }
        fn main() -> int {
            let mut local: [int; 3] = [10, 20, 30];
            table[2] = bump();
            let mut t: int = 0;
            for i in 0..4 { t += table[i]; }
            local[1] += table[2];
            local[2] = local[0] - local[1] + 100;  // 10-27+100 = 83
            return t + local[1] + local[2];
        }
        """)
        # t = 3+1+7+1 = 12; local[1]=27; local[2]=83 -> 122
        self.assertEqual(m.exit_code, 122)

    def test_local_array_zero_initialization(self):
        m, _ = run_program("""
        fn main() -> int {
            let mut z: [int; 16];
            z[15] = 9;
            z[3] = 4;
            let mut s: int = 0;
            for i in 0..16 { s += z[i]; }
            return s;
        }
        """)
        self.assertEqual(m.exit_code, 13)

    def test_out_of_bounds_index_traps(self):
        m, _ = run_program("""
        fn main() -> int {
            let a: [int; 3] = [1, 2, 3];
            let mut i: int = 3;
            return a[i];
        }
        """)
        self.assertIsNotNone(m.fault)
        self.assertEqual(m.fault["cause"], EXC_BREAKPOINT)
        self.assertEqual(m.exit_code, 128 + EXC_BREAKPOINT)
        m, _ = run_program("""
        fn main() -> int {
            let mut a: [int; 3] = [1, 2, 3];
            let mut i: int = 0 - 1;
            a[i] = 9;
            return a[0];
        }
        """)
        self.assertEqual(m.fault["cause"], EXC_BREAKPOINT)

    def test_pointer_and_raw_memory_builtins(self):
        m, _ = run_program("""
        use std;
        fn main() -> int {
            let mut buf: [int; 4];
            let b: int = raw(addr(buf));
            write32(b, 65);
            write32(b + 4, 66);
            write32(b + 8, 67);
            write32(b + 12, 0);
            write8(b + 4, 90);
            puts(as_ptr(b));
            putc(read8(b + 1) + 66);
            println();
            return str_len(as_ptr(b));
        }
        """)
        self.assertEqual(m.output_text(), "AZCB\n")
        self.assertEqual(m.exit_code, 3)

    def test_standard_library_collections_sort_search_strings(self):
        m, _ = run_program("""
        use std;
        fn main() -> int {
            let mut xs: [int; 6] = [9, 3, 7, 1, 5, 3];
            sort_ints(addr(xs), 6);
            for i in 0..6 { print_int(xs[i]); }
            println();
            print_int(parse_int("12345"));
            println();
            print_bool(str_eq("abc", "abc"));
            println();
            print_bool(str_eq("abc", "abd"));
            println();
            print_hex(255);
            println();
            return search_ints(addr(xs), 6, 7);
        }
        """)
        self.assertEqual(m.output_text(), "133579\n12345\ntrue\nfalse\n0x000000FF\n")
        self.assertEqual(m.exit_code, 4)

    def test_std_use_twice_is_idempotent(self):
        m, _ = run_program("""
        use std;
        use std;
        fn main() -> int { puts("ok\\n"); return 0; }
        """)
        self.assertEqual(m.output_text(), "ok\n")
        self.assertEqual(m.exit_code, 0)

    def test_break_outside_loop_is_parse_error(self):
        err = compile_error("fn main() -> int { break; return 0; }")
        self.assertEqual(err.stage, "parser")


class TestOptimizer(unittest.TestCase):
    def test_optimization_levels_are_differentially_equivalent(self):
        source = """
        var g: int = 0;
        fn bump(x: int) -> int { g += x; return g; }
        fn main() -> int {
            let mut a: [int; 4] = [1, 2, 3, 4];
            let mut s: int = 10;
            if 1 + 1 == 2 { s = 10; } else { s = bump(100); }
            for i in 0..4 { s += a[i] * 2; }
            s += 0;
            s = s * 1;
            if false { bump(50); }
            return s + g;
        }
        """
        m0, r0 = run_program(source, opt=0)
        m2, r2 = run_program(source, opt=2)
        self.assertEqual((m0.exit_code, m0.output_text()), (30, ""))
        self.assertEqual((m2.exit_code, m2.output_text()), (30, ""))
        self.assertGreater(r2.opt_stats.folded_expressions, 0)
        self.assertLessEqual(r2.executable.code_size, r0.executable.code_size)

    def test_constant_fold_avoids_division_by_zero_at_runtime(self):
        # The tautology folds; the non-taken branch with /0 is never evaluated.
        m, _ = run_program("""
        fn main() -> int {
            let mut x: int = 5;
            let z: int = 0;
            if 2 + 2 == 4 {
                if false { x = 1 / z; }
            }
            return x;
        }
        """, opt=2)
        self.assertEqual(m.exit_code, 5)

    def test_optimized_and_unoptimized_std_program_equivalent(self):
        source = """
        use std;
        fn main() -> int {
            let mut total: int = 0;
            for i in 1..=10 {
                if i % 2 == 0 { total += i * 3; }
                else { total += i; }
            }
            print_int(total);
            return total & 255;
        }
        """
        m0, _ = run_program(source, opt=0)
        m3, _ = run_program(source, opt=3)
        self.assertEqual(m0.output_text(), m3.output_text())
        self.assertEqual(m0.exit_code, m3.exit_code)


class TestDiagnostics(unittest.TestCase):
    def test_diagnostic_cases(self):
        cases = [
            ("fn main() -> int { let x: int = 1; x = 2; return x; }", "types", "immutable"),
            ("fn main() -> int { return y; }", "types", "unknown variable"),
            ("fn main() -> int { let x: int = true; return x; }", "types", "declared as int"),
            ("fn main() -> int { if 1 { return 1; } return 0; }", "types", "must be bool"),
            ("fn main() -> int { let x: int = 1; }", "types", "without returning"),
            ("fn main() -> int { let x: bool = 1; return 0; }", "types", "declared as bool"),
            ("fn f(a: int) -> int { return a; } fn main() -> int { return f(1, 2); }", "types", "expects 1"),
            ("fn main() -> int { return nope(1); }", "types", "unknown function"),
            ("fn main() -> int { let a: [int; 2] = [1, 2, 3]; return 0; }", "types", "length"),
            ("fn main() -> int { let a: int = [1, 2]; return 0; }", "types", "initialized with"),
            ("fn main() -> int { return; }", "types", "needs a value"),
            ("fn f() { return 1; } fn main() -> int { return 0; }", "types", "void function"),
            ("fn main(x: int) -> int { return x; }", "types", "main must have signature"),
            ("fn f(a: int, a: int) -> int { return a; } fn main() -> int { return 0; }", "types", "duplicate parameter"),
            ("fn main() -> int { let x: int = 1 return x; }", "parser", "expected ';'"),
            ("fn main() -> int { let x: int = ; return 0; }", "parser", "expected an expression"),
            ("fn main() -> int { return 1 @ 2; }", "lexer", "unexpected character"),
            ("fn main() -> int { let x: int = 1 / 0; return x; }", "types", "division by zero"),
        ]
        for src, stage, fragment in cases:
            with self.subTest(fragment=fragment):
                err = compile_error(src)
                self.assertEqual(err.stage, stage)
                self.assertIn(fragment, err.message)
                self.assertGreaterEqual(err.line, 1)
                self.assertIn("error[", str(err))

    def test_diagnostic_has_line_column_and_hint(self):
        src = "fn main() -> int {\n  let x: int = 1;\n  x = 5;\n  return x;\n}\n"
        err = compile_error(src)
        self.assertEqual(err.line, 3)
        self.assertGreater(err.col, 0)
        self.assertIn("let mut", err.hint or str(err))

    def test_missing_main(self):
        err = compile_error("fn helper() -> int { return 1; }")
        self.assertEqual(err.stage, "types")
        self.assertIn("main", err.message)

    def test_duplicate_top_level_declarations(self):
        for src in [
            "const A: int = 1; const A: int = 2; fn main() -> int { return 0; }",
            "var g: int = 1; fn g() -> int { return 0; } fn main() -> int { return 0; }",
            "fn f() {} fn f() {} fn main() -> int { return 0; }",
        ]:
            with self.assertRaises(CompileError) as ctx:
                Compiler().compile_source(src, "dup.gen")
            self.assertEqual(ctx.exception.stage, "types")

    def test_parameter_is_immutable(self):
        err = compile_error("fn f(x: int) -> int { x = 2; return x; } fn main() -> int { return f(1); }")
        self.assertIn("immutable", err.message)

    def test_array_whole_assignment_rejected(self):
        err = compile_error("""
        fn main() -> int {
            let mut a: [int; 2] = [1, 2];
            let b: [int; 2] = [3, 4];
            a = b;
            return 0;
        }
        """)
        self.assertEqual(err.stage, "types")


class TestCompilerFuzz(unittest.TestCase):
    def test_mutated_sources_raise_only_compile_errors(self):
        rng = random.Random(0x5EED)
        base = """
        use std;
        const K: int = 3;
        var g: int = 0;
        fn helper(x: int) -> int { if x > K { return x - K; } return x; }
        fn main() -> int {
            let mut a: [int; 4] = [1, 2, 3, 4];
            let mut s: int = 0;
            for i in 0..4 { s += helper(a[i]); }
            print_int(s);
            return s;
        }
        """
        alphabet = list("(){}[];,+-*/%<>=!&|^~.:_ abcdefghijklmnopqrstuvwxyz0123456789\n\"'")
        compiled = 0
        errors = 0
        for _ in range(90):
            text = base
            # Keep mutations local to the user part so most cases stay short.
            for _ in range(rng.randint(1, 3)):
                op = rng.randrange(3)
                pos = rng.randrange(len(text))
                if op == 0:
                    text = text[:pos] + text[pos + rng.randint(1, 4):]
                elif op == 1:
                    text = text[:pos] + rng.choice(alphabet) + text[pos:]
                else:
                    text = text[:pos] + rng.choice(alphabet) + text[pos + 1:]
            try:
                Compiler(opt_level=0).compile_source(text, "fuzz.gen", link=False)
                compiled += 1
            except CompileError as exc:
                errors += 1
                self.assertGreaterEqual(exc.line, 0)
                self.assertTrue(exc.stage)
        self.assertEqual(compiled + errors, 90)
        self.assertGreater(errors, 0)

    def test_random_token_soup(self):
        rng = random.Random(42)
        tokens = ["fn", "main", "(", ")", "->", "int", "{", "}", "return", "let",
                  "mut", "if", "while", "for", "in", "0", "1", ";", ":", "=",
                  "+", "-", "*", "a", "b", "true", "false", "[", "]", "..", ","]
        for _ in range(100):
            text = " ".join(rng.choice(tokens) for _ in range(rng.randint(1, 25)))
            try:
                Compiler(opt_level=0).compile_source(text, "soup.gen", link=False)
            except CompileError:
                pass


if __name__ == "__main__":
    unittest.main()
