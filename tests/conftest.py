"""Deselección por defecto de los tests lentos.

Los tests marcados `slow` tardan minutos (cálculo exacto con
`Fraction` de números de millones de dígitos). La librería ofrece
calidad, no velocidad: el tiempo es el precio del enclosure
exacto. Por eso la suite por defecto —y la corrida de mutmut,
que corre `pytest tests`— los salta. Para correrlos:

    pytest --run-slow
    pytest --run-slow tests/test_slow.py
"""

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="run tests marked slow (tardan minutos; ver tests/test_slow.py)",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-slow"):
        return
    skip_slow = pytest.mark.skip(
        reason="test lento: correr con pytest --run-slow"
    )
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)
