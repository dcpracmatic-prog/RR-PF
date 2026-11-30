"""CLI para auditores: verificar un log sin escribir código.

Uso::

    rr-pf verify ops.jsonl            # re-ejecuta el log, 0 si todo verifica
    rr-pf audit --seed 20261129      # corre la suite de auditoría, 0 si pasa
    rr-pf audit --seed 7 --n 20      # menos casos, misma semilla -> mismo informe
    rr-pf version

``verify`` lee un JSONL de certificados (ver ``rr_pf.audit.append_log``)
y reporta ``{"checked": n, "ok": n, "bad": [...]}``. Sale con código 1
si alguna línea no verifica. ``audit`` imprime el informe de
``rr_pf.audit.run_audit`` como JSON y sale con 1 si hay fallos.
Ningún subcomando escribe nada: solo lee y reporta.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__ as _VERSION
from .audit import replay_log, run_audit

__all__ = ["main"]


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("debe ser un entero positivo") from None
    if parsed < 1:
        raise argparse.ArgumentTypeError("debe ser un entero positivo")
    return parsed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rr-pf", description="Auditoría de RR-PF sin escribir código.")
    sub = parser.add_subparsers(dest="command", required=True)

    verify = sub.add_parser("verify", help="re-ejecutar un log JSONL de certificados")
    verify.add_argument("path", help="archivo .jsonl con un certificado por línea")

    audit = sub.add_parser("audit", help="correr la suite de auditoría con semilla")
    audit.add_argument("--seed", type=int, default=20261129)
    audit.add_argument("--n", type=_positive_int, default=100)

    sub.add_parser("version", help="mostrar la versión")
    return parser


def main(argv=None) -> int:
    """Punto de entrada. Devuelve el código de salida (0 = todo verifica)."""
    args = _parser().parse_args(argv)
    if args.command == "version":
        print(_VERSION)
        return 0
    if args.command == "verify":
        try:
            report = replay_log(args.path)
        except FileNotFoundError:
            print(f"rr-pf: no existe el archivo: {args.path}", file=sys.stderr)
            return 2
        print(json.dumps(report, sort_keys=True))
        return 0 if not report["bad"] else 1
    if args.command == "audit":
        report = run_audit(seed=args.seed, n=args.n)
        print(json.dumps(report, sort_keys=True))
        return 0 if not report["failed"] else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
