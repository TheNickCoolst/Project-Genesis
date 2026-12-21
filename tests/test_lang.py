"""Genesis language compiler, type system, optimizer and runtime tests."""
from __future__ import annotations

from pathlib import Path
import random
import unittest

from tests.helpers import run_program, compile_error
from genesis.lang import Compiler, CompileError
from genesis.lang.ast import INT
from genesis.lang.ir import (
    BasicBlock, Binary, BoundsCheck, Branch, BranchCmp, Call, Const, Copy, IRFunction,
    IRProgram, Imm, Jump, LoadGlobal, Param, Return, Store, StoreGlobal, build_ir,
    compute_liveness,
)
from genesis.lang.ir_opt import IROptStats, _cse, _global_propagate, _licm, optimize_ir
from genesis.lang.lexer import tokenize
from genesis.lang.optimizer import optimize
from genesis.lang.parser import Parser
from genesis.lang.regalloc import ALLOCATABLE_REGS, allocate_registers
from genesis.lang.sema import Analyzer
from genesis.cpu import Machine, EXC_BREAKPOINT, EXC_ARITHMETIC, EXC_SYSCALL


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


class TestDeadFunctionElimination(unittest.TestCase):
    def test_unreachable_std_functions_and_cycles_are_removed(self):
        source = """
        use std;
        fn dead_cycle_a() -> int { return dead_cycle_b(); }
        fn dead_cycle_b() -> int { return dead_cycle_a(); }
        fn dead_with_string() -> int {
            puts("DEAD_STRING_MARKER");
            return 7;
        }
        fn main() -> int { return 5; }
        """
        res = Compiler(opt_level=1).compile_source(source, "dce.gen")
        asm = res.assembly
        self.assertIn("fn_main:", asm)
        self.assertNotIn("fn_heap_alloc:", asm)
        self.assertNotIn("fn_print_int:", asm)
        self.assertNotIn("fn_dead_cycle_a:", asm)
        self.assertNotIn("fn_dead_with_string:", asm)
        self.assertNotIn("DEAD_STRING_MARKER", res.analysis.strings)
        m, _ = run_program(source, opt=1)
        self.assertIsNone(m.fault)
        self.assertEqual(m.exit_code, 5)

    def test_fnptr_trap_handler_and_global_initializer_stay_reachable(self):
        source = """
        var handler: ptr = fnptr(target);
        var interrupt_handler: ptr = fnptr(trap_handler);
        fn target() -> int { return 41; }
        fn trap_handler() -> int { return 7; }
        fn dead() -> int { return 99; }
        fn main() -> int {
            let local_handler: ptr = fnptr(local_handler_fn);
            return call_ptr(handler) + call_ptr(interrupt_handler) + call_ptr(local_handler);
        }
        fn local_handler_fn() -> int { return 3; }
        """
        for opt in (1, 2, 3):
            with self.subTest(opt=opt):
                m, res = run_program(source, opt=opt)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, 51)
                asm = res.assembly
                for kept in ("target", "trap_handler", "local_handler_fn"):
                    self.assertIn(f"fn_{kept}:", asm)
                self.assertNotIn("fn_dead:", asm)
                self.assertIn("g_handler:", asm)
                self.assertIn("g_interrupt_handler:", asm)

    def test_global_fnptr_initializer_is_checked(self):
        err = compile_error("var h: ptr = fnptr(missing);\nfn main() -> int { return 0; }")
        self.assertIn("fnptr", err.message)
        err = compile_error("var h: int = fnptr(main);\nfn main() -> int { return 0; }")
        self.assertIn("initializer", err.message)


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


def _ir_run(source: str, *, opt: int, backend: str = "auto", max_steps: int = 300_000):
    res = Compiler(opt_level=opt, backend=backend).compile_source(source, "diff.gen")
    m = Machine(deterministic=True)
    m.load_executable(res.executable.to_bytes())
    m.run(max_steps)
    return m, res


def _ir_fault(m: Machine):
    return None if m.fault is None else m.fault["cause"]


_IR_OPS = ("+", "-", "*", "&", "|", "^", "<<", ">>")
_IR_CMPS = ("<", "<=", ">", ">=", "==", "!=")
_IR_CONSTS = (0, 1, 2, 3, 5, 7, 8, 13, 31, 32, 100, 255, 256, 32767, 32768,
              65535, 65536, 0x7FFFFFFF, 0x80000000)


def _ir_expr(rng: random.Random, variables: list[str], depth: int) -> str:
    if depth <= 0 or rng.random() < 0.32:
        if variables and rng.random() < 0.65:
            return rng.choice(variables)
        return str(rng.choice(_IR_CONSTS))
    roll = rng.random()
    if roll < 0.12:
        return "(-(" + _ir_expr(rng, variables, depth - 1) + "))"
    if roll < 0.20:
        return "(~(" + _ir_expr(rng, variables, depth - 1) + "))"
    op = rng.choice(_IR_OPS)
    left = _ir_expr(rng, variables, depth - 1)
    right = _ir_expr(rng, variables, depth - 1)
    if op in ("<<", ">>"):
        right = "((" + right + ") & 31)"
    return "((" + left + ") " + op + " (" + right + "))"


def _ir_div_expr(rng: random.Random, variables: list[str], depth: int) -> str:
    left = _ir_expr(rng, variables, depth)
    right = _ir_expr(rng, variables, max(0, depth - 1))
    op = rng.choice(["/", "%"])
    return "((" + left + ") " + op + " (((" + right + ") & 15) + 1))"


def _ir_cond(rng: random.Random, variables: list[str], depth: int) -> str:
    left = _ir_expr(rng, variables, depth)
    right = _ir_expr(rng, variables, depth)
    cond = "((" + left + ") " + rng.choice(_IR_CMPS) + " (" + right + "))"
    if depth > 0 and rng.random() < 0.4:
        other = _ir_cond(rng, variables, depth - 1)
        return "(" + cond + " " + rng.choice(["&&", "||"]) + " " + other + ")"
    if rng.random() < 0.2:
        return "(!" + cond + ")"
    return cond


