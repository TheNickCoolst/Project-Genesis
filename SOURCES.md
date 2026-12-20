# QUELLEN

**Integritätshinweis:** Die folgenden Quellen sind etablierte Fachliteratur und
Spezifikationen, die den Entwurfsüberlegungen zugrunde liegen. Sie wurden im Rahmen
dieser Sitzung **nicht automatisch heruntergeladen oder zitiert geprüft**; die Angaben
stammen aus Fachwissen und sind vor einer Veröffentlichung gegen die Originale zu
verifizieren. Es werden keine Zitate, Seitenzahlen oder Testergebnisse erfunden.
Eigene Messergebnisse und Tests stehen ausschließlich in `BENCHMARKS.md`,
`TEST_RESULTS.md` und `EXPERIMENTS.md`.

## Prozessorarchitektur und ISA

1. Patterson, D. A., Hennessy, J. L.: *Computer Organization and Design: The
   Hardware/Software Interface, RISC-V Edition*. Morgan Kaufmann, 2017.
2. Waterman, A., Asanović, K. (Hrsg.): *The RISC-V Instruction Set Manual, Volume I:
   Unprivileged ISA*. RISC-V International (fortlaufend aktualisiert;
   https://riscv.org/technical/specifications/).
3. Arm Ltd.: *Arm Architecture Reference Manual for A-profile architecture* (Armv8-A,
   fortlaufend aktualisiert; https://developer.arm.com/documentation/).
4. Intel Corporation: *Intel 64 and IA-32 Architectures Software Developer's Manual*
   (Bände 1–3; https://www.intel.com/sdm).
5. Advanced Micro Devices: *AMD64 Architecture Programmer's Manual* (Bände 1–5).
6. MIPS Technologies: *MIPS32 Architecture For Programmers* (Volumes I–III).
7. Freescale/NXP: *PowerPC Programming Environments Manual* (Power Architecture).
8. WebAssembly Community Group: *WebAssembly Core Specification*, W3C.
   https://www.w3.org/TR/wasm-core-1/
9. Lindholm, T., Yellin, F., Bracha, G., Buckley, A.: *The Java Virtual Machine
   Specification, Java SE 8 Edition*. Oracle, 2014 (https://docs.oracle.com/javase/specs/).

## Compiler, IR, Programmiersprachen

10. Aho, A. V., Lam, M. S., Sethi, R., Ullman, J. D.: *Compilers: Principles,
    Techniques, and Tools* (2. Aufl.). Addison-Wesley, 2006.
11. Appel, A. W.: *Modern Compiler Implementation in C*. Cambridge University Press, 1998.
12. LLVM Project: *LLVM Language Reference Manual*.
    https://llvm.org/docs/LangRef.html
13. Poletto, M., Sarkar, V.: *Linear Scan Register Allocation*. ACM TOPLAS 21(5), 1999.
14. Click, C.: *A Simple Graph-Based Intermediate Representation*. ACM SIGPLAN Workshop
    on Intermediate Representations, 1995.
15. ISO/IEC 9899:2011: *Programming Languages — C*.
16. ISO/IEC 14882: *Programming Languages — C++*.
17. Klabnik, S., Nichols, C.: *The Rust Programming Language*. No Starch Press, 2019;
    *The Rust Reference*, https://doc.rust-lang.org/reference/.
18. Donovan, A. A., Kernighan, B. W.: *The Go Programming Language*. Addison-Wesley,
    2015; *The Go Programming Language Specification*, https://go.dev/ref/spec.
19. Zig Software Foundation: *Zig Language Reference*.
    https://ziglang.org/documentation/
20. Forth Standards Team: *Forth 2012 Standard*. https://forth-standard.org/
21. Abelson, H., Sussman, G. J.: *Structure and Interpretation of Computer Programs*.
    MIT Press, 1985/1996.
22. McCarthy, J.: *Recursive Functions of Symbolic Expressions and Their Computation
    by Machine, Part I*. Communications of the ACM 3(4), 1960.

## Betriebssysteme und Kernel

23. Ritchie, D. M., Thompson, K.: *The UNIX Time-Sharing System*. Communications of
    the ACM 17(7), 1974.
24. Pike, R., Presotto, D., Dorward, S., Flandrena, B., Thompson, K., Trickey, H.,
    Winterbottom, P.: *Plan 9 from Bell Labs*. Computing Systems 8(3), 1995.
25. Cox, R., Kaashoek, F., Morris, R.: *xv6: a simple, Unix-like teaching operating
    system*. MIT (https://pdos.csail.mit.edu/6.828/xv6/).
26. Tanenbaum, A. S., Woodhull, A. S.: *Operating Systems: Design and
    Implementation* (MINIX, 3. Aufl.). Pearson, 2006.
27. McKusick, M. K., Neville-Neil, G. V., Watson, R. N. M.: *The Design and
    Implementation of the FreeBSD Operating System* (2. Aufl.). Addison-Wesley, 2014.
28. Redox OS Developers: *The Redox OS Book*. https://doc.redox-os.org/book/
29. Love, R.: *Linux Kernel Development* (3. Aufl.). Addison-Wesley, 2010;
    Linux-Kernel-Dokumentation, https://www.kernel.org/doc/html/latest/.
30. Liedtke, J.: *On µ-Kernel Construction*. Proceedings of the 15th ACM Symposium on
    Operating Systems Principles (SOSP), 1995.
31. Klein, G. et al.: *seL4: Formal Verification of an OS Kernel*. Proceedings of
    SOSP, 2009.

## Sicherheit, Verifikation, Dateisysteme, Grafik

32. Saltzer, J. H., Schroeder, M. D.: *The Protection of Information in Computer
    Systems*. Proceedings of the IEEE 63(9), 1975.
33. Hoare, C. A. R.: *An Axiomatic Basis for Computer Programming*. Communications of
    the ACM 12(10), 1969.
34. Dijkstra, E. W.: *A Note on Two Problems in Connexion with Graphs*. Numerische
    Mathematik 1, 1959 (Kürzeste-Wege-Kontext; keine direkte Übernahme).
35. Leroy, X.: *Formal Verification of a Realistic Compiler*. Communications of the
    ACM 52(7), 2009.
36. Fowler, G., Noll, L. C., Vo, K.-P.: *FNV Non-Cryptographic Hash Function*.
    IETF-Dokument/Referenzimplementierung (https://www.ietf.org/archive/id/draft-eastlake-fnv-17.html;
    historische Referenz: Fowler/Noll/Vo 1991). FNV-1a-32 ist in `genesis/formats.py`
    implementiert; keine kryptografische Verwendung.
37. Rosenblum, M., Ousterhout, J. K.: *The Design and Implementation of a Log-Structured
    File System*. ACM TOCS 10(1), 1992 (LSM-/Logging-Hintergrund, nicht implementiert).
38. Bresenham, J. E.: *Algorithm for Computer Control of a Digital Plotter*. IBM
    Systems Journal 4(1), 1965.
39. Lamport, L.: *Time, Clocks, and the Ordering of Events in a Distributed System*.
    Communications of the ACM 21(7), 1978.
40. IEEE 754-2019: *IEEE Standard for Floating-Point Arithmetic* (nicht implementiert).

## Eigene primäre Projektquellen

- `spec/isa.json` (ISA-Wahrheitsquelle), `genesis/`, `os/`, `lib/`, `apps/`, `tools/`,
  `tests/` in diesem Repository.
- Erzeugte Messberichte: `build/test_results.json`, `build/benchmarks.json`,
  `build/manifest.json`, Screenshots `build/desktop.png`, `build/shapes.png`.
- Diese Berichte sind die einzigen Belege für eigene Testergebnisse und Leistungswerte.
