"""Run the independent answers in command_examples.json against the commands.

Another model wrote them from COMMANDS.md alone. A missing file fails. Each failure names
the story, the step, the field, what was expected and what came back. A calculator input
that a step names is in command_inputs beside the examples file. It matches when the
calculator gives the same result from it, whatever blank keys either input leaves out.
"""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from freebid.buildup import price as calculate
from freebid.codec import digest
from freebid.commands import COMMANDS, run

EXAMPLES = Path(__file__).with_name("command_examples.json")
# Fields with a check of their own. Every other field in expect must equal the reply's.
SPECIAL = {"digest_ref", "digest_same_as", "to_ask", "seal_question", "calculator_input_matches_file",
           "check_input_digest", "changes_count", "rates_ids", "rows", "lines", "shared_costs"}
# How many of the latest versions the trusted head does not know yet.
BEHIND = {"one_later_version": 1, "two_later_versions": 2}


class Story:
    """One story in its own folder. wrong collects (step, field, expected, actual)."""

    def __init__(self, story, root, beside):
        self.story, self.root, self.beside, self.wrong, self.digests = story, Path(root), beside, [], {}
        self.owner_file, self.book_file = self.root / "owner.json", self.root / "book.json"
        for name in ("jobs", "heads"):
            (self.root / name).mkdir()

    def play(self):
        for step in self.story["steps"]:
            self.step = step["step"]
            try:
                self.take(step)
            except Exception as exc:  # A crash in one step must not hide what the other steps find.
                self.wrong.append((self.step, "crash", "a reply", f"{type(exc).__name__}: {exc}"))
        return self.wrong

    def take(self, step):
        self.write_settings(step)
        undo = self.disturb(step)
        reply = run(step["agent"], step["command"], step["inputs"], self.owner_file,
                    lambda: datetime.fromisoformat(step["clock"]))
        undo()
        self.check(step["expect"], reply)

    def write_settings(self, step):
        state = step.get("owner_file_state")
        owner = dict(step.get("owner_override", self.story["owner"]))
        if state not in (None, "missing", "invalid_value"):
            raise ValueError(f"unknown owner_file_state {state}")
        if state != "invalid_value":
            owner.update(jobs=str(self.root / "jobs"), heads=str(self.root / "heads"))
            if owner.get("book") is not None:
                owner["book"] = str(self.book_file)
        self.owner_file.write_text(json.dumps(owner), "utf-8")
        if state == "missing":
            self.owner_file.unlink()
        book = step.get("book_override", self.story["book"])
        self.book_file.unlink() if self.book_file.exists() else None
        if book is not None:
            self.book_file.write_text(json.dumps(book), "utf-8")

    def disturb(self, step):
        """Damage the trusted head for one step. Return what puts it back.

        Only the head is touched, never a version. After the step the good head is put back,
        so nothing stays changed for the next step. A step that saved a head of its own, as a
        write after one_later_version does, keeps that new head.
        """
        setup = step.get("disk_setup")
        if setup is None:
            return lambda: None
        if setup != "corrupt_head" and setup not in BEHIND:
            raise ValueError(f"unknown disk_setup {setup}")
        job = step["inputs"]["job"]
        head = self.root / "heads" / (job + ".json")
        good, bad = head.read_bytes() if head.exists() else None, b"not a head"
        if setup in BEHIND:
            saved = [json.loads(path.read_bytes()) for path in sorted((self.root / "jobs" / job).glob("*.json"))]
            if len(saved) < BEHIND[setup]:
                raise ValueError(f"{setup} needs more versions than the job has")
            known, late = saved[:-BEHIND[setup]], saved[-BEHIND[setup]]
            # The head as a crash leaves it: the last version it knew, if any, and the digest it noted.
            bad = json.dumps(dict({key: known[-1][key] for key in ("version", "digest")} if known else {},
                                  next=late["digest"])).encode()
        self.place(head, bad)

        def undo():
            if (head.read_bytes() if head.exists() else None) == bad:
                self.place(head, good)
        return undo

    @staticmethod
    def place(head, data):
        if data is not None:
            head.write_bytes(data)
        elif head.exists():
            head.unlink()

    def same(self, field, expected, actual):
        # JSON text tells true from 1, which == does not.
        if json.dumps(expected, sort_keys=True) != json.dumps(actual, sort_keys=True):
            self.wrong.append((self.step, field, expected, actual))

    def check(self, expect, reply):
        absent = "(not in the reply)"
        for field in expect.keys() - SPECIAL:
            self.same(field, expect[field], reply.get(field, absent))
        if not expect["ok"]:
            self.same("detail is words", True, isinstance(reply.get("detail"), str) and bool(reply["detail"].strip()))
        if not reply["ok"]:
            for field in expect.keys() & SPECIAL:
                self.same(field, expect[field], absent)
            return
        if "digest_ref" in expect:
            self.digests[expect["digest_ref"]] = reply["digest"]
        if "digest_same_as" in expect:
            self.same("digest", self.digests[expect["digest_same_as"]], reply["digest"])
        for table in expect.keys() & {"lines", "shared_costs"}:
            self.table(table, expect[table], reply[table])
        if "rows" in expect:
            self.rows(expect["rows"], reply["rows"])
        if "to_ask" in expect:
            self.to_ask(expect["to_ask"], reply["to_ask"])
        if "seal_question" in expect:
            self.words("seal_question", expect["seal_question"], reply["seal_question"])
        if "calculator_input_matches_file" in expect:
            path = self.beside / expect["calculator_input_matches_file"]
            found = calculate(reply["calculator_input"])
            wanted = calculate(json.loads(path.read_text("utf-8"))) if path.is_file() else None
            if wanted is None:
                self.wrong.append((self.step, "calculator_input", f"the file {path.name}", "it is missing"))
            for key in (wanted or {}).keys() - {"state"}:  # The state is a digest of the input's own text.
                self.same("calculator_input." + key, wanted[key], found[key])
        if expect.get("check_input_digest"):
            self.same("input_digest", digest(reply["calculator_input"]), reply["input_digest"])
        if "changes_count" in expect:
            self.same("changes_count", expect["changes_count"], len(reply["changes"]))
        if "rates_ids" in expect:
            self.same("rates_ids", expect["rates_ids"], [row["id"] for row in reply["rates"]])

    def table(self, table, expected, actual):
        """A price has one object for each item. A compare has a list, which must be equal whole."""
        if isinstance(expected, list):
            self.same(table, expected, actual)
            return
        self.same(table + " names", sorted(expected), sorted(actual))
        for key in expected.keys() & actual.keys():
            for field, value in expected[key].items():
                self.same(f"{table}.{key}.{field}", value, actual[key].get(field, "(not in the reply)"))

    def rows(self, expected, actual):
        fields = {field for row in expected for field in row} - {"content", "content_must_include"}
        self.same("rows", [{field: row.get(field) for field in fields} for row in expected],
                  [{field: row.get(field) for field in fields} for row in actual])
        for wanted, row in zip(expected, actual):
            for key, value in wanted.get("content_must_include", {}).items():
                self.same(f"rows.{wanted['row']}.content.{key}", value, row["content"].get(key, "(not in the content)"))

    def to_ask(self, expected, actual):
        fields = ("row", "state", "dollars")
        self.same("to_ask", [{field: row[field] for field in fields} for row in expected],
                  [{field: row[field] for field in fields} for row in actual])
        for wanted, row in zip(expected, actual):
            self.words(f"to_ask.{wanted['row']}.question", dict(must_contain=wanted.get("question_must_contain", [])),
                       row["question"])

    def words(self, field, expected, actual):
        if expected is None or actual is None:
            self.same(field, expected, actual)
            return
        for word in expected.get("must_contain", []):
            if word not in actual:
                self.wrong.append((self.step, field, f"contains {word!r}", actual))
        for word in expected.get("must_not_contain", []):
            if word in actual:
                self.wrong.append((self.step, field, f"does not contain {word!r}", actual))


