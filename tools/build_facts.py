"""Сбор фактов для отчёта: тесты, покрытие, строки кода, итоги реального прогона.

Запуск из корня проекта: ``python tools/build_facts.py``. Результат — docs/facts.json.
"""

import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from intake_hub.config import Settings  # noqa: E402
from intake_hub.pipeline import Pipeline  # noqa: E402
from intake_hub.sources import CsvSource, HttpSource  # noqa: E402
from intake_hub.storage import Storage  # noqa: E402
from tools.fake_portal import start_in_thread  # noqa: E402


def count_loc(path: Path) -> int:
    """Число строк кода: без пустых строк и строк-комментариев (докстринги считаются)."""
    total = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            total += 1
    return total


def loc_by_module() -> dict[str, int]:
    """Строки кода по модулям пакета и инструментов."""
    result = {}
    for folder in ("intake_hub", "tools", "tests"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            if path.name == "__init__.py" and path.stat().st_size == 0:
                continue
            result[path.relative_to(ROOT).as_posix()] = count_loc(path)
    return result


def run_tests_with_coverage() -> tuple[int, int, float]:
    """Запустить pytest под coverage; вернуть (passed, failed, покрытие %)."""
    cov_json = Path(tempfile.mkdtemp()) / "cov.json"
    proc = subprocess.run(
        [sys.executable, "-m", "coverage", "run", "-m", "pytest", "-q"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    passed = re.search(r"(\d+) passed", proc.stdout)
    failed = re.search(r"(\d+) failed", proc.stdout)
    subprocess.run(
        [sys.executable, "-m", "coverage", "json", "-o", str(cov_json)],
        cwd=ROOT, capture_output=True, check=True,
    )
    percent = json.loads(cov_json.read_text())["totals"]["percent_covered"]
    return (
        int(passed.group(1)) if passed else 0,
        int(failed.group(1)) if failed else 0,
        round(percent, 2),
    )


def real_run() -> dict:
    """Выполнить реальный прогон (CSV + имитатор портала) во временной базе."""
    tmp = Path(tempfile.mkdtemp())
    settings = Settings(db_path=str(tmp / "facts.db"), price_csv=str(ROOT / "data/price_list.csv"))
    portal = start_in_thread()
    started = time.perf_counter()
    try:
        sources = [
            CsvSource(ROOT / "data/requests.csv"),
            HttpSource(portal.url, settings.retries, settings.timeout),
        ]
        storage = Storage(settings.db_path)
        result = Pipeline(settings, sources, storage).run()
    finally:
        portal.shutdown()
        portal.server_close()
    elapsed = round(time.perf_counter() - started, 3)
    return {
        "received": result.total,
        "per_source": result.per_source,
        "accepted": result.accepted,
        "rejected": result.rejected,
        "duplicates": result.duplicates,
        "total_cost": result.total_cost,
        "reject_reasons": dict(sorted(result.reasons.items())),
        "by_priority": storage.stats()["by_priority"],
        "run_seconds": elapsed,
        "pipeline_seconds": result.seconds,
    }


def main() -> None:
    """Собрать факты и записать docs/facts.json."""
    passed, failed, coverage = run_tests_with_coverage()
    loc = loc_by_module()
    package_loc = sum(v for k, v in loc.items() if k.startswith("intake_hub/"))
    facts = {
        "tests_passed": passed,
        "tests_failed": failed,
        "coverage_percent": coverage,
        "loc_method": "строки без пустых и без комментариев (докстринги включены)",
        "loc_by_module": loc,
        "loc_package_total": package_loc,
        "loc_tests_total": sum(v for k, v in loc.items() if k.startswith("tests/")),
        "loc_tools_total": sum(v for k, v in loc.items() if k.startswith("tools/")),
        "price_items": 12,
        "run": real_run(),
    }
    out = ROOT / "docs" / "facts.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"facts.json записан: {out}")


if __name__ == "__main__":
    main()
