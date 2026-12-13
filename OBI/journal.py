"""Журнал событий (F5, F7, неделя 3).

Каждое событие — одна строка JSON в файле journal.jsonl:
    case_id    — номер обращения (одно обращение = один вопрос и всё, что с ним было)
    timestamp  — время события, ISO 8601
    activity   — шаг процесса: received, classified, answered, handed_off, refused, ...
    category   — how_to / suspicious / request / off_topic / unknown
    action     — итог для отчёта: ответил / передал человеку / отказал / уточнил / ошибка
    entry_id   — номер записи базы знаний (если есть)
    prev_hash  — хэш предыдущей записи (F6)
    hash       — хэш этой записи (F6)

Текст сообщения и данные пользователя в журнал НЕ пишутся.
"""

import hashlib
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path

JOURNAL_FILE = Path(os.getenv("JOURNAL_FILE", Path(__file__).parent / "journal.jsonl"))


# ---------------------------------------------------------------------------
# F6 — ХЭШ-ЦЕПОЧКА
#
# Идея: каждая запись хранит хэш предыдущей (prev_hash) и свой хэш (hash).
# hash = SHA-256( prev_hash + содержимое записи ).
# Если кто-то поменяет хоть одну букву в старой записи, её хэш при пересчёте
# не совпадёт с записанным, а у следующей записи не сойдётся prev_hash.
# Найти это помогает verify.py.
#
# Первая запись журнала ссылается на GENESIS — «нулевой» хэш из 64 нулей
# (длина как у настоящего SHA-256 в шестнадцатеричном виде).
# ---------------------------------------------------------------------------

GENESIS = "0" * 64

# Поля записи, которые входят в хэш. prev_hash добавляется отдельно, а hash не входит:
# хэш не может считаться от самого себя.
HASHED_FIELDS = ["case_id", "timestamp", "activity", "category", "action", "entry_id"]


def record_to_bytes(record):
    """Превращает запись в байты всегда одинаково.

    sort_keys=True — порядок полей не важен; separators без пробелов и
    ensure_ascii=False — одна и та же запись всегда даёт ровно одну строку.
    verify.py пользуется этой же функцией, поэтому считает так же.
    """
    data = {name: record.get(name) for name in HASHED_FIELDS}
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return text.encode("utf-8")


def compute_hash(record, prev_hash):
    """SHA-256 от prev_hash и содержимого записи, шестнадцатеричной строкой (64 символа)."""
    return hashlib.sha256(prev_hash.encode("utf-8") + record_to_bytes(record)).hexdigest()


def get_last_hash(path=None):
    """hash последней записи журнала. Журнала нет или он пуст — GENESIS."""
    path = Path(path) if path else JOURNAL_FILE
    if not path.exists():
        return GENESIS
    last_line = ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last_line = line
    if not last_line:
        return GENESIS
    return json.loads(last_line)["hash"]


# ---------------------------------------------------------------------------
# Запись и чтение журнала
# ---------------------------------------------------------------------------

def log_event(case_id, activity, category="unknown", action="", entry_id=None):
    """Добавляет событие в журнал. Ошибка записи не должна ронять бота."""
    record = {
        "case_id": case_id,
        "timestamp": datetime.now().isoformat(timespec="milliseconds"),
        "activity": activity,
        "category": category,
        "action": action,
        "entry_id": entry_id,
    }
    try:
        prev_hash = get_last_hash()
        record["prev_hash"] = prev_hash
        record["hash"] = compute_hash(record, prev_hash)
        with open(JOURNAL_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except (OSError, ValueError, KeyError) as error:
        # OSError — нет доступа к файлу; ValueError/KeyError — последняя строка журнала испорчена.
        # Бот всё равно отвечает человеку, а проблему покажет verify.py.
        print(f"[journal] не удалось записать событие: {error}")
    return record


def read_events(path=None):
    """Возвращает все события журнала списком словарей."""
    path = Path(path) if path else JOURNAL_FILE
    if not path.exists():
        return []
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def new_case_id():
    """Следующий номер обращения: на 1 больше самого большого в журнале."""
    numbers = [e["case_id"] for e in read_events() if isinstance(e.get("case_id"), int)]
    return max(numbers, default=0) + 1


# ---------------------------------------------------------------------------
# F7 — /report
# ---------------------------------------------------------------------------

CATEGORY_NAMES = {
    "how_to": "как сделать",
    "suspicious": "подозрительная ситуация",
    "request": "нужна помощь человека",
    "off_topic": "вне темы",
    "unknown": "не определена",
}


def build_report(events=None):
    """Сводка по журналу: обращения по категориям и итоги."""
    events = read_events() if events is None else events
    if not events:
        return "Журнал пуст."

    # Категория обращения — из события classified, итог — из последнего события с action.
    case_category = {}
    case_action = {}
    for e in events:
        if e["activity"] == "received":
            case_category[e["case_id"]] = "unknown"  # пока не классифицировано
        if e["activity"] == "classified":
            case_category[e["case_id"]] = e["category"]
        if e.get("action"):
            case_action[e["case_id"]] = e["action"]

    categories = Counter(case_category.values())
    actions = Counter(case_action.values())
    llm_failures = sum(1 for e in events if e["activity"] == "llm_failed")

    lines = [f"Отчёт «Ясеня». Обращений: {len(case_category)}", "", "По категориям:"]
    for code, name in CATEGORY_NAMES.items():
        if categories[code]:
            lines.append(f"  {name}: {categories[code]}")
    lines += ["", "Чем закончились:"]
    for action, count in actions.most_common():
        lines.append(f"  {action}: {count}")
    lines += ["", f"Передано человеку: {actions['передал человеку']}",
              f"Сбоев нейросети: {llm_failures}"]
    return "\n".join(lines)
