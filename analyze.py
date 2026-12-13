"""Анализ журнала (неделя 3): выгрузка в CSV и самый долгий переход между шагами.

Запуск: python analyze.py [журнал.jsonl] [выход.csv]
По умолчанию: journal.jsonl → journal.csv

CSV открывается в Excel / LibreOffice (разделитель — точка с запятой).
Его же можно загрузить в PM4Py: case_id, activity, timestamp.
"""

import csv
import sys
from collections import defaultdict
from datetime import datetime

import journal

COLUMNS = ["case_id", "activity", "timestamp", "category", "action", "entry_id", "prev_hash", "hash"]


def export_csv(events, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig — чтобы Excel понял кириллицу
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(events)


def transitions(events):
    """Для каждой пары шагов «A → B» внутри одного обращения — список длительностей в секундах."""
    by_case = defaultdict(list)
    for e in events:
        by_case[e["case_id"]].append(e)
    result = defaultdict(list)
    for case_events in by_case.values():
        case_events.sort(key=lambda e: e["timestamp"])
        for a, b in zip(case_events, case_events[1:]):
            seconds = (datetime.fromisoformat(b["timestamp"]) - datetime.fromisoformat(a["timestamp"])).total_seconds()
            result[(a["activity"], b["activity"])].append(seconds)
    return result


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else None
    target = sys.argv[2] if len(sys.argv) > 2 else "journal.csv"
    events = journal.read_events(source)
    if not events:
        print("Журнал пуст.")
        return
    export_csv(events, target)
    print(f"Выгружено событий: {len(events)} → {target}\n")

    stats = transitions(events)
    rows = sorted(stats.items(), key=lambda item: sum(item[1]) / len(item[1]), reverse=True)
    print(f"{'Переход':45} {'раз':>4} {'среднее, с':>11} {'макс, с':>8}")
    for (a, b), times in rows:
        print(f"{a + ' → ' + b:45} {len(times):>4} {sum(times) / len(times):>11.1f} {max(times):>8.0f}")
    (a, b), times = rows[0]
    print(f"\nСамый долгий переход в среднем: {a} → {b} ({sum(times) / len(times):.1f} с)")


if __name__ == "__main__":
    main()
