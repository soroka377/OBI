"""База знаний: загрузка knowledge.json и поиск подходящей записи.

Поиск простой и объяснимый: сообщение разбивается на слова, и для каждой
записи считается, сколько её ключевых слов нашлось в сообщении.
Ключевое слово — это начало слова: "громк" найдётся в "громкость" и "громко".
"""

import json
import re
from pathlib import Path

KNOWLEDGE_FILE = Path(__file__).parent / "knowledge.json"


def normalize(text):
    """Приводит текст к виду для поиска: маленькие буквы, ё → е, только буквы и цифры."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^\w\s-]", " ", text)  # убираем знаки препинания и эмодзи
    text = text.replace("-", " ")
    return " ".join(text.split())


def load_entries(path=KNOWLEDGE_FILE):
    """Читает базу знаний и возвращает список записей."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["entries"]


def keyword_found(keyword, words):
    """Есть ли ключевое слово в сообщении.

    keyword может состоять из нескольких слов ("не слыш"). Тогда они должны
    идти в сообщении подряд, и каждое слово сообщения должно начинаться
    с соответствующей части ключа.
    """
    parts = normalize(keyword).split()
    for start in range(len(words) - len(parts) + 1):
        if all(words[start + i].startswith(part) for i, part in enumerate(parts)):
            return True
    return False


def score_entry(entry, words):
    """Очки записи: 1 за каждое найденное слово-ключ, 2 — за ключ из нескольких слов."""
    score = 0
    for keyword in entry["keywords"]:
        if keyword_found(keyword, words):
            score += 2 if " " in keyword.strip() else 1
    return score


def search(text, entries):
    """Ищет записи для сообщения.

    Возвращает список пар (очки, запись), лучшие сначала. Записи без очков не попадают.
    """
    words = normalize(text).split()
    results = []
    for entry in entries:
        score = score_entry(entry, words)
        if score > 0:
            results.append((score, entry))
    results.sort(key=lambda pair: pair[0], reverse=True)
    return results


def find_by_id(entry_id, entries):
    """Возвращает запись по номеру или None."""
    for entry in entries:
        if entry["id"] == entry_id:
            return entry
    return None


def answer_text(entry, platform):
    """Текст ответа для телефона пользователя.

    platform — "android", "iphone" или None (неизвестно).
    Если у записи общий ответ — он подходит всем.
    """
    if "answer" in entry:
        return entry["answer"]
    if platform in ("android", "iphone"):
        return entry[platform]
    return None  # нужно сначала узнать, какой телефон


def needs_platform(entry):
    """True, если ответ зависит от телефона (Android или iPhone)."""
    return "answer" not in entry
