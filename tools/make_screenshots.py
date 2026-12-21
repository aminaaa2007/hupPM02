"""Снимки экрана веб-интерфейса и терминальных кадров (playwright + Chrome headless).

Запуск из корня проекта: ``python tools/make_screenshots.py [каталог_снимков]``.
Терминальные кадры строятся из реальных файлов outputs/*.txt.
"""

import html
import socket
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from intake_hub.config import Settings  # noqa: E402
from intake_hub.pipeline import Pipeline  # noqa: E402
from intake_hub.sources import CsvSource, HttpSource  # noqa: E402
from intake_hub.storage import Storage  # noqa: E402
from intake_hub.web import create_app  # noqa: E402
from tools.fake_portal import start_in_thread  # noqa: E402

CHROME = "/usr/bin/google-chrome"
OUTPUTS = ROOT.parent / "outputs"
DEFAULT_SHOTS = ROOT.parent / "shots"
FIXED_NOW = datetime(2026, 11, 9, 10, 20, 0)

CLIP_JS = """(limit) => {
  const foot = document.querySelector('.foot').getBoundingClientRect();
  const full = Math.ceil(foot.bottom + window.scrollY) + 24;
  if (full <= limit + 40) { return Math.min(full, limit); }
  let cut = limit;
  for (const tr of document.querySelectorAll('tbody tr')) {
    const bottom = tr.getBoundingClientRect().bottom + window.scrollY;
    if (bottom <= limit - 4) { cut = Math.max(cut === limit ? 0 : cut, Math.ceil(bottom) + 1); }
  }
  return cut;
}"""

