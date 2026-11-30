"""Tests del CLI rr-pf (#15)."""
import json

import pytest

from rr_pf import ExactCSR, MNE
from rr_pf.audit import append_log, certificate_for_mne
from rr_pf.cli import main


def test_cli_version(capsys):
    assert main(["version"]) == 0
    assert capsys.readouterr().out.strip() == "3.1.2"


def test_cli_verify_ok_y_mal(tmp_path, capsys):
    path = tmp_path / "ops.jsonl"
    append_log(path, certificate_for_mne("add", MNE(1), MNE(2)))
    assert main(["verify", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == {"checked": 1, "ok": 1, "bad": []}
    with open(path, "a", encoding="utf-8") as fh:
        fh.write('{"op": "add", "inputs": ["[0, 0]", "[0, 0]"], '
                 '"output": "[9, 9]", "rule": "falso", "version": "3.1.2"}\n')
    assert main(["verify", str(path)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["bad"] == [2]


def test_cli_verify_archivo_inexistente():
    assert main(["verify", "no-existe.jsonl"]) == 2


def test_cli_audit_pasa(capsys):
    assert main(["audit", "--seed", "20261129", "--n", "10"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["failed"] == [] and report["seed"] == 20261129


def test_cli_sin_subcomando_falla():
    with pytest.raises(SystemExit):
        main([])



@pytest.mark.parametrize("bad_n", ["0", "-1"])
def test_cli_audit_rechaza_cantidad_de_casos_no_positiva(bad_n):
    with pytest.raises(SystemExit) as exc:
        main(["audit", "--n", bad_n])
    assert exc.value.code == 2