def _ir_generated_program(seed: int) -> str:
    rng = random.Random(seed)
    lines: list[str] = []
    use_global = rng.random() < 0.5
    if use_global:
        lines.append("var g: int = " + str(rng.randint(0, 9)) + ";")
    params = ["p0", "p1", "p2", "p3", "p4"]
    signature = ", ".join(p + ": int" for p in params)
    lines.append("fn helper(" + signature + ") -> int {")
    lines.append("  let mut h: int = " + _ir_expr(rng, params, 2) + ";")
    if rng.random() < 0.6:
        cond = _ir_cond(rng, params + ["h"], 1)
        then_e = _ir_expr(rng, params + ["h"], 2)
        else_e = _ir_expr(rng, params + ["h"], 2)
        lines.append("  if " + cond + " { h = " + then_e + "; } else { h = " + else_e + "; }")
    lines.append("  return h;")
    lines.append("}")
    lines.append("fn mix(a: int, b: int, c: int) -> int {")
    count = rng.randint(1, 13)
    locals_ = ["v" + str(j) for j in range(count)]
    for j, name in enumerate(locals_):
        init = _ir_expr(rng, ["a", "b", "c"] + locals_[:j], 2)
        lines.append("  let mut " + name + ": int = " + init + ";")
    lines.append("  let mut i: int = 0;")
    lines.append("  while i < 6 {")
    scope = ["a", "b", "c", "i"] + locals_
    lines.append("    let mut t: int = " + _ir_div_expr(rng, scope, 2) + ";")
    args = ", ".join(_ir_expr(rng, scope + ["t"], 1) for _ in range(5))
    cond = _ir_cond(rng, scope + ["t"], 1)
    lines.append("    if " + cond + " { t = helper(" + args + "); }")
    target = rng.choice(locals_)
    lines.append("    " + target + " = " + _ir_expr(rng, scope + ["t"], 2) + ";")
    lines.append("    i += 1;")
    lines.append("  }")
    lines.append("  return (" + " + ".join(locals_) + ") + i;")
    lines.append("}")
    lines.append("fn main() -> int {")
    values = ", ".join(str(rng.randint(0, 255)) for _ in range(6))
    lines.append("  let mut arr: [int; 6] = [" + values + "];")
    lines.append("  let mut acc: int = 0;")
    lines.append("  for k in 0..6 {")
    helper_args = ", ".join(_ir_expr(rng, ["k", "acc"], 1) for _ in range(5))
    lines.append("    arr[k] = arr[k] + helper(" + helper_args + ");")
    lines.append("    let mut idx: int = k;")
    lines.append("    acc = acc + mix(arr[idx], k, " + str(rng.choice(_IR_CONSTS)) + ");")
    if use_global:
        lines.append("    g += arr[idx] & 7;")
    suffix = " + g" if use_global else ""
    lines.append("  }")
    lines.append("  return (acc + arr[2] + arr[5]" + suffix + ") & 255;")
    lines.append("}")
    return "\n".join(lines) + "\n"


