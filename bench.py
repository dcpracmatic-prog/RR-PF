"""Benchmark reproducible de rr_pf.

Uso::

    python bench.py                 # tabla en stdout, 5 repeticiones
    python bench.py --repetitions 3 --json bench.json

Cada carga es determinista (sin azar, sin red): los tiempos son la
mediana de N repeticiones tras un calentamiento. El JSON incluye la
versión de Python y de rr-pf para que dos corridas sean comparables.
No es una prueba de corrección: para eso está `pytest` y
`rr-pf audit`. Los números de una sola corrida no significan nada;
si dos cargas difieren menos de un ~10%, considéralas empatadas.

Cargas realistas: parseo de decimales periódicos, suma exacta de
muchos términos, multiplicación de intervalos, sqrt con 50 dígitos,
matvec CSR exacto (pequeño y mediano) y el coste del modo audit.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from fractions import Fraction

sys.path.insert(0, "src")

import rr_pf
from rr_pf import MNE, ExactCSR, kahan_sum
from rr_pf.audit import audit_mode


def _time(fn, repetitions: int) -> float:
    fn()  # calentamiento
    samples = []
    for _ in range(repetitions):
        t0 = time.perf_counter()
        fn()
        samples.append(time.perf_counter() - t0)
    return statistics.median(samples)


def _audited_mul(a, b):
    with audit_mode():
        return [a * b for _ in range(10_000)]


def workloads():
    parse_input = ["0.[142857]"] * 1000
    sum_input = [MNE("0.01")] * 100_000
    mul_input = [MNE.parse("0.[3]")] * 10_000
    csr_small = ExactCSR.from_dense([[1, "1/3"], [0, 2]])
    rows = [[Fraction(i % 7, (i % 5) + 1) if (i + j) % 3 else Fraction(0)
             for j in range(50)] for i in range(200)]
    csr_big = ExactCSR.from_dense(rows)
    x_big = [Fraction(1, 3)] * 50
    a = MNE(1, Fraction(1, 10))
    b = MNE(2, Fraction(1, 5))
    return [
        ("parse 0.[142857] x1000",
         lambda: [MNE.parse(s) for s in parse_input]),
        ("suma exacta 100k x 0.01",
         lambda: sum(sum_input, MNE(0))),
        ("suma float 100k x 0.01 (referencia)",
         lambda: sum([0.01] * 100_000)),
        ("mul exacta 10k (1/3*3)",
         lambda: [m * 3 for m in mul_input]),
        ("sqrt(2) digits=50",
         lambda: MNE(Fraction(2)).sqrt()),
        ("kahan_sum/exact_sum 100k",
         lambda: kahan_sum(sum_input)),
        ("csr matvec 2x2",
         lambda: csr_small.matvec([3, 3])),
        ("csr matvec 200x50",
         lambda: csr_big.matvec(x_big)),
        ("mul con audit_mode (10k)",
         lambda: _audited_mul(a, b)),
    ]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark reproducible de rr_pf.")
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--json", default=None, help="escribir el informe JSON aquí")
    args = parser.parse_args(argv)

    results = []
    for label, fn in workloads():
        median_s = _time(fn, args.repetitions)
        results.append({"workload": label, "median_ms": median_s * 1000,
                        "repetitions": args.repetitions})
        print(f"{label}: {median_s * 1000:.3f} ms (mediana de {args.repetitions})")

    report = {
        "tool": "bench.py",
        "rr_pf_version": rr_pf.__version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "repetitions": args.repetitions,
        "results": results,
    }
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, sort_keys=True)
        print(f"informe JSON en {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
