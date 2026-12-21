"""Локальный имитатор портала заявок (JSON API) для запуска без интернета.

Запуск: ``python tools/fake_portal.py [--port 8765] [--fail-first 2]``.
Режим сбоя: первые N запросов возвращают HTTP 503.
"""

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "portal_requests.json"
HOST = "127.0.0.1"
DEFAULT_PORT = 8765


class PortalServer(HTTPServer):
    """HTTP-сервер с счётчиком запросов и режимом сбоя."""

    def __init__(self, address: tuple[str, int], fail_first: int = 0, data_file: Path = DATA_FILE):
        """Создать сервер.

        Аргументы:
            address: пара (хост, порт); порт 0 — выбрать свободный.
            fail_first: сколько первых запросов отвечать кодом 503.
            data_file: JSON-файл с заявками.
        """
        super().__init__(address, PortalHandler)
        self.fail_first = fail_first
        self.hits = 0
        self.payload = json.loads(Path(data_file).read_text(encoding="utf-8"))

    @property
    def url(self) -> str:
        """Адрес API заявок."""
        return f"http://{HOST}:{self.server_address[1]}/api/requests"


class PortalHandler(BaseHTTPRequestHandler):
    """Обработчик запросов имитатора."""

    server: PortalServer

    def do_GET(self) -> None:
        """Ответить на GET-запрос."""
        if self.path.split("?")[0] != "/api/requests":
            self._send(404, {"error": "not found"})
            return
        self.server.hits += 1
        if self.server.hits <= self.server.fail_first:
            self._send(503, {"error": "service unavailable"})
            return
        self._send(200, self.server.payload)

    def _send(self, code: int, body: dict) -> None:
        """Отправить JSON-ответ."""
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        """Печатать краткий журнал запросов."""
        print(f"[portal] {self.address_string()} {fmt % args}", flush=True)


def start_in_thread(port: int = 0, fail_first: int = 0) -> PortalServer:
    """Запустить сервер в фоновом потоке и вернуть его (для тестов и скриптов)."""
    server = PortalServer((HOST, port), fail_first=fail_first)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> None:  # pragma: no cover - ручной запуск
    """Запустить имитатор в текущем потоке."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--fail-first", type=int, default=0, help="первые N ответов — 503")
    args = parser.parse_args()
    server = PortalServer((HOST, args.port), fail_first=args.fail_first)
    print(f"[portal] слушаю {server.url}, сбой на первых запросах: {args.fail_first}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
