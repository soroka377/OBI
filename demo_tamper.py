"""Демонстрация F6 на защите: меняем запись в журнале — verify.py это находит.

Настоящий journal.jsonl не трогается: скрипт работает с копией journal_demo.jsonl.

Запуск: python demo_tamper.py
"""

import json
import shutil
from pathlib import Path

import journal
import verify

DEMO = Path(__file__).parent / "journal_demo.jsonl"


def show(title):
    problems = verify.verify(DEMO)
    print(f"\n{title}")
    if problems:
        print("  verify: ЦЕПОЧКА НАРУШЕНА")
        for problem in problems:
            print("   ", problem)
    else:
        print("  verify: журнал цел")


def main():
    # 1. Берём копию настоящего журнала, а если его нет — пишем 5 учебных событий.
    if journal.JOURNAL_FILE.exists() and journal.read_events():
        shutil.copy(journal.JOURNAL_FILE, DEMO)
    else:
        DEMO.unlink(missing_ok=True)
        real_file = journal.JOURNAL_FILE
        journal.JOURNAL_FILE = DEMO  # временно пишем в демо-файл
        journal.log_event(1, "received")
        journal.log_event(1, "classified", "how_to", entry_id=6)
        journal.log_event(1, "answered", "how_to", "ответил", 6)
        journal.log_event(2, "received")
        journal.log_event(2, "handed_off", "suspicious", "передал человеку", 7)
        journal.JOURNAL_FILE = real_file

    lines = DEMO.read_text(encoding="utf-8").splitlines()
    show(f"Шаг 1. Исходный журнал ({len(lines)} записей).")

    # 2. «Злоумышленник» меняет итог одного обращения: будто бот сам ответил, а не передал человеку.
    number = len(lines) // 2  # запись из середины журнала
    record = json.loads(lines[number])
    new_action = "ответил" if record["action"] != "ответил" else "отказал"
    print(f"\nШаг 2. Меняем строку {number + 1}: action «{record['action']}» → «{new_action}», hash не трогаем.")
    record["action"] = new_action
    lines[number] = json.dumps(record, ensure_ascii=False)
    DEMO.write_text("\n".join(lines) + "\n", encoding="utf-8")
    show("Шаг 3. Проверяем снова.")

    # 3. Удаляем запись целиком: ломается связь prev_hash у следующей.
    del lines[number]
    DEMO.write_text("\n".join(lines) + "\n", encoding="utf-8")
    show(f"Шаг 4. Удалили строку {number + 1} целиком и проверяем.")

    print(f"\nФайл для просмотра: {DEMO.name}. Настоящий журнал не изменён.")


if __name__ == "__main__":
    main()
