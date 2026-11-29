#!/usr/bin/env python3
"""Reescribe un sdist (.tar.gz) para que sea byte a byte determinista.

``python -m build --sdist`` no es determinista en este proyecto por
dos vías, aunque ``SOURCE_DATE_EPOCH`` esté puesto:

- Los miembros del tar llevan su mtime real: los archivos generados
  por el build (``PKG-INFO``, ``setup.cfg``, directorios) llevan la
  hora del build, así que dos builds del mismo árbol difieren en 13
  miembros o más. Los archivos fuente llevan su mtime de disco.
- El header gzip lleva la hora actual.

Este script reescribe el tar con todos los mtimes (y uid/gid/nombre
de usuario y grupo) normalizados a ``SOURCE_DATE_EPOCH`` y lo vuelve
a comprimir con ese mismo mtime en el header gzip, en formato PAX.
El contenido de los archivos no se toca. El resultado es byte a byte
idéntico entre builds del mismo árbol.

Uso: ``python tools/normalize_sdist.py dist/*.tar.gz`` con
``SOURCE_DATE_EPOCH`` en el entorno (o ``--epoch N``). Se usa en
``.github/workflows/ci.yml`` y ``slsa.yml`` después de
``python -m build``, para que el sdist publicado y el atestado por
SLSA sean el mismo archivo. No toca el wheel: ese ya es determinista.
"""
import argparse
import gzip
import io
import os
import sys
import tarfile


def normalize(path: str, epoch: int) -> None:
    with open(path, "rb") as fh:
        raw = fh.read()
    tar_bytes = gzip.decompress(raw)
    src = tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r")
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as dst:
        for member in src.getmembers():
            member.mtime = epoch
            member.uid = 0
            member.gid = 0
            member.uname = ""
            member.gname = ""
            # El tar original es PAX y cada miembro lleva su mtime
            # también en pax_headers: al escribir, ese valor manda
            # sobre el atributo mtime, así que hay que vaciarlo.
            member.pax_headers = {}
            data = src.extractfile(member) if member.isfile() else None
            dst.addfile(member, data)
    buf = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=buf, mtime=epoch, compresslevel=9
    ) as gz:
        gz.write(out.getvalue())
    with open(path, "wb") as fh:
        fh.write(buf.getvalue())


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdists", nargs="+", help=".tar.gz a normalizar")
    parser.add_argument(
        "--epoch",
        type=int,
        default=None,
        help="mtime (por defecto, $SOURCE_DATE_EPOCH)",
    )
    args = parser.parse_args(argv)
    epoch = args.epoch
    if epoch is None:
        raw = os.environ.get("SOURCE_DATE_EPOCH")
        if raw is None:
            print(
                "normalize_sdist: falta SOURCE_DATE_EPOCH (o --epoch)",
                file=sys.stderr,
            )
            return 2
        epoch = int(raw)
    for path in args.sdists:
        if not path.endswith(".tar.gz"):
            print(f"normalize_sdist: {path} no es un .tar.gz", file=sys.stderr)
            return 2
        normalize(path, epoch)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