TERMINAL_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body {{ margin: 0; background: #1b1e27; }}
body {{ padding: 28px; width: 1224px; font-family: "DejaVu Sans Mono", monospace; }}
.win {{ background: #0f1117; border-radius: 12px; overflow: hidden;
  box-shadow: 0 10px 30px rgba(0,0,0,.5); border: 1px solid #2c3140; }}
.bar {{ background: #262a36; height: 38px; display: flex; align-items: center; padding: 0 16px;
  gap: 8px; position: relative; }}
.dot {{ width: 12px; height: 12px; border-radius: 50%; }}
.title {{ position: absolute; left: 0; right: 0; text-align: center; color: #aab1c3;
  font-size: 13px; }}
pre {{ margin: 0; padding: 18px 22px 22px; color: #d7dbe6; font-size: {size}px;
  line-height: 1.38; white-space: pre; font-family: "DejaVu Sans Mono", monospace; }}
.cmd {{ color: #7ee2a8; }} .ok {{ color: #6fd08c; }} .bad {{ color: #ff7b7b; }}
.warn {{ color: #f2c36b; }} .dim {{ color: #8a92a8; }}
</style></head><body><div class="win"><div class="bar">
<span class="dot" style="background:#ff5f57"></span><span class="dot" style="background:#febc2e">
</span><span class="dot" style="background:#28c840"></span>
<span class="title">{title}</span></div><pre>{body}</pre></div></body></html>"""


def colorize(line: str) -> str:
    """Подсветить строку терминального вывода."""
    safe = html.escape(line)
    if line.startswith("$ "):
        return f'<span class="cmd">{safe}</span>'
    if " PASSED" in line:
        return safe.replace(" PASSED", ' <span class="ok">PASSED</span>', 1)
    if line.startswith(("WARNING", "ERROR")) or "ОШИБКА" in line:
        cls = "warn" if line.startswith("WARNING") else "bad"
        return f'<span class="{cls}">{safe}</span>'
    if "passed" in line and "=" in line:
        return f'<span class="ok">{safe}</span>'
    if line.startswith(("---", "===")) or line.startswith("Name"):
        return f'<span class="dim">{safe}</span>'
    return safe


def terminal_page(path: Path, title: str, size: int, head: int = 0, tail: int = 0) -> str:
    """Построить HTML терминального окна из текстового файла.

    Если заданы head и tail, длинный вывод сокращается: первые head и последние tail строк,
    между ними — явная пометка о числе пропущенных строк.
    """
    lines = path.read_text(encoding="utf-8").rstrip("\n").splitlines()
    if head and tail and len(lines) > head + tail:
        skipped = len(lines) - head - tail
        marker = f"--- ... пропущено строк вывода: {skipped} ... ---"
        lines = lines[:head] + [marker] + lines[-tail:]
    body = "\n".join(colorize(line) for line in lines)
    return TERMINAL_HTML.format(title=html.escape(title), body=body, size=size)


def free_port() -> int:
    """Найти свободный порт."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def terminal_shots(browser, shots: Path) -> None:
    """Снимки терминала: pytest, cli_run, coverage."""
    jobs = [
        ("pytest_output.txt", "terminal_pytest.png", "pytest -v — intake_hub", 13, 18, 17),
        ("cli_run.txt", "terminal_cli_run.png", "python -m intake_hub run", 20, 0, 0),
        ("coverage.txt", "terminal_coverage.png", "coverage report -m", 15, 0, 0),
    ]
    page = browser.new_page(viewport={"width": 1280, "height": 200})
    for source, target, title, size, head, tail in jobs:
        page.set_content(terminal_page(OUTPUTS / source, title, size, head, tail))
        page.screenshot(path=str(shots / target), full_page=True)
    page.close()


def web_shots(browser, shots: Path) -> None:
    """Снимки веб-интерфейса на заполненной временной базе."""
    tmp = Path(tempfile.mkdtemp())
    settings = Settings(
        db_path=str(tmp / "demo.db"),
        price_csv=str(ROOT / "data/price_list.csv"),
        csv_path=str(ROOT / "data/requests.csv"),
    )
    portal = start_in_thread()
    settings.portal_url = portal.url
    Pipeline(
        settings,
        [CsvSource(settings.csv_path), HttpSource(portal.url, 1, 2, backoff=0)],
        Storage(settings.db_path),
    ).run()
    app = create_app(settings, clock=lambda: FIXED_NOW)
    port = free_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    page = browser.new_page(viewport={"width": 1280, "height": 800})

    def shot(name: str) -> None:
        """Снимок видимой области; обрезка по содержимому, без разрезанных строк."""
        height = page.evaluate(CLIP_JS, 800)
        page.screenshot(
            path=str(shots / name), clip={"x": 0, "y": 0, "width": 1280, "height": height}
        )

    page.goto(base + "/")
    shot("web_index.png")
    page.goto(base + "/requests")
    shot("web_requests.png")
    page.goto(base + "/requests?status=accepted&source=portal")
    shot("web_requests_filter.png")
    page.goto(base + "/rejects")
    shot("web_rejects.png")
    page.goto(base + "/new")
    shot("web_new_form.png")
    page.fill("[name=customer_name]", "Иванов 77")
    page.fill("[name=phone]", "12-34")
    page.fill("[name=email]", "ivanov.example.com")
    page.fill("[name=problem]", "")
    page.click("button.btn")
    shot("web_new_error.png")
    page.goto(base + "/new")
    page.fill("[name=customer_name]", "Сидоров Илья Петрович")
    page.fill("[name=phone]", "+7 (900) 555-44-33")
    page.fill("[name=email]", "sidorov@example.com")
    page.select_option("[name=model_code]", "KKM-410")
    page.select_option("[name=priority]", "urgent")
    page.fill("[name=problem]", "Ошибка связи с фискальным накопителем")
    page.click("button.btn")
    shot("web_new_ok.png")
    page.close()
    server.shutdown()
    portal.shutdown()
    portal.server_close()


def main() -> None:
    """Сделать все снимки."""
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SHOTS
    shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        web_shots(browser, shots)
        terminal_shots(browser, shots)
        browser.close()
    print(f"Снимки сохранены в {shots}")


if __name__ == "__main__":
    main()