def failures(path):
    """Run every story in a file. Yield (story, step, field, expected, actual) for each thing that is wrong."""
    stories = json.loads(Path(path).read_text("utf-8"))
    if not stories or not all(story["steps"] for story in stories):
        raise ValueError("the examples file has an empty story or none at all")
    for story in stories:
        with tempfile.TemporaryDirectory() as root:
            for row in Story(story, root, Path(path).parent).play():
                yield (story["id"], *row)


class CommandExamples(unittest.TestCase):
    def test_every_story(self):
        self.assertTrue(EXAMPLES.is_file(), f"{EXAMPLES.name} is missing, so the commands are not checked")
        for story, step, field, expected, actual in failures(EXAMPLES):
            with self.subTest(story=story, step=step, field=field):
                self.fail(f"story {story}, step {step}, {field}\nexpected: {expected}\nactual:   {actual}")


class TheRunnerItself(unittest.TestCase):
    """A tiny file of our own, right and then wrong, so a quiet runner can't pass for a good one."""

    SOURCE = dict(id="note", page="1", kind="letter", revision="r1", text="An invented note.")

    def story(self):
        clock, agent = "2031-03-10T09:00:00-03:00", "estimator"
        conditions = dict(scope_revision="s1", paid=False, pricing_date="2031-03-10", closes_at=None, firm="Teapot Works",
                          place="hill", sector=None, days="5", hours_per_day="8", markup=None, conditions=[],
                          source=self.SOURCE)
        writes = [
            ("set_conditions", conditions, "conditions", "proposed"),
            ("add_quantity", dict(kind="form", item="1", words="Stack teapots", unit="ls", quantity="1", lump_sum=True,
                                  pay_basis=None, included=True, source=dict(id="note", page="2")), "item/1", None),
            ("propose_rate", dict(item="1", why="By count.", source=dict(id="note", page="3"), no_shared_cost="None.",
                                  parts=[dict(id="pots", kind="unit_cost", quantity="2", unit="each", sum="two", money=dict(
                                      new=dict(amount="50", unit="each", place="hill", date="2031-03-01",
                                               label="ASSUMPTION", includes=[], paid_use="yes", looked_for="teapot",
                                               why="Invented.", source=dict(id="note", page="3"))))]), "rate/1", "proposed")]
        steps = [dict(step=f"w{n}", clock=clock, agent=agent, command=command,
                      inputs=dict(inputs, job="teapots", base_version=n, request_id=f"r{n}"),
                      expect=dict(ok=True, command=command, job="teapots", version=n + 1, rows=[dict(row=row, state=state)]))
                 for n, (command, inputs, row, state) in enumerate(writes)]
        steps[2]["expect"].update(digest_ref="rate", warnings=[
            dict(reason="default_markup_used", rate="0.10"), dict(reason="mostly_typed", row="rate/1", part=None)])

        def read(step, command, expect, **more):
            inputs = dict(job="teapots", **more.pop("inputs", {}))
            return dict(step=step, clock=clock, agent=agent, command=command, inputs=inputs, expect=expect, **more)
        repeat = dict(steps[2], step="again", expect=dict(ok=True, version=3, repeated=True, digest_same_as="rate"))
        return dict(id="teapots", summary="One lump sum.", book=None, steps=[
            *steps, repeat,
            read("price", "price", dict(
                ok=True, version=3, sealed=False, seals=[], blocks_seal=["rows_not_answered"], seal_question=None,
                held=[], lines={"1": dict(status="priced", form=["110.00"] * 3)}, shared_costs={}, check_input_digest=True,
                calculator_input_matches_file="command_inputs/teapots.json", to_ask=[
                    dict(row="conditions", state="proposed", dollars="110.00", question_must_contain=["Teapot Works"]),
                    dict(row="rate/1", state="proposed", dollars="110.00", question_must_contain=["110.00", "50"])]),
                inputs=dict(with_input=True)),
            read("show", "show", dict(ok=True, changes_count=3, rates_ids=["rate/1/pots"], rows=[
                dict(row="conditions", state="proposed", content_must_include=dict(firm="Teapot Works")),
                dict(row="item/1", state=None), dict(row="rate/1", state="proposed")])),
            read("missing", "price", dict(ok=False, reason="no_owner_setting", version=None), owner_file_state="missing"),
            read("corrupt", "price", dict(ok=False, reason="head_mismatch", version=None), disk_setup="corrupt_head"),
            read("two", "price", dict(ok=False, reason="head_mismatch", version=None), disk_setup="two_later_versions"),
            read("crash", "price", dict(ok=True, version=3), disk_setup="one_later_version"),
            read("after", "price", dict(ok=True, version=3))],
            owner=dict(owner_name="Robin", zone="America/Halifax", jobs="x", heads="x", book=None,
                       agents=dict(estimator=dict(model="model-a"))))

    def found(self, story):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "command_examples.json"
            path.write_text(json.dumps([story]), "utf-8")
            (Path(folder) / "command_inputs").mkdir()
            item = dict(allocation_id="1", words="Stack teapots", pay_quantity="1", unit="lump sum", pay_basis=None,
                        included=True, price_basis="build_up", activity=dict(quantity="1", unit="lump sum"),
                        resources=[dict(id="pots", kind="unit_cost", quantity="2", rate="50")])
            (Path(folder) / "command_inputs/teapots.json").write_text(json.dumps(dict(
                id="teapots", paid=False, sources=[], items={"1": item}, optional_items={}, buyer_fixed={},
                shared_costs={}, takes_no_shared_cost={"1": "None."})), "utf-8")
            return list(failures(path))

    def test_a_right_story_passes(self):
        self.assertEqual(self.found(self.story()), [])

    def test_each_wrong_answer_is_named(self):
        for step, field, value, named in (
                (0, "version", 2, "version"), (1, "rows", [dict(row="item/1", state="proposed")], "rows"),
                (2, "warnings", [], "warnings"), (3, "ok", False, "ok"), (4, "held", [1], "held"),
                (4, "lines", {"1": dict(status="held")}, "lines.1.status"), (4, "lines", {}, "lines names"),
                (4, "to_ask", [], "to_ask"), (4, "seal_question", dict(must_contain=["x"]), "seal_question"),
                (5, "changes_count", 4, "changes_count"), (5, "rates_ids", [], "rates_ids"),
                (6, "reason", "sealed", "reason"), (9, "version", True, "version"),
                (4, "calculator_input_matches_file", "gone.json", "calculator_input"), (3, "digest_same_as", "no", "crash")):
            with self.subTest(step=step, field=field):
                story = self.story()
                story["steps"][step]["expect"][field] = value
                found = self.found(story)
                self.assertIn(("teapots", story["steps"][step]["step"], named), [row[:3] for row in found])

    def test_a_different_input_and_an_unknown_setup_fail(self):
        story = self.story()
        story["steps"][2]["inputs"]["parts"][0]["quantity"] = "3"
        self.assertIn(("teapots", "price", "calculator_input.lines"), [row[:3] for row in self.found(story)])
        story = self.story()
        story["steps"][7]["disk_setup"] = "corrupt head"
        self.assertEqual([row[:3] for row in self.found(story)], [("teapots", "corrupt", "crash")])

    def test_a_write_after_a_crash_keeps_its_own_head(self):
        story = self.story()
        late = dict(story["steps"][0]["inputs"], base_version=3, request_id="late", scope_revision="s2")
        story["steps"][9].update(command="set_conditions", inputs=late, expect=dict(ok=True, version=4))
        story["steps"][10]["expect"]["version"] = 4
        self.assertEqual(self.found(story), [])

    def test_a_missing_or_empty_file_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "command_examples.json"
            with self.assertRaises(FileNotFoundError):
                list(failures(path))
            path.write_text("[]")
            with self.assertRaises(ValueError):
                list(failures(path))

    def test_every_command_is_known(self):
        self.assertEqual(len(COMMANDS), 12)


if __name__ == "__main__":
    unittest.main()
