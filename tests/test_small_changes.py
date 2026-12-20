"""Run the independent answers in small_change_examples.json against the commands.

Another model wrote them from COMMANDS.md before the code existed. A missing file fails.
"""

import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from freebid import wording
from freebid.commands import run

CASES = json.loads(Path(__file__).with_name("small_change_examples.json").read_text("utf-8"))
PENDING = ".pending-"


class SmallChanges(unittest.TestCase):
    def test_every_case(self):
        self.assertEqual(len(CASES), 44)
        for case in CASES:
            with tempfile.TemporaryDirectory() as folder:
                self.play(case, Path(folder))

    def play(self, case, root):
        owner = dict(case["owner"])
        clock, book = owner.pop("clock"), owner["book"]
        left = owner.pop("heads_pending_files", {})
        late = owner.pop("heads_pending_after_version", {})
        for name in ("jobs", "heads"):
            (root / name).mkdir()
            owner[name] = str(root / name)
        if book is not None:
            (root / "book.json").write_text(book.get("raw") or json.dumps(book), "utf-8")
            owner["book"] = str(root / "book.json")
        for number, step in enumerate(case["steps"], 1):
            self.leave(root, left if number == 1 else {})
            (root / "owner.json").write_text(json.dumps(owner), "utf-8")
            reply = run(step["agent"], step["command"], step["inputs"], root / "owner.json",
                        lambda: datetime.fromisoformat(clock))
            for field, wanted in step["expect"].items():
                with self.subTest(case=case["name"], step=number, field=field):
                    self.check(field, wanted, reply, root)
            if reply["ok"]:
                self.leave(root, late.pop(str(reply.get("version")), {}))

    @staticmethod
    def leave(root, files):
        """Put in the heads folder what a save that was cut off leaves behind."""
        for name, words in files.items():
            (root / "heads" / name).write_text(words, "utf-8")

    def check(self, field, wanted, reply, root):
        changes = {str(row["version"]): row["change"] for row in reply.get("changes", []) if "change" in row}
        if field == "pending_files_remaining":
            return self.assertEqual(sorted(path.name for path in (root / "heads").glob(PENDING + "*")), wanted)
        if field == "to_ask_questions":
            asked = {row["row"]: row["question"] for row in reply["to_ask"]}
            for row, words in wanted.items():
                self.holds(words, asked[row])
            return None
        if field == "seal_question":
            return self.holds(wanted, reply[field])
        if field == "changes_dropped":
            return self.assertEqual({version: changes[version]["dropped"] for version in wanted}, wanted)
        if field == "changes_without_dropped_key":
            return self.assertFalse([version for version in wanted if "dropped" in changes[str(version)]])
        if field == "rates_union_unknown":
            found = {row["id"]: row["content"].get("union_unknown") for row in reply["rates"]}
            return self.assertEqual({key: found[key] for key in wanted}, wanted)
        if field == "totals":
            return self.assertEqual({key: reply[field][key] for key in wanted}, wanted)
        # JSON text tells true from 1, which == does not.
        return self.assertEqual(json.dumps(reply.get(field), sort_keys=True), json.dumps(wanted, sort_keys=True))

    def holds(self, words, question):
        for word in words.get("contains", []):
            self.assertIn(word, question)
        for word in words.get("must_not_contain", []):
            self.assertNotIn(word, question)


class PlainWords(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1] / "freebid"

    def test_every_warning_has_a_sentence(self):
        text = (self.ROOT / "view.py").read_text("utf-8") + (self.ROOT / "buildup.py").read_text("utf-8")
        found = set(re.findall(r'dict\(reason="(\w+)"', text))
        self.assertLessEqual({"same_cost_twice", "mostly_typed", "paid_on_our_quantity"}, found)
        self.assertEqual(found, set(wording._WARNINGS))

    def test_no_sentence_shows_a_code(self):
        holes = set(re.findall(r"{(\w+)}", "".join(wording._WARNINGS.values())))
        for reason in wording._WARNINGS:
            row = dict.fromkeys(holes - {"where"}, "1")
            said = wording.warning(dict(row, reason=reason, row="rate/7", part="crew"))
            self.assertNotRegex(said, r"_|{|None")

    def test_percent(self):
        self.assertEqual([wording.percent(value) for value in ("0.035", "0.10", "1", ["0.08", "0.1", "0.125"])],
                         ["3.5%", "10%", "100%", "8% / 10% / 12.5%"])

    def test_blank_calculator_fields_are_said(self):
        for part in ({}, {"terms": None, "grades": None}, {"terms": {}, "grades": [{"id": "a"}]}):
            for say in (wording.waiting, wording.delivered):
                self.assertIn("not given", say(part))
                self.assertNotRegex(say(part), r"_|None")


if __name__ == "__main__":
    unittest.main()
