"""Автотесты хэш-цепочки журнала (F6). Запуск: python -m unittest -v"""

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["LLM_PROVIDER"] = "none"

import agent  # noqa: E402
import journal  # noqa: E402
import verify  # noqa: E402


class HashChainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "journal.jsonl"
        journal.JOURNAL_FILE = self.path
        bot = agent.Agent()
        for text in ["Android", "Как увеличить шрифт?", "Звонили из банка, просят код из смс", "Какая погода?"]:
            bot.handle("u1", text)

    def tearDown(self):
        self.tmp.cleanup()

    def lines(self):
        return self.path.read_text(encoding="utf-8").splitlines()

    def write(self, lines):
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_first_record_points_to_genesis(self):
        first = json.loads(self.lines()[0])
        self.assertEqual(first["prev_hash"], journal.GENESIS)

    def test_each_record_points_to_previous(self):
        records = [json.loads(line) for line in self.lines()]
        for previous, current in zip(records, records[1:]):
            self.assertEqual(current["prev_hash"], previous["hash"])

    def test_hash_is_sha256_hex(self):
        record = json.loads(self.lines()[0])
        self.assertEqual(len(record["hash"]), 64)
        int(record["hash"], 16)  # только шестнадцатеричные символы, иначе ошибка

    def test_clean_journal_passes(self):
        self.assertEqual(verify.verify(self.path), [])

    def test_changed_record_found(self):
        lines = self.lines()
        record = json.loads(lines[2])
        record["category"] = "how_to" if record["category"] != "how_to" else "off_topic"
        lines[2] = json.dumps(record, ensure_ascii=False)
        self.write(lines)
        problems = verify.verify(self.path)
        self.assertEqual(len(problems), 1)
        self.assertIn("строка 3", problems[0])

    def test_deleted_record_found(self):
        lines = self.lines()
        del lines[1]
        self.write(lines)
        problems = verify.verify(self.path)
        self.assertTrue(problems)
        self.assertIn("строка 2", problems[0])

    def test_swapped_records_found(self):
        lines = self.lines()
        lines[1], lines[2] = lines[2], lines[1]
        self.write(lines)
        self.assertTrue(verify.verify(self.path))

    def test_broken_json_found(self):
        lines = self.lines()
        lines[1] = lines[1][:20]
        self.write(lines)
        self.assertIn("не JSON", verify.verify(self.path)[0])

    def test_hash_does_not_depend_on_field_order(self):
        record = {"case_id": 1, "timestamp": "t", "activity": "a", "category": "c", "action": "", "entry_id": None}
        reordered = dict(reversed(list(record.items())))
        self.assertEqual(journal.compute_hash(record, journal.GENESIS),
                         journal.compute_hash(reordered, journal.GENESIS))

    def test_empty_journal_starts_from_genesis(self):
        self.write([])
        self.assertEqual(journal.get_last_hash(), journal.GENESIS)


if __name__ == "__main__":
    unittest.main()
