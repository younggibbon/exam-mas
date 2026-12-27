"""Локальный интерфейс одного экзамена. Запуск: python3 gui.py."""
import argparse
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from pathlib import Path
from urllib.parse import urlsplit

from exam import Session, check

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
DEMO = (ROOT / "examples/input.txt").read_text(encoding="utf-8").splitlines()


class InvalidInput(Exception):
    pass


class Practice:
    def __init__(self):
        self.revision = 0
        self.session = Session(10)
        self.number = 10
        self.demo = False

    def reset(self, number, demo=False):
        if type(number) is not int or not 1 <= number <= 9999:
            raise InvalidInput("Введите целый номер от 1 до 9999.")
        self.demo = demo
        self.number = 10 if demo else number
        self.session = Session(self.number, tutor=self.session.tutor)
        self.revision += 1

    def submit(self, raw):
        s = self.session
        if s.i == len(s.tasks):
            raise InvalidInput("Сеанс уже завершён.")
        if self.demo:
            raw = DEMO[len(s.log)]
        if not isinstance(raw, str) or len(raw) > 40:
            raise InvalidInput("Проверьте длину ответа.")
        task = s.tasks[s.i]
        try:
            check(task, raw)
        except ValueError:
            if isinstance(task.target, str):
                raise InvalidInput("Выберите один из трёх ответов.") from None
            raise InvalidInput("Введите число с точкой или запятой, например 0,25.") from None
        s.submit(raw.strip())
        self.revision += 1

    def state(self):
        s = self.session
        done = s.i == len(s.tasks)
        tasks = []
        for i, t in enumerate(s.tasks):
            task = dict(topic=t.topic)
            if i == s.i or done:
                task["question"] = t.question
            if done:
                task.update(target=t.target, solution=t.solution, review=t.review)
            tasks.append(task)

        # До конца экзамена скрываем эталон, в том числе в промпте модели.
        turns = []
        for event in s.log:
            item = {key: event[key] for key in ("before", "after", "user", "reply")}
            item["report"] = {key: event["report"][key] for key in
                              ("action", "message", "correct", "tool", "sender", "recipient")}
            if "llm" in event:
                item["llm"] = {key: event["llm"][key] for key in ("model", "choice", "probabilities")}
                item["hints"] = s.tasks[event["before"]["index"]].hints
            turns.append(item)
        return dict(variant=self.number, revision=self.revision, demo=self.demo,
                    suggested=DEMO[len(s.log)] if self.demo and not done else None,
                    tasks=tasks, turns=turns, done=done, **s.memory())

    def export(self):
        if self.session.i != len(self.session.tasks):
            raise InvalidInput("Журнал с решениями доступен после завершения экзамена.")
        return dict(variant=self.number, turns=self.session.log, result=self.session.summary())


class Handler(BaseHTTPRequestHandler):
    def send_data(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; img-src 'self' data:")
        if mime == "application/json" and self.path == "/session.json" and status == 200:
            self.send_header("Content-Disposition", 'attachment; filename="session.json"')
        self.end_headers()
        self.wfile.write(data)

    def json(self, data, status=200):
        self.send_data(json.dumps(data, ensure_ascii=False).encode(), "application/json", status)

    def local(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, mime = ASSETS[path]
            return self.send_data((ROOT / "web" / name).read_bytes(), mime)
        if path == "/state":
            with self.server.lock:
                return self.json(self.server.practice.state())
        if self.path == "/session.json":
            try:
                with self.server.lock:
                    return self.json(self.server.practice.export())
            except InvalidInput as exc:
                return self.json(dict(error=str(exc)), 409)
        self.send_error(404)

    def do_POST(self):
        origin = "http://" + self.headers.get("Host", "")
        if (not self.local() or self.headers.get("Origin") != origin or
                self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self.json(dict(error="Ошибка формата запроса."), 400)
        with self.server.lock:
            self.update(body)

    def update(self, body):
        practice = self.server.practice
        if body.get("revision") != practice.revision:
            return self.json(dict(error="Сеанс изменился в другой вкладке. Данные обновлены."), 409)
        try:
            if self.path == "/start":
                practice.reset(body.get("variant"), body.get("demo") is True)
            elif self.path == "/answer":
                practice.submit(body.get("answer"))
            else:
                return self.send_error(404)
        except InvalidInput as exc:
            return self.json(dict(error=str(exc)), 400)
        except (OSError, ImportError, RuntimeError, ValueError) as exc:
            print(f"Ошибка модели: {exc}", flush=True)
            return self.json(dict(error="Не удалось загрузить модель. Проверьте зависимости и доступ к весам. Попытка сохранена."), 503)
        self.json(practice.state())

    def log_message(self, fmt, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.practice = Practice()
        server.lock = Lock()
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Практикум  {url}\nОставьте это окно открытым. Для остановки нажмите Ctrl+C.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nСеанс завершён.")


if __name__ == "__main__":
    main()
