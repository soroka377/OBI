import json


def load(path="knowledge.json"):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find(text, entries):
    text = text.lower()
    for entry in entries:
        for word in entry["keywords"]:
            if word in text:
                return entry
    return None
