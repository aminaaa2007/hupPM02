"""Тесты командной строки."""

import subprocess
import sys
from pathlib import Path

import pytest

from intake_hub.cli import build_parser, main

ROOT = Path(__file__).resolve().parent.parent


def run_cli(settings, *args):
    return main(["--db", settings.db_path, *args])


def test_run_csv_only(settings, capsys):
    code = run_cli(settings, "run", "--csv", settings.csv_path, "--price-list", settings.price_csv)
    out = capsys.readouterr().out
    assert code == 0
    assert "Принято:    31" in out
    assert "PHONE=2" in out


def test_run_with_portal(settings, portal, capsys):
    code = run_cli(settings, "run", "--csv", settings.csv_path, "--portal", portal.url,
                   "--price-list", settings.price_csv)
    assert code == 0
    assert "Принято:    54" in capsys.readouterr().out


def test_run_portal_failure_exit_code(settings, failing_portal, capsys):
    code = run_cli(settings, "run", "--portal", failing_portal.url, "--retries", "1",
                   "--price-list", settings.price_csv)
    assert code == 1
    assert "ОШИБКА источника" in capsys.readouterr().out


def test_run_requires_source(settings, capsys):
    assert run_cli(settings, "run", "--price-list", settings.price_csv) == 2
    assert "Не указан" in capsys.readouterr().err


def test_report_and_export(settings, tmp_path, capsys):
    run_cli(settings, "run", "--csv", settings.csv_path, "--price-list", settings.price_csv)
    capsys.readouterr()
    out_csv = tmp_path / "e.csv"
    assert run_cli(settings, "report", "--export", str(out_csv)) == 0
    out = capsys.readouterr().out
    assert "СВОДКА ПО ЗАЯВКАМ" in out
    assert "Выгружено строк: 31" in out
    assert out_csv.exists()


def test_show_filter(settings, capsys):
    run_cli(settings, "run", "--csv", settings.csv_path, "--price-list", settings.price_csv)
    capsys.readouterr()
    run_cli(settings, "show", "--status", "accepted", "--source", "csv")
    assert "Всего: 31" in capsys.readouterr().out
    run_cli(settings, "show", "--status", "done")
    assert "Всего: 0" in capsys.readouterr().out


def test_parser_rejects_bad_status():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["show", "--status", "bogus"])


def test_module_entry_point(settings):
    proc = subprocess.run(
        [sys.executable, "-m", "intake_hub", "--db", settings.db_path, "report"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert proc.returncode == 0
    assert "СВОДКА ПО ЗАЯВКАМ" in proc.stdout
