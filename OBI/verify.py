"""Проверка целостности журнала (F6).

Скрипт идёт по journal.jsonl сверху вниз и для каждой записи проверяет две вещи:
  1. prev_hash записи равен hash предыдущей записи (у первой — GENESIS, 64 нуля).
     Не совпал — значит, запись удалили, вставили или переставили.
  2. hash записи, посчитанный заново, равен записанному.
     Не совпал — значит, содержимое записи изменили.
Считает хэш та же функция journal.compute_hash, что и при записи журнала.

Запуск:
    python verify.py                  — проверить journal.jsonl
    python verify.py путь/к/файлу     — проверить другой журнал

Демонстрация на защите: python demo_tamper.py (или вручную поменять одну запись
в journal.jsonl и снова запустить verify.py).
"""

import json
import sys
from pathlib import Path

import journal


def verify(path):
    """Проверяет журнал. Возвращает список найденных проблем (пустой — журнал цел)."""
    problems = []
    expected_prev = journal.GENESIS
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()

    for number, line in enumerate(lines, start=1):  # номера строк как в редакторе, с 1
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"строка {number}: это не JSON, запись испорчена")
            break  # дальше цепочку проверить нельзя

        if record.get("prev_hash") != expected_prev:
            problems.append(f"строка {number}: prev_hash не совпадает с hash предыдущей записи "
                            f"(запись удалили, вставили или переставили)")
        if journal.compute_hash(record, record.get("prev_hash", "")) != record.get("hash"):
            problems.append(f"строка {number}: hash не совпадает с содержимым (запись изменили)")

        expected_prev = record.get("hash")  # следующая запись должна ссылаться на эту

    return problems


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else journal.JOURNAL_FILE
    if not path.exists():
        print(f"Журнал не найден: {path}")
        sys.exit(1)
    problems = verify(path)
    if problems:
        print(f"ЦЕПОЧКА НАРУШЕНА в {path}:")
        for problem in problems:
            print("  " + problem)
        sys.exit(1)
    count = sum(1 for line in open(path, encoding="utf-8") if line.strip())
    print(f"Журнал цел: {count} записей, цепочка хэшей не нарушена.")


if __name__ == "__main__":
    main()
