import argparse
import json
import math
import sys
from pathlib import Path
from tasks import variant
from tutor import Tutor


def check(task, raw):
    if isinstance(task.target, str):
        value = raw.strip().upper().translate(str.maketrans("АВС", "ABC"))
        if value not in ("A", "B", "C"):
            raise ValueError
        return value, value == task.target
    value = float(raw.replace(",", "."))
    if not math.isfinite(value):
        raise ValueError
    return value, abs(value - task.target) <= 0.001000000001


def examiner(task, raw, attempt):
    value, ok = check(task, raw)
    action = "accept" if ok else "hint" if attempt == 1 else "review"
    msg = {"accept": "Ответ верный. Переходи дальше.",
           "hint": f"Тема «{task.topic}». Первая ошибка. Выбери подсказку.",
           "review": "Вторая ошибка. Добавь тему в план повторения."}[action]
    return dict(sender="Экзаменатор", recipient="Наставник", message=msg,
                action=action, context=task.context, strategies=task.strategies,
                tool="check", answer=value, target=task.target, correct=ok)


class Session:
    def __init__(self, number, tutor=None):
        self.tasks = variant(number)
        self.tutor = tutor
        self.i = self.score = 0
        self.errors = {}
        self.log = []

    def memory(self):
        return dict(index=self.i, points=self.score, errors=self.errors.copy())

    def submit(self, raw):
        task = self.tasks[self.i]
        attempt = self.errors.get(task.topic, 0) + 1
        report = examiner(task, raw, attempt)
        event = dict(before=self.memory(), question=task.question, user=raw, report=report)
        if report["action"] == "hint":
            if self.tutor is None:
                self.tutor = Tutor()
            idx, event["llm"] = self.tutor.choose(report)
            reply = "Подсказка. " + task.hints[idx] + " Попробуйте ещё раз."
        elif report["action"] == "accept":
            points = 3 - attempt
            self.score += points
            reply = "Верно с первой попытки. +2" if attempt == 1 else "Верно после подсказки. +1"
            self.i += 1
        else:
            reply = "0 баллов. Повторите тему «" + task.review + "»."
            self.i += 1
        if not report["correct"]:
            self.errors[task.topic] = attempt
        event.update(after=self.memory(), reply=reply)
        self.log.append(event)
        return reply

    def summary(self):
        rows = [f"Итог — {self.score}/12", "Слабые места | Ошибок | Что повторить"]
        for t in self.tasks[:self.i]:
            if t.topic in self.errors:
                rows.append(f"{t.topic} | {self.errors[t.topic]} | {t.review}")
        if not self.errors:
            rows.append("Ошибок нет.")
        rows.append("Ответы")
        for j, t in enumerate(self.tasks[:self.i], 1):
            target = t.target if isinstance(t.target, str) else f"{t.target:.6g}"
            rows.append(f"{j}. {t.solution} Ответ — {target}.")
        return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", type=int, default=10)
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    session = Session(args.variant)
    print(f"Практикум • Вариант {args.variant} • 6 заданий")
    print("Сразу верно — 2 балла, после подсказки — 1, иначе 0. Допуск ±0,001.")
    print("Введите число или букву варианта. Решения появятся в конце.")
    while session.i < len(session.tasks):
        t = session.tasks[session.i]
        print(f"\n{session.i+1}/6 · {t.topic}\n{t.question}")
        try:
            raw = input("Ответ > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("Сеанс прерван.")
            return
        try:
            check(t, raw)
        except ValueError:
            print("Неверный формат. Попытка сохранена.")
            continue
        if not sys.stdin.isatty():
            print(raw)
        print(session.submit(raw))
    print(session.summary())
    if args.log:
        data = dict(variant=args.variant, turns=session.log, result=session.summary())
        args.log.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