class TestIRBackend(unittest.TestCase):
    FEATURE_SOURCES = {
        "arithmetic_bool": '''
        fn calc(a: int, b: int) -> int {
            let q: int = a / b;
            let r: int = a % b;
            let c: bool = (a < b) || (a == b);
            let d: bool = !(a > b) && (q != r);
            let mut v: int = ((q ^ r) + ((a << 3) & 255) - (b >> 1) + (a & 0xFF)) | 17;
            if c && d { v = ~v; } else { v = -v; }
            return v;
        }
        fn main() -> int {
            let mut s: int = 0;
            s += calc(0 - 2147483647 - 1, 0 - 1);
            s += calc(12345, 7);
            s += calc(0 - 99, 13);
            return s & 255;
        }
        ''',
        "short_circuit": '''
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
        ''',
        "loops": '''
        fn main() -> int {
            let mut sum: int = 0;
            for i in 0..10 {
                if i == 3 { continue; }
                if i == 8 { break; }
                sum += i;
            }
            let mut k: int = 0;
            for j in 0..=4 { k += 1; }
            let mut count: int = 0;
            let mut a: int = 0;
            while a < 4 {
                let mut b: int = 0;
                while b < 4 { if a == b { count += 1; } b += 1; }
                a += 1;
            }
            return sum + k + count;
        }
        ''',
        "recursion_abi": '''
        fn weighted(a: int, b: int, c: int, d: int, e: int, f: int, g: int, h: int) -> int {
            return a + b*2 + c*3 + d*4 + e*5 + f*6 + g*7 + h*8;
        }
        fn ack(m: int, n: int) -> int {
            if m == 0 { return n + 1; }
            if n == 0 { return ack(m - 1, 1); }
            return ack(m - 1, ack(m, n - 1));
        }
        fn main() -> int {
            let x0: int = 1; let x1: int = 2; let x2: int = 3; let x3: int = 4;
            let x4: int = 5; let x5: int = 6; let x6: int = 7; let x7: int = 8;
            let a: int = weighted(x7, x6, x5, x4, x3, x2, x1, x0) & 255;
            let b: int = weighted(x1, x2, x3, x4, x5, x6, x7, x0) & 255;
            return (a + b*3 + ack(2, 3)) & 255;
        }
        ''',
        "arrays_globals_addr": '''
        var table: [int; 4] = [3, 1, 4, 1];
        var counter: int = 5;
        fn bump() -> int { counter += 2; return counter; }
        fn touch(x: int) -> int {
            let mut local: int = x + 1;
            let p: int = raw(addr(local));
            write32(p, read32(p) + 10);
            local += 5;
            let q: int = raw(addr(x));
            write32(q, 40);
            return local + x;
        }
        fn main() -> int {
            let mut local: [int; 3] = [10, 20, 30];
            table[2] = bump();
            let mut t: int = 0;
            for i in 0..4 { t += table[i]; }
            local[1] += table[2];
            local[2] = local[0] - local[1] + 100;
            let pg: int = raw(addr(counter));
            write32(pg, read32(pg) + 1);
            return t + local[1] + local[2] + touch(7) + counter;
        }
        ''',
        "zero_array_and_uninit": '''
        fn main() -> int {
            let mut z: [int; 16];
            z[15] = 9; z[3] = 4;
            let mut s: int = 0;
            for i in 0..16 { s += z[i]; }
            let mut u: int;
            u = s + 3;
            return u;
        }
        ''',
        "std_library": '''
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
            print_hex(255);
            println();
            return search_ints(addr(xs), 6, 7);
        }
        ''',
        "ptr_memory": '''
        use std;
        fn main() -> int {
            let mut buf: [int; 4];
            let b: int = raw(addr(buf));
            write32(b, 65); write32(b + 4, 66); write32(b + 8, 67); write32(b + 12, 0);
            write8(b + 4, 90);
            puts(as_ptr(b));
            putc(read8(b + 1) + 66);
            println();
            return str_len(as_ptr(b));
        }
        ''',
        "exit_builtin": '''
        fn main() -> int { exit(37); return 0; }
        ''',
    }

    def test_backend_selection_and_stats(self):
        source = '''
        fn add(a: int, b: int) -> int { return a + b; }
        fn main() -> int {
            let mut s: int = 0;
            for i in 0..4 { if i % 2 == 0 { s = add(s, i); } }
            return s;
        }
        '''
        self.assertEqual(_ir_run(source, opt=0)[1].backend, "stack")
        self.assertEqual(_ir_run(source, opt=1)[1].backend, "stack")
        for opt in (2, 3):
            m, res = _ir_run(source, opt=opt)
            self.assertIsNone(m.fault)
            self.assertEqual(res.backend, "ir")
            self.assertIsNotNone(res.ir_stats)
            self.assertIsNotNone(res.regalloc_stats)
            self.assertGreater(res.ir_stats.functions, 0)
            self.assertGreater(res.ir_stats.blocks, 0)
            self.assertGreater(res.ir_stats.cfg_edges, 0)
            self.assertGreater(res.ir_stats.instructions, 0)
            if opt == 2:
                self.assertEqual(res.ir_stats.functions, 2)
            else:
                self.assertEqual(res.ir_stats.functions, 1)
                self.assertGreaterEqual(res.ir_opt_stats.inlined_calls, 1)
            stats = res.regalloc_stats
            self.assertGreater(stats.virtual_registers, 0)
            self.assertGreater(stats.allocated_registers, 0)
            self.assertEqual(stats.spilled, stats.forced_spills + stats.pressure_spills)
            self.assertEqual(stats.spill_slots, stats.spilled)
            self.assertTrue(set(stats.registers_used) <= set(ALLOCATABLE_REGS))
        with self.assertRaises(ValueError):
            Compiler(opt_level=2, backend="nope")
        # Explicit backend override (used for differential testing).
        m_stack, stack_res = _ir_run(source, opt=2, backend="stack")
        m_ir, ir_res = _ir_run(source, opt=2, backend="ir")
        self.assertEqual(stack_res.backend, "stack")
        self.assertEqual(ir_res.backend, "ir")
        self.assertEqual((m_stack.exit_code, m_stack.output), (m_ir.exit_code, m_ir.output))

    def test_cfg_construction_and_liveness(self):
        source = '''
        fn sum(n: int) -> int {
            let mut s: int = 0;
            let mut i: int = 0;
            while i < n {
                if i % 2 == 0 { s += i; } else { s -= 1; }
                i += 1;
            }
            return s;
        }
        fn main() -> int { return sum(10); }
        '''
        program = Parser(tokenize(source)).parse_program()
        analysis = Analyzer(program).analyze()
        program, _ = optimize(program, 2)
        ir = build_ir(analysis)
        fn = next(f for f in ir.functions if f.name == "sum")
        liveness = compute_liveness(fn)
        by_id = {block.id: block for block in fn.blocks}
        self.assertGreaterEqual(len(fn.blocks), 5)
        self.assertTrue(any(len(block.succ) >= 2 for block in fn.blocks))
        self.assertTrue(any(len(block.pred) >= 2 for block in fn.blocks))
        for block in fn.blocks:
            for succ in block.succ:
                self.assertIn(block.id, by_id[succ].pred)
            for pred in block.pred:
                self.assertIn(block.id, by_id[pred].succ)
        self.assertTrue(any(liveness.live_in.values()))
        self.assertTrue(any(liveness.live_out.values()))
        for block in fn.blocks:
            self.assertEqual(
                liveness.live_in[block.id],
                liveness.use[block.id] | (liveness.live_out[block.id] - liveness.defset[block.id]),
            )
        ra = allocate_registers(fn, liveness=liveness)
        self.assertEqual(set(ra.locations), set(ra.intervals))
        for iv in ra.intervals.values():
            self.assertLessEqual(iv.start, iv.end)
            self.assertIsNotNone(iv.location)

    def test_differential_fixed_feature_sources(self):
        for name, source in self.FEATURE_SOURCES.items():
            with self.subTest(source=name):
                m_stack, stack_res = _ir_run(source, opt=1, backend="stack")
                m_o2_stack, _ = _ir_run(source, opt=2, backend="stack")
                m_ir, ir_res = _ir_run(source, opt=2, backend="auto")
                self.assertEqual(stack_res.backend, "stack")
                self.assertEqual(ir_res.backend, "ir")
                expected = (m_stack.exit_code, m_stack.output, _ir_fault(m_stack))
                self.assertEqual((m_o2_stack.exit_code, m_o2_stack.output, _ir_fault(m_o2_stack)), expected)
                self.assertEqual((m_ir.exit_code, m_ir.output, _ir_fault(m_ir)), expected)
                self.assertLessEqual(m_ir.retired, m_stack.retired)

    def test_differential_traps(self):
        cases = {
            "bounds_read": "fn main() -> int { let a: [int; 3] = [1, 2, 3]; let mut i: int = 3; return a[i]; }",
            "bounds_write": "fn main() -> int { let mut a: [int; 3] = [1, 2, 3]; let mut i: int = 0 - 1; a[i] = 9; return a[0]; }",
            "div_zero": "fn f(a: int, b: int) -> int { return a / b; } fn main() -> int { return f(10, 0); }",
            "trap_builtin": "fn main() -> int { trap(7); return 0; }",
        }
        for name, source in cases.items():
            with self.subTest(case=name):
                m_stack, _ = _ir_run(source, opt=1, backend="stack")
                m_ir, _ = _ir_run(source, opt=2, backend="auto")
                self.assertIsNotNone(m_stack.fault)
                self.assertIsNotNone(m_ir.fault)
                self.assertEqual(m_ir.fault["cause"], m_stack.fault["cause"])
                self.assertEqual(m_ir.exit_code, m_stack.exit_code)
        m, _ = _ir_run(cases["div_zero"], opt=2)
        self.assertEqual(m.fault["cause"], EXC_ARITHMETIC)
        m, _ = _ir_run(cases["bounds_read"], opt=2)
        self.assertEqual(m.fault["cause"], EXC_BREAKPOINT)

    def test_register_pressure_spills(self):
        lines = ["fn main() -> int {"]
        lines += [f"  let mut v{i}: int = {i * 7 + 3};" for i in range(15)]
        lines.append("  let mut s: int = 0;")
        lines += [f"  s += v{i};" for i in range(15)]
        lines.append("  return s & 255;")
        lines.append("}")
        source = "\n".join(lines)
        m_stack, _ = _ir_run(source, opt=1, backend="stack")
        m_ir, res = _ir_run(source, opt=2)
        self.assertEqual(m_ir.exit_code, m_stack.exit_code)
        stats = res.regalloc_stats
        self.assertGreater(stats.pressure_spills, 0)
        self.assertGreater(stats.spilled, 0)
        self.assertEqual(stats.spilled, stats.spill_slots)
        self.assertEqual(stats.spilled, stats.forced_spills + stats.pressure_spills)

    def test_call_clobber_forces_spill(self):
        source = '''
        fn id(x: int) -> int { return x + 1; }
        fn main() -> int {
            let a: int = 40;
            let b: int = id(a);
            return a + b;
        }
        '''
        m_stack, _ = _ir_run(source, opt=1, backend="stack")
        m_ir, res = _ir_run(source, opt=2)
        self.assertEqual(m_ir.exit_code, m_stack.exit_code)
        self.assertEqual(m_ir.exit_code, 81)
        self.assertGreaterEqual(res.regalloc_stats.call_sites, 1)
        self.assertGreaterEqual(res.regalloc_stats.forced_spills, 1)

        # Regression: a loop-carried value can have a linear interval that starts
        # exactly at the call position (first instruction of a later-layout block).
        from genesis.asm import Assembler
        from genesis.linker import link_objects
        from genesis.lang.ir_codegen import IRCodeGenerator
        analysis = Analyzer(Parser(tokenize("fn main() -> int { return 0; }")).parse_program()).analyze()
        entry = BasicBlock(0, ".Lentry", [], Jump(2))
        header = BasicBlock(1, ".Lheader", [
            Call(1, "helper", [Imm(1), Imm(2)]),
            Binary(2, "+", 1, 0),
        ], Return(2))
        tail = BasicBlock(2, ".Ltail", [Const(0, 100)], Jump(1))
        fn_main = IRFunction("main", INT, [entry, header, tail], 3, 0)
        helper = IRFunction("helper", INT, [
            BasicBlock(0, ".Lhelper", [Param(0, 0), Param(1, 1), Binary(2, "+", 0, 1)], Return(2))
        ], 3, 0)
        ra = allocate_registers(fn_main)
        self.assertTrue(ra.intervals[0].forced_spill)
        asm = IRCodeGenerator(analysis, IRProgram([helper, fn_main])).generate()
        obj = Assembler().assemble(asm, "call_edge.asm", entry="_start")
        exe = link_objects([obj], entry="_start")
        m_edge = Machine(deterministic=True)
        m_edge.load_executable(exe.to_bytes())
        m_edge.run(1000)
        self.assertIsNone(m_edge.fault)
        self.assertEqual(m_edge.exit_code, 103)

    def test_differential_generated_programs(self):
        spilled_seen = False
        for seed in range(24):
            source = _ir_generated_program(seed)
            with self.subTest(seed=seed):
                m_stack, _ = _ir_run(source, opt=1, backend="stack", max_steps=200_000)
                m_ir, res = _ir_run(source, opt=2, max_steps=200_000)
                self.assertEqual(res.backend, "ir")
                self.assertEqual(
                    (m_ir.exit_code, m_ir.output, _ir_fault(m_ir)),
                    (m_stack.exit_code, m_stack.output, _ir_fault(m_stack)),
                )
                self.assertIsNone(m_ir.fault)
                spilled_seen = spilled_seen or res.regalloc_stats.spilled > 0
        self.assertTrue(spilled_seen)

    def test_differential_apps_fib_and_sort(self):
        apps = Path(__file__).resolve().parent.parent / "apps"

        def compile_app(name: str, opt: int):
            source = (apps / f"{name}.gen").read_text(encoding="utf-8")
            res = Compiler(opt_level=opt).compile_source(
                source, f"apps/{name}.gen", load_addr=0x300000, entry_symbol="fn_main")
            m = Machine(deterministic=True)
            m.load_executable(res.executable.to_bytes())
            m.run(3_000_000)
            return m, res

        for name in ("fib", "sort"):
            with self.subTest(app=name):
                m_stack, stack_res = compile_app(name, 1)
                m_ir, ir_res = compile_app(name, 2)
                self.assertEqual(stack_res.backend, "stack")
                self.assertEqual(ir_res.backend, "ir")
                self.assertIsNone(m_ir.fault)
                self.assertEqual(m_ir.exit_code, m_stack.exit_code)
                if name == "fib":
                    self.assertEqual(m_ir.output, m_stack.output)
                    self.assertEqual(m_ir.exit_code, 25)
                else:
                    def normalize(raw: bytes) -> str:
                        text = raw.decode("utf-8")
                        return "\n".join("timer delta = <ticks>" if line.startswith("timer delta = ") else line
                                         for line in text.splitlines())
                    self.assertEqual(normalize(m_ir.output), normalize(m_stack.output))
                self.assertLess(m_ir.retired, m_stack.retired)
            self.assertIsNotNone(ir_res.ir_stats)
            # Dead-function elimination removes unused std helpers, so the
            # two apps still contain many blocks/edges but fewer than before.
            self.assertGreater(ir_res.ir_stats.blocks, 50)
            self.assertGreater(ir_res.ir_stats.cfg_edges, 50)
        # fib must be at least 20% shorter dynamically on the IR path.
        fib_stack, _ = compile_app("fib", 1)
        fib_ir, _ = compile_app("fib", 2)
        self.assertLessEqual(fib_ir.retired * 5, fib_stack.retired * 4)
        for name in ("hello", "calc", "guess", "monitor", "desktop", "shapes"):
            source = (apps / f"{name}.gen").read_text(encoding="utf-8")
            res = Compiler(opt_level=2).compile_source(
                source, f"apps/{name}.gen", load_addr=0x300000, entry_symbol="fn_main")
            self.assertEqual(res.backend, "ir")

    def test_ir_kernel_boots_and_calls_app_via_call_ptr(self):
        from genesis.asm import Assembler
        from genesis.linker import link_objects
        from tools.build import APP_LOAD, BOOT_LOAD, KERNEL_LOAD
        from tools.mkfs import GFSImage, build_disk_image

        root = Path(__file__).resolve().parent.parent
        boot_obj = Assembler().assemble((root / "os" / "boot.asm").read_text(encoding="utf-8"),
                                         "os/boot.asm", entry="_start")
        boot_payload = link_objects([boot_obj], entry="_start", load_addr=BOOT_LOAD).payload()
        results = {}
        for opt in (2, 3):
            kernel = Compiler(opt_level=opt).compile_source(
                (root / "os" / "kernel.gen").read_text(encoding="utf-8"),
                "os/kernel.gen", load_addr=KERNEL_LOAD, entry_symbol="_start")
            self.assertEqual(kernel.backend, "ir")
            fib = Compiler(opt_level=opt).compile_source(
                (root / "apps" / "fib.gen").read_text(encoding="utf-8"),
                "apps/fib.gen", load_addr=APP_LOAD, entry_symbol="fn_main")
            self.assertEqual(fib.backend, "ir")
            fs = GFSImage()
            fs.add_file("fib.gx", fib.executable.to_bytes(), parent=1)
            disk = build_disk_image(boot_payload, kernel.executable.to_bytes(), fs)
            m = Machine(disk=disk, deterministic=True)
            m.feed("run fib.gx\nexit\n")
            m.boot_disk(disk)
            m.run(20_000_000)
            out = m.output_text()
            self.assertIsNone(m.fault, msg=out[-1000:])
            self.assertEqual(getattr(m.stop_reason, "kind", None), "exit")
            self.assertEqual(m.exit_code, 0)
            self.assertIn("25 primes", out)
            self.assertIn("[program returned 25]", out)
            results[opt] = (m, kernel, fib, out)
        self.assertIsNotNone(results[3][1].ir_opt_stats)
        import re
        def normalize(text: str) -> str:
            return re.sub(r"entry 0x[0-9a-fA-F]+", "entry 0x<addr>", text)
        self.assertEqual(normalize(results[3][3]), normalize(results[2][3]))
        self.assertLess(results[3][1].executable.code_size, results[2][1].executable.code_size)
        self.assertLess(results[3][2].executable.code_size, results[2][2].executable.code_size)
        self.assertLess(results[3][0].retired, results[2][0].retired)

    def test_ir_optimizer_cse_local_and_invalidated(self):
        b0 = BasicBlock(0, ".Lb0", [
            Param(0, 0),
            Binary(1, "+", 0, Imm(1)),
            Binary(2, "+", Imm(1), 0),   # commutative duplicate -> CSE
            Binary(3, "-", 0, Imm(1)),
            Binary(4, "-", Imm(1), 0),   # different operand order: no CSE
            Binary(0, "+", 0, Imm(5)),   # redefine v0
            Binary(5, "+", 0, Imm(1)),   # must not reuse old v0 + 1
        ], Return(5))
        fn = IRFunction("cse", INT, [b0], 6, 0)
        stats = IROptStats()
        self.assertTrue(_cse(fn, stats))
        self.assertEqual(stats.cse_hits, 1)
        instrs = fn.blocks[0].instrs
        self.assertIsInstance(instrs[2], Copy)
        self.assertEqual((instrs[2].dst, instrs[2].src), (2, 1))
        self.assertIsInstance(instrs[3], Binary)
        self.assertIsInstance(instrs[4], Binary)
        self.assertIsInstance(instrs[6], Binary)
        b1 = BasicBlock(1, ".Lb1", [Binary(6, "+", 0, Imm(1))], Return(6))
        fn.blocks.append(b1)
        stats2 = IROptStats()
        self.assertFalse(_cse(fn, stats2))
        self.assertEqual(stats2.cse_hits, 0)

    def test_ir_optimizer_licm_hoists_only_safe_invariants(self):
        b0 = BasicBlock(0, ".Le", [Const(0, 3), Const(1, 4), Const(2, 0), Const(6, 10)], Jump(1))
        b1 = BasicBlock(1, ".Lh", [
            Binary(3, "*", 0, 1),
            Binary(4, "+", 3, Imm(1)),
            LoadGlobal(5, "g"),
            Binary(7, "/", 0, Imm(0)),
            BoundsCheck(Imm(5), 4),
        ], BranchCmp("<", 2, 6, 2, 3))
        b2 = BasicBlock(2, ".Lb", [
            Binary(2, "+", 2, Imm(1)),
            StoreGlobal("g", 2),
            Call(None, "f", []),
        ], Jump(1))
        b3 = BasicBlock(3, ".Lx", [], Return(4))
        fn = IRFunction("loop", INT, [b0, b1, b2, b3], 8, 0)
        stats = IROptStats()
        self.assertTrue(_licm(fn, stats))
        self.assertEqual(stats.licm_hoisted, 2)
        preheaders = [b for b in fn.blocks if b.label.startswith(".Llicm_loop_")]
        self.assertEqual(len(preheaders), 1)
        hoisted_ops = [i.op for i in preheaders[0].instrs if isinstance(i, Binary)]
        self.assertEqual(hoisted_ops, ["*", "+"])
        header = next(b for b in fn.blocks if b.id == 1)
        header_types = [type(i) for i in header.instrs]
        self.assertIn(LoadGlobal, header_types)
        self.assertIn(Binary, header_types)  # div by zero stays in loop
        self.assertIn(BoundsCheck, header_types)
        body = next(b for b in fn.blocks if b.id == 2)
        self.assertTrue(any(isinstance(i, StoreGlobal) for i in body.instrs))
        self.assertTrue(any(isinstance(i, Call) for i in body.instrs))

        # An invariant in a conditional branch inside the loop does not
        # dominate the latch and must not be hoisted.
        d0 = BasicBlock(0, ".Lde", [Param(0, 0), Param(1, 1), Const(2, 0), Const(3, 5)], Jump(1))
        d1 = BasicBlock(1, ".Ldh", [], BranchCmp("<", 2, 3, 2, 4))
        d2 = BasicBlock(2, ".Ldb", [], Branch(Imm(1), 5, 6))
        d3 = BasicBlock(3, ".Ldl", [Binary(2, "+", 2, Imm(1))], Jump(1))
        d4 = BasicBlock(4, ".Ldx", [], Return(2))
        d5 = BasicBlock(5, ".Ldt", [Binary(4, "*", 0, 1)], Jump(3))
        d6 = BasicBlock(6, ".Ldf", [], Jump(3))
        fn2 = IRFunction("branchloop", INT, [d0, d1, d2, d3, d4, d5, d6], 5, 0)
        stats2 = IROptStats()
        self.assertFalse(_licm(fn2, stats2))
        self.assertEqual(stats2.licm_hoisted, 0)

        # Non-SSA reset of a loop variable: the same vreg is defined twice in
        # the loop (reset then increment), so the constant reset must stay.
        e0 = BasicBlock(0, ".Lee", [Const(2, 0), Const(3, 5)], Jump(1))
        e1 = BasicBlock(1, ".Leh", [], BranchCmp("<", 2, 3, 2, 3))
        e2 = BasicBlock(2, ".Leb", [
            Const(4, 0),
            Binary(4, "+", 4, Imm(1)),
            StoreGlobal("g", 4),
            Binary(2, "+", 2, Imm(1)),
        ], Jump(1))
        e3 = BasicBlock(3, ".Lex", [], Return(Imm(0)))
        fn3 = IRFunction("multidef", INT, [e0, e1, e2, e3], 5, 0)
        stats3 = IROptStats()
        self.assertFalse(_licm(fn3, stats3))
        self.assertEqual(stats3.licm_hoisted, 0)

    def test_ir_optimizer_global_propagation_and_bounds(self):
        # Merge of two different constants must not propagate.
        m0 = BasicBlock(0, ".Lm0", [], BranchCmp("==", Imm(0), Imm(0), 1, 2))
        m1 = BasicBlock(1, ".Lm1", [Const(0, 5)], Jump(3))
        m2 = BasicBlock(2, ".Lm2", [Const(0, 9)], Jump(3))
        m3 = BasicBlock(3, ".Lm3", [Binary(1, "+", 0, Imm(1))], Return(1))
        fn_merge = IRFunction("merge", INT, [m0, m1, m2, m3], 2, 0)
        stats_merge = IROptStats()
        self.assertFalse(_global_propagate(fn_merge, stats_merge))
        self.assertEqual(stats_merge.global_propagated, 0)
        self.assertIsInstance(fn_merge.blocks[3].instrs[0].left, int)

        # Cross-block constant/copy propagation enables safe BoundsCheck and
        # comparison elimination.
        b0 = BasicBlock(0, ".L0", [Const(0, 2)], Jump(1))
        b1 = BasicBlock(1, ".L1", [
            Copy(1, 0),
            BoundsCheck(1, 5),
            Binary(2, "*", 1, Imm(3)),
        ], BranchCmp("<", 1, Imm(5), 2, 3))
        b2 = BasicBlock(2, ".L2", [], Return(2))
        b3 = BasicBlock(3, ".L3", [], Return(Imm(0)))
        fn = IRFunction("prop", INT, [b0, b1, b2, b3], 3, 0)
        program, stats = optimize_ir(IRProgram([fn]))
        self.assertGreaterEqual(stats.global_propagated, 2)
        self.assertEqual(stats.bounds_removed, 1)
        self.assertGreaterEqual(stats.folded, 1)
        self.assertFalse(any(isinstance(i, BoundsCheck)
                             for block in program.functions[0].blocks
                             for i in block.instrs))
        # Out-of-range constants remain trapping BoundsChecks.
        bad = BasicBlock(0, ".Lbad", [BoundsCheck(Imm(5), 3)], Return(Imm(0)))
        bad_prog, _ = optimize_ir(IRProgram([IRFunction("bad", INT, [bad], 1, 0)]))
        self.assertTrue(any(isinstance(i, BoundsCheck)
                            for block in bad_prog.functions[0].blocks
                            for i in block.instrs))

    def test_ir_optimizer_inlines_pure_leaf_only(self):
        source = '''
        var g: int = 0;
        fn double_plus(x: int) -> int { return x * 2 + 1; }
        fn abs_small(x: int) -> int {
            if x < 0 { return 0 - x; }
            return x;
        }
        fn impure(x: int) -> int { g += x; return g; }
        fn main() -> int {
            let a: int = double_plus(20);
            let b: int = impure(2);
            let c: int = abs_small(-5) - abs_small(7);
            return a + b + c;
        }
        '''
        for opt in (1, 2, 3):
            with self.subTest(opt=opt):
                m, res = _ir_run(source, opt=opt)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, 41)
                if opt == 2:
                    self.assertIsNone(res.ir_opt_stats)
                elif opt == 3:
                    stats = res.ir_opt_stats
                    self.assertIsNotNone(stats)
                    self.assertGreaterEqual(stats.inlined_calls, 3)
                    self.assertGreaterEqual(stats.functions_removed, 2)
                    self.assertNotIn("fn_double_plus:", res.assembly)
                    self.assertNotIn("fn_abs_small:", res.assembly)
                    self.assertIn("fn_impure:", res.assembly)

    def test_ir_o3_differential_app_calc(self):
        apps = Path(__file__).resolve().parent.parent / "apps"
        source = (apps / "calc.gen").read_text(encoding="utf-8")

        def run(opt: int, backend: str = "auto"):
            res = Compiler(opt_level=opt, backend=backend).compile_source(
                source, "apps/calc.gen", load_addr=0x300000, entry_symbol="fn_main")
            m = Machine(deterministic=True)
            m.feed("7 + 5\n9 * 6\nq\n")
            m.load_executable(res.executable.to_bytes())
            m.run(3_000_000)
            return m, res

        m1, r1 = run(1, "stack")
        m2, r2 = run(2)
        m3, r3 = run(3)
        self.assertEqual((m1.exit_code, m1.output, _ir_fault(m1)),
                         (m2.exit_code, m2.output, _ir_fault(m2)))
        self.assertEqual((m1.exit_code, m1.output, _ir_fault(m1)),
                         (m3.exit_code, m3.output, _ir_fault(m3)))
        self.assertEqual(m3.exit_code, 0)
        self.assertIn("= 12", m3.output_text())
        self.assertIn("= 54", m3.output_text())
        self.assertIsNotNone(r3.ir_opt_stats)
        self.assertLess(r3.executable.code_size, r2.executable.code_size)
        self.assertLess(m3.retired, m2.retired)

    def test_ir_optimizer_passes(self):
        # Function 1: constant folding, constant branch folding, unreachable block.
        b0 = BasicBlock(0, ".Lb0", [Binary(0, "*", Imm(6), Imm(7))],
                        BranchCmp("==", Imm(1), Imm(1), 1, 2))
        b1 = BasicBlock(1, ".Lb1", [], Return(0))
        b2 = BasicBlock(2, ".Lb2", [], Return(Imm(0)))
        fn1 = IRFunction("f", INT, [b0, b1, b2], 1, 0)
        # Function 2: local propagation, identities, self-copy, dead code.
        c0 = BasicBlock(0, ".Lc0", [
            Const(0, 7),
            Copy(1, 0),
            Binary(2, "+", 1, Imm(1)),
            Copy(3, 3),
            Binary(4, "^", 2, 2),
            Binary(5, "&", 2, 2),
            Binary(6, "*", 0, Imm(0)),
        ], Return(4))
        fn2 = IRFunction("g", INT, [c0], 7, 0)
        d0 = BasicBlock(0, ".Ld0", [
            Param(0, 0),
            Binary(1, "-", 0, 0),
            Binary(2, "/", 0, Imm(1)),
            Binary(3, "%", 0, Imm(1)),
            Binary(4, "|", 0, 0),
        ], Return(4))
        fn3 = IRFunction("identity", INT, [d0], 5, 0)
        program, stats = optimize_ir(IRProgram([fn1, fn2, fn3]))
        self.assertGreaterEqual(stats.folded, 2)
        self.assertGreaterEqual(stats.identities, 8)
        self.assertGreaterEqual(stats.propagated, 1)
        self.assertGreaterEqual(stats.dead_removed, 2)
        self.assertEqual(stats.blocks_removed, 1)
        self.assertEqual(len(fn1.blocks), 2)
        # Global constant propagation folds the value into the return and DCE
        # removes the now-dead Const definition.
        self.assertEqual(fn1.blocks[1].term.src, Imm(42))
        self.assertIsInstance(fn1.blocks[0].term, Jump)
        instrs = [i for block in fn2.blocks for i in block.instrs]
        self.assertIsInstance(fn2.blocks[0].term, Return)
        self.assertEqual(fn2.blocks[0].term.src, Imm(0))
        self.assertFalse(any(isinstance(i, Binary) for i in instrs))
        self.assertFalse(any(isinstance(i, Copy) for i in instrs))
        self.assertFalse(any(isinstance(i, Binary) for i in fn3.blocks[0].instrs))
        self.assertEqual(fn3.blocks[0].term.src, 0)
        source = '''
        fn calc(x: int) -> int {
            let a: int = x - x;
            let b: int = x / 1;
            let c: int = x % 1;
            let d: int = x | x;
            return a + b + c + d;
        }
        fn main() -> int { let x: int = 17; return calc(x); }
        '''
        m_id, res_id = _ir_run(source, opt=3)
        self.assertIsNone(m_id.fault)
        self.assertEqual(m_id.exit_code, 34)
        self.assertGreaterEqual(res_id.ir_opt_stats.identities, 5)

    def test_ir_optimizer_keeps_side_effects_and_traps(self):
        b0 = BasicBlock(0, ".Lb0", [
            Binary(0, "/", Imm(10), Imm(0)),
            BoundsCheck(Imm(5), 3),
            Store(Imm(0x1000), Imm(1)),
            Call(None, "side_effect", []),
        ], Return(Imm(0)))
        fn = IRFunction("h", INT, [b0], 1, 0)
        program, stats = optimize_ir(IRProgram([fn]))
        instrs = program.functions[0].blocks[0].instrs
        self.assertTrue(any(isinstance(i, Binary) and i.op == "/" for i in instrs))
        self.assertTrue(any(isinstance(i, BoundsCheck) for i in instrs))
        self.assertTrue(any(isinstance(i, Store) for i in instrs))
        self.assertTrue(any(isinstance(i, Call) and i.name == "side_effect" for i in instrs))
        self.assertEqual(stats.dead_removed, 0)

    def test_ir_o3_differential_fixed_and_generated(self):
        sources = list(self.FEATURE_SOURCES.items()) + [
            (f"seed{seed}", _ir_generated_program(seed)) for seed in range(24)
        ]
        for name, source in sources:
            with self.subTest(source=name):
                m_stack, _ = _ir_run(source, opt=1, backend="stack", max_steps=200_000)
                m_o2, res2 = _ir_run(source, opt=2, max_steps=200_000)
                m_o3, res3 = _ir_run(source, opt=3, max_steps=200_000)
                expected = (m_stack.exit_code, m_stack.output, _ir_fault(m_stack))
                self.assertEqual((m_o2.exit_code, m_o2.output, _ir_fault(m_o2)), expected)
                self.assertEqual((m_o3.exit_code, m_o3.output, _ir_fault(m_o3)), expected)
                self.assertEqual(res3.backend, "ir")
                self.assertIsNone(res2.ir_opt_stats)
                self.assertIsNotNone(res3.ir_opt_stats)

    def test_ir_o3_generated_optimizer_fuzz(self):
        for seed in range(100, 140):
            source = _ir_generated_program(seed)
            with self.subTest(seed=seed):
                res = Compiler(opt_level=3).compile_source(source, f"fuzz{seed}.gen")
                self.assertEqual(res.backend, "ir")
                self.assertIsNotNone(res.ir_opt_stats)

    def test_ir_o3_differential_apps_fib_and_sort(self):
        apps = Path(__file__).resolve().parent.parent / "apps"

        def compile_app(name: str, opt: int):
            source = (apps / f"{name}.gen").read_text(encoding="utf-8")
            res = Compiler(opt_level=opt).compile_source(
                source, f"apps/{name}.gen", load_addr=0x300000, entry_symbol="fn_main")
            m = Machine(deterministic=True)
            m.load_executable(res.executable.to_bytes())
            m.run(3_000_000)
            return m, res

        for name in ("fib", "sort"):
            with self.subTest(app=name):
                m2, r2 = compile_app(name, 2)
                m3, r3 = compile_app(name, 3)
                self.assertIsNone(m3.fault)
                self.assertEqual(m3.exit_code, m2.exit_code)
                if name == "fib":
                    self.assertEqual(m3.output, m2.output)
                else:
                    def normalize(raw: bytes) -> str:
                        return "\n".join(
                            "timer delta = <ticks>" if line.startswith("timer delta = ") else line
                            for line in raw.decode("utf-8").splitlines())
                    self.assertEqual(normalize(m3.output), normalize(m2.output))
                self.assertIsNotNone(r3.ir_opt_stats)
                self.assertLessEqual(r3.executable.code_size, r2.executable.code_size)

    def test_ir_o3_snapshot_resume_matches(self):
        source = '''
        fn work(n: int) -> int {
            let mut s: int = 0;
            for i in 0..n {
                if (i & 3) != 0 { s += i * 3 - 1; } else { s -= i; }
            }
            return s;
        }
        fn main() -> int {
            let mut a: int = 10;
            let mut b: int = work(a);
            let mut c: int = work(a + 5);
            return (b + c) & 255;
        }
        '''
        res = Compiler(opt_level=3).compile_source(source, "snap.gen")
        self.assertIsNotNone(res.ir_opt_stats)
        data = res.executable.to_bytes()
        m1 = Machine(deterministic=True)
        m1.load_executable(data)
        m1.run(100)
        snap = m1.snapshot()
        m1.run(500_000)
        first = (m1.exit_code, m1.cycles, m1.output_text(), bytes(m1.ram), list(m1.regs))
        m2 = Machine(deterministic=True)
        m2.load_executable(data)
        m2.restore(snap)
        m2.run(500_000)
        second = (m2.exit_code, m2.cycles, m2.output_text(), bytes(m2.ram), list(m2.regs))
        self.assertEqual(first, second)
        self.assertIsNone(m1.fault)
        self.assertEqual(m1.stop_reason.kind, "exit")

    def test_compound_assignment_operators(self):
        source = '''
        use std;
        fn main() -> int {
            let mut x: int = 7;
            x &= 3;
            x |= 8;
            x ^= 2;
            x <<= 2;
            x >>= 1;
            let mut a: [int; 3] = [1, 2, 3];
            a[1] <<= 4;
            a[1] ^= 3;
            a[2] &= 1;
            print_int(x); println();
            print_int(a[0]); putc(32); print_int(a[1]); putc(32); print_int(a[2]); println();
            return x;
        }
        '''
        for opt, backend in ((1, "stack"), (2, "ir"), (3, "ir")):
            with self.subTest(opt=opt, backend=backend):
                m, res = _ir_run(source, opt=opt, backend=backend)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, 18)
                self.assertEqual(m.output_text(), "18\n1 35 1\n")
                self.assertEqual(res.backend, backend)
        err = compile_error("fn main() -> int { let mut b: bool = true; b &= true; return 0; }")
        self.assertIn("compound assignment requires an int target", err.message)

    def test_stdlib_extended_helpers(self):
        source = '''
        use std;
        fn main() -> int {
            print_ln_int(str_find("abcabc", "cab"));
            print_ln_int(str_find("abc", "z"));
            print_ln_int(str_find("abc", ""));
            print_ln_bool(str_contains("hello world", "lo w"));
            print_ln_bool(str_contains("hello", "xyz"));
            print_ln_bool(str_ends("hello.txt", ".txt"));
            print_ln_bool(str_ends("hello", "longer"));
            print_ln_int(str_index_of_char("genesis", 101));
            print_ln_int(str_index_of_char("genesis", 122));
            print_ln_int(str_count_char("banana", 97));
            print_ln_int(pow_int(2, 10));
            print_ln_int(pow_int(5, 0));
            print_ln_int(pow_int(2, 0 - 1));
            print_ln_int(lcm(4, 6));
            print_ln_int(lcm(0, 5));
            print_ln_int(sign_int(0 - 9));
            print_ln_int(sign_int(0));
            print_ln_int(sign_int(9));
            print_ln_bool(is_digit(48));
            print_ln_bool(is_digit(47));
            print_ln_bool(is_space(32));
            print_ln_bool(is_space(65));
            print_ln_hex(255);
            print_ln_bool(true);
            return str_count_char("banana", 97);
        }
        '''
        expected = ("2\n-1\n0\ntrue\nfalse\ntrue\nfalse\n1\n-1\n3\n1024\n1\n0\n12\n0\n"
                    "-1\n0\n1\ntrue\nfalse\ntrue\nfalse\n0x000000FF\ntrue\n")
        for opt, backend in ((1, "stack"), (2, "ir"), (3, "ir")):
            with self.subTest(opt=opt, backend=backend):
                m, res = _ir_run(source, opt=opt, backend=backend)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, 3)
                self.assertEqual(m.output_text(), expected)
                self.assertEqual(res.backend, backend)

    def test_system_builtins_across_backends(self):
        source = '''
        fn target() -> int { return 37; }
        fn main() -> int {
            csrw(0x104, 123);
            let a: int = csrr(0x104);
            let f: ptr = fnptr(target);
            if raw(f) == 0 { return 1; }
            let b: int = call_ptr(f);
            return a + b - 37;
        }
        '''
        for opt, backend in ((1, "stack"), (2, "ir"), (3, "ir")):
            with self.subTest(opt=opt, backend=backend):
                m, res = _ir_run(source, opt=opt, backend=backend)
                self.assertIsNone(m.fault)
                self.assertEqual(m.exit_code, 123)
                self.assertEqual(res.backend, backend)

        # Five-argument syscall shuffle: a7=number, a0..a3=arguments.
        syscall_source = "fn main() -> int { return syscall(5, 11, 22, 33, 44); }"
        for opt, backend in ((1, "stack"), (2, "ir"), (3, "ir")):
            with self.subTest(syscall_opt=opt, syscall_backend=backend):
                m, res = _ir_run(syscall_source, opt=opt, backend=backend)
                self.assertEqual(m.fault["cause"], EXC_SYSCALL)
                self.assertEqual((m.regs[8], m.regs[1], m.regs[2], m.regs[3], m.regs[4]),
                                 (5, 11, 22, 33, 44))
                self.assertEqual(res.backend, backend)

        err = compile_error("fn main() -> int { let c: int = 5; return csrr(c); }")
        self.assertIn("constant CSR", err.message)
        err = compile_error("fn main() -> int { return csrr(0x10000); }")
        self.assertIn("16 bits", err.message)
        err = compile_error("fn main() -> int { let p: ptr = fnptr(missing); return 0; }")
        self.assertIn("fnptr", err.message)
        err = compile_error("fn main() -> int { return syscall(0, 0, 0, 0, 0, 0); }")
        self.assertIn("expects 5", err.message)


if __name__ == "__main__":
    unittest.main()
