"""The agent commands, on invented jobs. COMMANDS.md is the contract."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest import mock

from freebid import commands, mcp, wording
from freebid.buildup import price as calculate
from freebid.codec import canonical, digest
from freebid.commands import COMMANDS, run

ROOT = Path(__file__).resolve().parents[1]
NOON = "2031-03-10T12:00:00-03:00"
SOURCE = dict(id="plans", page="sheet 3", kind="drawing", revision="r1", text="Invented plans for a lantern-lit lane.")
PLANS = dict(id="plans", page="sheet 3")
BOOK = dict(
    rows={key: dict(item=item, kind="crew", place="valley", unit="h", source_text="Invented crew sheet",
                    date="2031-01-05", starts="2031-01-01", valid_until="2031-12-31", paid_use=rights, includes=[],
                    missing=[], amount=amount)
          for key, item, amount, rights in (("r1", "pipe-crew", "90", "yes"), ("r2", "old-crew", "70", "no"),
                                            ("r3", "odd-crew", "80", "unknown"))},
    places={"valley": None}, sectors={"civil": "clear"}, firms={"Marigold Works": {}, "Other Works": {}},
    must_state={"crew": []})
CONDITIONS = dict(scope_revision="s1", paid=True, pricing_date="2031-03-10", closes_at="2031-03-20T14:00:00-03:00",
                  firm="Marigold Works", place="valley", sector=None, days=["4", "5", "6"], hours_per_day="8",
                  markup="0.10", conditions=[dict(id="lane", statement="One lane stays open.")], source=SOURCE)


def new(amount, unit, looked_for="nothing-like-it", **more):
    return dict(new=dict(dict(amount=amount, unit=unit, place="valley", date="2031-03-01", label="ASSUMPTION",
                              includes=[], paid_use="yes", looked_for=looked_for, why="An invented rate.",
                              source=PLANS), **more))


def form(item, words, quantity, unit, lump_sum=False, pay_basis=None, **more):
    return dict(dict(kind="form", item=item, words=words, quantity=quantity, unit=unit, lump_sum=lump_sum,
                     pay_basis=pay_basis, included=True, source=PLANS), **more)


def lump(key, amount, **more):
    return dict(dict(id=key, kind="unit_cost", quantity="2", unit="each", sum="two", money=new(amount, "each")), **more)


SET_UP = dict(item="1", why="A share of the work.", source=PLANS,
              parts=[dict(id="setup", kind="share_of_cost", name="Set up", fraction="0.05", of=["2", "3"])])
PIPE = dict(item="2", why="By the crew's output.", source=PLANS, production_per_hour=["12", "10", "8"], parts=[
    dict(id="crew", kind="hourly", count="1", money=dict(book="pipe-crew")),
    dict(id="pipe", kind="material", waste_rate="0.03", money=new("40", "m", "blue-pipe"))])
TRAFFIC = dict(item="3", why="By days.", source=PLANS, days="job", parts=[
    dict(id="flaggers", kind="hourly", count="2", burden_rate="0", money=new("30", "h", "flagger")),
    dict(id="signs", kind="unit_cost", quantity="4", unit="each", sum="two at each end", money=dict(quote="signs"))])
HUT = dict(shared="site-hut", words="Site hut", why="One month.", source=PLANS, spread_over=["1", "2", "3"], parts=[
    dict(id="hut", kind="unit_cost", quantity="1", unit="month", sum="one month", money=new("300", "month", "site-hut"))])
OURS = dict(kind="ours", item="2", quantity="126", unit="m", sheet="3", sum="100 + 26", source=PLANS,
            difference_note="The form leaves out the bend.")
SIGNS = {"id": "signs", "from": "supplier", "name": "Sign Barn", "scope": "Signs", "status": "answered", "unit": "each",
         "range": "25", "given_on": "2031-03-05", "valid_until": "2031-04-30", "source": PLANS}
CLIENT = {"id": "ours", "from": "client", "name": "Marigold Works", "scope": "Their crew", "status": "answered",
          "unit": "h", "range": "85", "given_on": "2031-03-02", "valid_until": None, "source": PLANS,
          "given_for": "this_job", "answers_for": "pipe-crew"}
FACT = dict(id="one-lane", statement="One lane stays open all day", label="CLAIMED", source=PLANS)
ASKED = dict(words="Yes to those.", read_as="yes", said_on="2031-03-10", where="message 12")


class Desk(unittest.TestCase):
    """Two fresh folders, a book and an owner's file, with a clock the test sets."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("jobs", "heads"):
            (self.root / name).mkdir()
        self.owner = dict(owner_name="Robin", zone="America/Halifax", jobs=str(self.root / "jobs"),
                          heads=str(self.root / "heads"), book=str(self.root / "book.json"), agents=dict(
                              estimator=dict(model="model-a"), checker=dict(model="model-b"),
                              daily=dict(model="model-b", level="seal"), closer=dict(model="model-c", level="close"),
                              reader=dict(model="model-c", level="read")))
        self.clock, self.job, self.sent = NOON, "lantern-lane", 0
        self.write("book.json", BOOK)
        self.settings()

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value), "utf-8")

    def settings(self, **changes):
        self.owner.update(changes)
        self.write("owner.json", self.owner)

    def files(self):
        return {str(path): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}

    def version(self):
        return len(list((self.root / "jobs" / self.job).glob("*.json")))

    def call(self, agent, command, **inputs):
        given = dict(job=self.job, **inputs)
        if COMMANDS[command].writes:
            self.sent += 1
            given = dict(dict(base_version=self.version(), request_id=f"r{self.sent}"), **given)
        return run(agent, command, given, self.root / "owner.json", lambda: datetime.fromisoformat(self.clock))

    def ok(self, agent, command, **inputs):
        reply = self.call(agent, command, **inputs)
        self.assertTrue(reply["ok"], reply)
        return reply

    def no(self, reason, agent, command, **inputs):
        """The call is refused for this reason, in plain words, and every byte stays as it was."""
        before = self.files()
        reply = self.call(agent, command, **inputs)
        self.assertEqual((reply["ok"], reply.get("reason")), (False, reason), reply)
        self.assertTrue(reply["detail"].strip())
        self.assertEqual(self.files(), before)
        return reply

    def price(self, **inputs):
        return self.ok("reader", "price", **inputs)

    def held(self, **inputs):
        return {(row["row"], row["reason"]) for row in self.price(**inputs)["held"]}

    def start(self, *calls, **conditions):
        self.ok("estimator", "set_conditions", **dict(CONDITIONS, **conditions))
        for command, inputs in calls:
            self.ok("estimator", command, **inputs)

    def one_item(self, **conditions):
        """One lump sum with two parts and no shared cost, priced at 2 x 50."""
        self.start(("add_quantity", form("1", "Build a wall", "1", "ls", True)),
                   ("propose_rate", dict(item="1", why="By count.", source=PLANS, no_shared_cost="There is none.",
                                         parts=[lump("stone", "50")])), **conditions)

    def yes(self, *names, agent="daily", **more):
        return self.ok(agent, "save_answer", **dict(dict(ASKED, rows=list(names), asked_version=self.version()), **more))


WAIT = dict(id="wait", kind="waiting", paid_use="yes", events=["2", "3", "4"], minutes_each="45", terms_ref="plans",
            terms=dict(free_minutes="15", charge="started_block", block_minutes="15", rate_per_hour="120"))
STONE = dict(id="stone", kind="delivered", paid_use="yes", stone_per_t="12", selection_per_t="0", loading_per_t="3",
             transport_per_t_km="0.5", distance_km="10", source_ref="plans", distance_ref="plans",
             grades=[dict(id="g1", needed_t="52.5", loss_rate=["0.02", "0.03", "0.05"], premium_per_t="1",
                          premium_includes=[])])


def blanked(value):
    """Every copy of a value with one thing inside it blank, in each way that the calculator takes as a blank."""
    for blank in (None, "", "   "):
        for key in value if isinstance(value, dict) else range(len(value)):
            if key in ("id", "kind", "paid_use"):
                continue
            copy = deepcopy(value)
            copy[key] = blank
            yield copy
    for key in value if isinstance(value, dict) else range(len(value)):
        if isinstance(value[key], (dict, list)):
            for inner in blanked(value[key]):
                copy = deepcopy(value)
                copy[key] = inner
                yield copy


def mangled(value):
    """Every copy of a value with one thing inside it missing, or of a kind it should not be."""
    for key in value if isinstance(value, dict) else range(len(value)):
        if key in ("kind", "paid_use"):
            continue
        for bad in (None, "", "bad", 42, True, [], {}, {"a": 1}, [None], ["bad"], [{}], [None, "1", "2"]):
            copy = deepcopy(value)
            copy[key] = bad
            yield copy
        copy = deepcopy(value)
        del copy[key]
        yield copy
        if isinstance(value[key], (dict, list)):
            for inner in mangled(value[key]):
                copy = deepcopy(value)
                copy[key] = inner
                yield copy


class Questions(Desk):
    """Whatever is blank, refused or withdrawn, the price answers, and the owner is asked in plain words."""
    CODE = r"\bNone\b|[a-z]_[a-z]|[{}\[\]]|program_fault"

    def asked(self):
        found = {row["row"]: row["question"] for row in self.price()["to_ask"]}
        for question in found.values():
            self.assertNotRegex(question, self.CODE)
        return found

    def test_any_blank_in_a_waiting_or_delivered_part(self):
        tried = 0
        for number, part in enumerate([*blanked(WAIT), *blanked(STONE)]):
            self.job = f"blank-{number}"
            self.start(("add_quantity", form("1", "Haul stone", "1", "ls", True)))
            reply = self.call("estimator", "propose_rate", item="1", why="By the load.", source=PLANS, days="job",
                              no_shared_cost="There is none.", parts=[part])
            if reply["ok"]:
                tried += 1
                with self.subTest(part=part):
                    self.assertIn("not given", self.asked()["rate/1"])
            else:
                self.assertNotEqual(reply["reason"], "program_fault")
        self.assertGreater(tried, 60)

    def test_a_held_item_is_checked_like_one_in_use(self):
        """Whatever is wrong inside a part, it is refused at the save, so nothing later can trip on it."""
        row = dict(item="1", why="By the load.", source=PLANS, days="job", no_shared_cost="There is none.")
        shift = {"hours": "8", "round_up_to_shifts": "0.5"}
        sent = [dict(row, parts=[part]) for whole in (WAIT, STONE) for part in mangled(whole)]
        sent += [dict(row, parts=[WAIT], shift=bad) for bad in mangled(shift)]
        spaced = [dict(PLANS, kind="tender", id=key, revision=revision, text=f"The sheet {key}.")
                  for key, revision in ((" s1 ", "1"), ("s2", " 1 "))]
        sent += [dict(row, source=source, parts=[dict(part, **{ref: source["id"]})]) for source in spaced
                 for part, ref in ((WAIT, "terms_ref"), (STONE, "source_ref"), (STONE, "distance_ref"))]
        sent += [dict(row, parts=[dict(lump("stone", "50"), **bad)]) for bad in
                 (dict(id="-h1"), dict(zero_rate_reason="=free"), dict(quantity="0"))]
        answers = []
        for use in ("in_use", "left_out", "owner_said_no", "share_base_unknown"):
            self.job = use
            item = form("1", "Haul stone", "1", "ls", True)
            self.start(("add_quantity", item), ("add_quantity", form("2", "Lay pipe", "120", "m")),
                       ("propose_rate", dict(row, parts=[WAIT, STONE])))
            if use == "left_out":
                self.ok("estimator", "add_quantity", **dict(item, included=False, replace=True))
            if use == "owner_said_no":
                self.yes("conditions", words="No.", read_as="no")
            answers.append([])
            for inputs in sent:
                if use == "share_base_unknown":
                    share = dict(id="tools", kind="share_of_cost", name="Tools", of=["2"], fraction="0.02")
                    inputs = dict(inputs, parts=[*inputs["parts"], share])
                reply = self.call("estimator", "propose_rate", **inputs, replace=True)
                answers[-1].append((reply["ok"], reply.get("reason")))
                if reply["ok"]:
                    with self.subTest(use=use, inputs=inputs):
                        self.asked()
        for inputs, *found in zip(sent, *answers):
            with self.subTest(inputs=inputs):
                self.assertEqual(len(set(found)), 1, found)
                self.assertNotEqual(found[0][1], "program_fault")
        self.assertGreater(sum(not ok for ok, _ in answers[0]), 150)
        self.assertEqual([reason for _, reason in answers[0][-9:-3]], ["outer_space"] * 6)
        self.assertEqual([ok for ok, _ in answers[0][-3:-1]], [False] * 2)

    def test_a_share_of_another_line_saves_on_a_held_item(self):
        """A new share has no base yet. That is no fault, whatever holds the item."""
        share = dict(id="tools", kind="share_of_cost", name="Tools", of=["2"], fraction="0.02")
        row = dict(item="1", why="By the load.", source=PLANS, no_shared_cost="There is none.")
        for use in ("in_use", "left_out", "owner_said_no"):
            with self.subTest(use=use):
                self.job = use
                item = form("1", "Haul stone", "1", "ls", True)
                self.start(("add_quantity", item), ("add_quantity", form("2", "Lay pipe", "120", "m")),
                           ("propose_rate", dict(row, parts=[WAIT])))
                if use == "left_out":
                    self.ok("estimator", "add_quantity", **dict(item, included=False, replace=True))
                if use == "owner_said_no":
                    self.yes("conditions", words="No.", read_as="no")
                self.ok("estimator", "propose_rate", **row, parts=[WAIT, share], replace=True)

    def test_days_since_a_clients_price(self):
        """1 and 0 are numbers here, and not yes and no."""
        self.assertEqual([wording.figure(value) for value in (1, 0, True, False)], ["1", "0", "yes", "no"])
        for given_on, words in (("2031-03-10", "gave 0 days before"), ("2031-03-09", "gave 1 day before"),
                                ("2031-03-08", "gave 2 days before")):
            self.job = given_on
            quote = dict(CLIENT, unit="m", given_on=given_on, given_for="last_year", answers_for=None)
            pipe = dict(PIPE, parts=[dict(PIPE["parts"][1], money=dict(quote="ours"))], no_shared_cost="There is none.")
            self.start(("add_quantity", form("2", "Lay pipe", "120", "m")), ("add_quote", quote), ("propose_rate", pipe))
            self.assertIn(words, self.asked()["rate/2"])

    def test_the_dollar_sign_goes_on_a_figure(self):
        part = dict(STONE, stone_per_t=[None, "12", "15"])
        self.start(("add_quantity", form("1", "Haul stone", "1", "ls", True)),
                   ("propose_rate", dict(item="1", why="By the load.", source=PLANS, days="job",
                                         no_shared_cost="There is none.", parts=[part])))
        self.assertIn("stone not given / $12 / 15", self.asked()["rate/1"])

    def test_whole_parts_are_said_in_full(self):
        self.start(("add_quantity", form("1", "Haul stone", "1", "ls", True)),
                   ("propose_rate", dict(item="1", why="By the load.", source=PLANS, days="job",
                                         no_shared_cost="There is none.", parts=[WAIT, STONE])))
        question = self.asked()["rate/1"]
        for words in ("2 / 3 / 4 visits of 45 minutes each", "Free minutes: 15.", "Price an hour: $120",
                      "each started block of 15 minutes", "stone $12, sorting $0, loading $3",
                      "hauling each kilometre $0.5", "Distance: 10 km", "52.5 tonnes needed, 2% / 3% / 5% lost"):
            self.assertIn(words, question)
        self.assertNotIn("not given", question)

    def test_form_and_quote_gone_blank(self):
        pipe = dict(PIPE, parts=[dict(PIPE["parts"][1], money=dict(quote="signs"))], no_shared_cost="There is none.")
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")), ("add_quote", dict(SIGNS, unit="m")),
                   ("propose_rate", pipe), ("add_quantity", form("2", "Lay pipe", None, None, replace=True)),
                   ("add_quote", dict(SIGNS, unit="m", status="left_out", range=None, given_on=None, valid_until=None,
                                      replace=True)))
        question = self.asked()["rate/2"]
        for words in ("no quantity of work", "a price not given", "given on not given"):
            self.assertIn(words, question)
        self.ok("estimator", "add_quantity", **form("2", "Lay pipe", None, "m", replace=True))
        self.assertIn("an unknown number of m of work", self.asked()["rate/2"])
        self.ok("estimator", "add_quantity", **form("2", "Lay pipe", None, "m", replace=True, included=False))
        self.assertIn("an unknown number of m on the form, left out", self.asked()["item/2"])

    def test_notes_reach_a_left_out_buyers_sum(self):
        out = dict(kind="buyer_sum", item="B1", words="Signs", amount="500", included=False, source=PLANS)
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")), ("add_quantity", out),
                   ("add_fact", dict(FACT, id="n2", statement="Second word", owner_note=["B1"])),
                   ("add_fact", dict(FACT, id="n1", statement="First word", owner_note=["B1", "2"])))
        question = self.asked()["item/B1"]
        self.assertTrue(question.endswith("State: not seen by Robin. Before anyone asked, Robin said: First word "
                                          "Before anyone asked, Robin said: Second word"), question)

    def test_book_rate_says_that_payroll_is_in_it(self):
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")), ("propose_rate", PIPE))
        self.assertIn("no payroll burden added, as the book's cost already holds it", self.asked()["rate/2"])

    def test_tonnes_that_differ_are_decimal(self):
        self.start(("add_quantity", form("1", "Place stone", "50", "t")),
                   ("propose_rate", dict(item="1", why="By the load.", source=PLANS, parts=[STONE],
                                         production_per_hour="10", no_shared_cost="There is none.")))
        for name in ("conditions", "rate/1"):
            self.yes(name)
        self.assertIn("Item 1 needs 52.5 / 52.5 / 52.5 tonnes delivered, and the form pays for 50",
                      self.price()["seal_question"])

    def test_clean_up_leaves_links_and_folders(self):
        heads = self.root / "heads"
        (heads / ".pending-folder").mkdir()
        (self.root / "kept").write_text("kept", "utf-8")
        (heads / ".pending-link").symlink_to(self.root / "kept")
        (heads / ".pending-old").write_text("cut off", "utf-8")
        self.start()
        self.assertEqual(sorted(path.name for path in heads.glob(".pending-*")), [".pending-folder", ".pending-link"])


class WorkedJob(Desk):
    """The contract's job from empty to sealed, with its table of dollars."""

    def dollars(self, version, held, *forms, total=None):
        with self.subTest(version=version):
            reply = self.price(version=version)
            lines = {key: line["form"] and line["form"][1] for key, line in reply["lines"].items()}
            self.assertEqual(lines, dict(zip("123", forms)))
            self.assertEqual({row["row"]: row["reason"] for row in reply["held"]}, held)
            self.assertEqual(reply["totals"]["form_total"], total)
            seen, subtotal = reply["seen"], reply["totals"]["priced_subtotal"]
            cents = [int(seen[key]["form"].replace(".", "")) for key in ("accepted", "not_seen")]
            self.assertEqual(sum(cents), int((subtotal or ["0"] * 3)[1].replace(".", "")))
            self.assertNotIn("final", reply["totals"])
            return reply

    def test_empty_to_sealed(self):
        typed = dict(reason="mostly_typed", row="rate/3", part=None)
        self.ok("estimator", "set_conditions", **CONDITIONS)
        self.assertEqual(self.no("empty_schedule", "reader", "price")["version"], 1)
        steps = [("estimator", "add_quantity", form("1", "Set up", "1", "ls", True)),
                 ("estimator", "add_quantity", form("2", "Lay pipe", "120", "m", pay_basis="remeasured")),
                 ("estimator", "add_quantity", form("3", "Keep traffic moving", "1", "ls", True)),
                 ("estimator", "add_quantity", OURS), ("estimator", "add_fact", FACT),
                 ("checker", "add_fact", dict(agrees_with="fact/one-lane")), ("estimator", "add_quote", SIGNS),
                 ("estimator", "propose_match", dict(item="3", standard_item="traffic_control", why="The same.",
                                                     source=PLANS)),
                 ("estimator", "propose_rate", PIPE), ("estimator", "propose_rate", TRAFFIC),
                 ("estimator", "propose_rate", SET_UP), ("estimator", "propose_rate", HUT)]
        for version, (agent, command, inputs) in enumerate(steps, 2):
            reply = self.ok(agent, command, **inputs)
            self.assertEqual(reply["version"], version)
            self.assertIn(dict(reason="rate_rights_not_checked"), reply["warnings"])
            self.assertEqual(typed in reply["warnings"], version >= 11)
        fact = next(r for r in self.ok("reader", "show")["rows"] if r["row"] == "fact/one-lane")
        self.assertEqual((fact["state"], fact["content"]["label"], fact["content"]["checker"]),
                         (None, "VERIFIED", "checker"))
        self.ok("checker", "propose_rate", agrees_with="shared/site-hut")
        rows = ["conditions", "quantity/2", "match/3", "rate/1", "rate/2", "shared/site-hut"]
        asked = self.price()["to_ask"]
        self.assertEqual([(row["row"], row["dollars"]) for row in asked], [
            ("conditions", "10181.32"), ("quantity/2", "6841.20"), ("rate/2", "6841.20"), ("match/3", "2839.03"),
            ("rate/3", "2839.03"), ("rate/1", "501.09"), ("shared/site-hut", "300.00")])
        self.assertEqual(asked[-1]["state"], "agreed")
        for word in ("rate/2", "Lay pipe", "6841.20", "pipe-crew", "90", "40", "3% waste", "not seen by Robin"):
            self.assertIn(word, asked[2]["question"])
        self.ok("daily", "save_answer", **dict(ASKED, rows=rows, asked_version=14))
        reply = self.ok("daily", "save_answer", **dict(ASKED, rows=["rate/3"], asked_version=14, read_as="no",
                                                       words="No, three flaggers."))
        self.assertEqual(reply["rows"], [dict(row="answer/answer-2", state=None)])
        three = deepcopy(TRAFFIC)
        three["parts"][0]["count"] = "3"
        self.ok("estimator", "propose_rate", **dict(three, replace=True, source=dict(id="answer-2", page="message 12")))
        changed = self.ok("reader", "compare", from_version=14, to_version=17)
        self.assertEqual([(row["row"], row["difference"]) for row in changed["lines"]],
                         [("rate/3", "1346.97"), ("rate/1", "66.00"), ("rate/2", "-26.40")])
        self.assertEqual([(row["row"], row["change"], row["by"]) for row in changed["rows"]],
                         [("answer/answer-1", "added", "daily"), ("answer/answer-2", "added", "daily"),
                          ("rate/3", "changed", "estimator")])
        whole = dict(item="1", why="A guess.", source=PLANS, replace=True, parts=[lump("all", "900", quantity="1")])
        self.no("lump_sum_needs_parts", "estimator", "propose_rate", **whole)
        self.yes("rate/3", asked_version=17)
        self.no("no_seal_answer", "daily", "seal")
        question = self.price()["seal_question"]
        for word in ("lantern-lane", "Marigold Works", "s1", "2031-03-10", "2031-03-20T14:00:00-03:00", "11567.89"):
            self.assertIn(word, question)
        self.yes("seal", asked_version=18)
        self.assertEqual(self.price()["seal_question"], question)
        self.assertEqual(self.ok("daily", "seal")["rows"], [dict(row="seal", state=None)])
        self.no("sealed", "daily", "save_answer", **dict(ASKED, rows=[], asked_version=20))

        none, no_rate, no_list = (None,) * 3, "no_rate_yet", "item_on_no_target_list"
        for version in range(2, 10):
            count = min(version - 1, 3)
            self.dollars(version, {f"rate/{n + 1}": no_rate for n in range(count)}, *none[:count])
        self.dollars(10, {"rate/1": no_rate, "rate/2": no_list, "rate/3": no_rate}, *none)
        self.dollars(11, {"rate/1": no_rate, "rate/2": no_list, "rate/3": no_list}, *none)
        self.dollars(12, {f"rate/{n}": no_list for n in "123"}, *none)
        for version in (13, 14, 15):
            reply = self.dollars(version, {}, "501.09", "6841.20", "2839.03",
                                 total=["9418.15", "10181.32", "11047.97"])
            self.assertEqual(reply["seen"]["accepted"]["lines"], 1 if version == 15 else 0)
        said_no = "owner_said_no"
        self.dollars(16, {"rate/1": said_no, "rate/3": said_no, "shared/site-hut": "allocation_base_unknown"}, *none)
        for version in (17, 18, 19, 20):
            reply = self.dollars(version, {}, "567.09", "6814.80", "4186.00",
                                 total=["10527.84", "11567.89", "12713.05"])
            self.assertEqual(reply["seen"]["accepted"]["lines"], 1 if version == 17 else 3)
            self.assertEqual(reply["sealed"], version == 20)

        sealed = self.price(with_input=True)
        self.assertEqual(sealed["input_digest"], digest(sealed["calculator_input"]))
        again = calculate(sealed["calculator_input"])
        self.assertEqual((again["lines"], again["totals"]["form_total"]), (sealed["lines"], sealed["totals"]["form_total"]))
        self.assertEqual([(s["number"], s["version"]) for s in sealed["seals"]], [(1, 20)])
        self.assertEqual({row["unit"] for row in sealed["buyer_form"]["rows"]}, {"ls", "m"})


class SharedChecks(Desk):
    """The common refusals, in the contract's order."""

    def raw(self, agent, command, inputs, owner="owner.json"):
        before = self.files()
        reply = run(agent, command, inputs, self.root / owner, lambda: datetime.fromisoformat(self.clock))
        self.assertEqual(self.files(), before)
        self.assertTrue(reply["detail"].strip())
        return reply["reason"]

    def test_owner_file(self):
        self.assertEqual(self.raw("who", "what", {}, "gone.json"), "no_owner_setting")
        good = dict(self.owner)
        for change in (dict(small_line=0), dict(small_line="-1"), dict(zone="Nowhere/Land"), dict(own_answers="maybe"),
                       dict(seal_with_unseen="all"), dict(agents=dict(a=dict(model="m", level="boss"))),
                       dict(heads=good["jobs"]), dict(jobs="/no/such/folder"), dict(own_answer="allow"),
                       dict(reopen=dict(job=["1"])), dict(owner_name=" "), dict(book=7), dict(agents=[])):
            with self.subTest(change=change):
                self.write("owner.json", dict(good, **change))
                self.assertEqual(self.raw("who", "what", {}), "bad_owner_setting")
        (self.root / "owner.json").write_text("{")
        self.assertEqual(self.raw("who", "what", {}), "bad_owner_setting")
        self.settings()
        self.assertEqual(self.raw("who", "what", {}), "unknown_agent")
        self.assertEqual(self.raw("reader", "what", {}), "unknown_command")

    def test_first_problem_in_order(self):
        good = dict(CONDITIONS, job="lane", base_version=0, request_id="r")
        steps = [("total", "9", "unknown_field"), ("firm", None, "missing_field"), ("paid", "yes", "bad_value"),
                 ("place", " ", "missing_text"), ("job", "a/b", "bad_id")]
        inputs = dict(good)
        for key, value, _ in steps:
            inputs[key] = value
        del inputs["firm"]
        for key, _, reason in steps:
            self.assertEqual(self.raw("reader", "set_conditions", inputs), reason)
            inputs.pop(key, None)
            if key in good:
                inputs[key] = good[key]
        self.assertEqual(self.raw("reader", "set_conditions", inputs), "not_allowed")
        for value in (None, [], "x", 3):
            self.assertEqual(self.raw("reader", "price", value), "bad_value")

    def test_the_version_is_known_once_the_job_is_read(self):
        self.no("missing_amount", "estimator", "set_conditions", **dict(CONDITIONS, days=None))
        self.assertIsNone(self.no("invalid_decimal", "estimator", "set_conditions", **dict(CONDITIONS, days="x"))["version"])
        self.start()
        sent = dict(FACT, request_id="same")
        self.ok("estimator", "add_fact", **sent)
        for reason, agent, inputs, version in (
                ("unknown_agent", "who", FACT, None), ("unknown_field", "estimator", dict(FACT, total="9"), None),
                ("bad_id", "estimator", dict(FACT, id="a/b"), None), ("not_allowed", "reader", FACT, None),
                ("request_id_used", "estimator", dict(sent, statement="Another"), 2),
                ("version_moved", "estimator", dict(FACT, base_version=1), 2), ("row_exists", "estimator", FACT, 2)):
            with self.subTest(reason=reason):
                self.assertEqual(self.no(reason, agent, "add_fact", **inputs)["version"], version)

    def test_figures_in_order(self):
        wrong = [("missing_amount", dict(days=None)), ("missing_amount", dict(days=["1", "", "2"])),
                 ("invalid_decimal", dict(days="1e3")), ("nonpositive_quantity", dict(hours_per_day="0")),
                 ("negative_charge", dict(days="-1")), ("not_a_fraction", dict(markup="10")),
                 ("range_shape", dict(days=["1", "2"])), ("range_inverted", dict(days=["3", "2", "1"])),
                 ("date_format", dict(pricing_date="2031-02-30")), ("date_format", dict(closes_at="2031-03-20T14:00:00Z"))]
        for reason, change in wrong:
            with self.subTest(change=change):
                self.no(reason, "estimator", "set_conditions", **dict(CONDITIONS, **change))
        self.no("bad_value", "estimator", "set_conditions", **dict(CONDITIONS, days=4.5))
        self.no("bad_value", "estimator", "set_conditions", **dict(CONDITIONS, closes_at="\ud800"))
        self.no("no_such_job", "estimator", "set_conditions", **dict(CONDITIONS, days=None, base_version=3))

    def test_sources(self):
        self.no("missing_field", "estimator", "set_conditions", **dict(CONDITIONS, source=PLANS))
        for made in ("book-0123456789ab", "answer-1"):
            self.no("bad_id", "estimator", "set_conditions", **dict(CONDITIONS, source=dict(SOURCE, id=made)))
        self.start()
        for change in (dict(revision="r2"), dict(kind="letter"), dict(text="Other words."), dict(sha256="0" * 64)):
            self.no("source_id_used", "estimator", "add_fact", **dict(FACT, source=dict(PLANS, **change)))
        self.ok("estimator", "add_fact", **dict(FACT, source=SOURCE))

    def test_rows_that_are_there_or_not(self):
        self.start()
        self.no("unknown_row", "estimator", "add_fact", **dict(FACT, replace=True))
        self.ok("estimator", "add_fact", **FACT)
        self.no("row_exists", "estimator", "add_fact", **FACT)
        self.no("nothing_changed", "estimator", "add_fact", **dict(FACT, replace=True))
        self.no("nothing_changed", "estimator", "set_conditions", **CONDITIONS)
        self.no("needs_second_reader", "estimator", "add_fact", **dict(FACT, replace=True, label="VERIFIED"))
        self.no("same_model", "estimator", "add_fact", agrees_with="fact/one-lane")
        self.no("unknown_row", "checker", "add_fact", agrees_with="conditions")
        self.no("unknown_field", "checker", "add_fact", agrees_with="fact/one-lane", id="one-lane")
        self.no("unknown_field", "estimator", "add_fact", **dict(FACT, id="b", basis_label="CLAIMED"))
        self.ok("estimator", "add_fact", **dict(FACT, id="b", label="PLACEHOLDER", basis_label="CLAIMED"))

    def test_repeats_and_moved_versions(self):
        self.start()
        sent = dict(FACT, request_id="same", base_version=1)
        first = self.ok("estimator", "add_fact", **sent)
        self.ok("checker", "add_fact", **dict(FACT, id="two", request_id="same"))
        before = self.files()
        self.assertEqual(self.ok("estimator", "add_fact", **sent), dict(first, repeated=True))
        self.assertEqual(self.files(), before)
        self.no("request_id_used", "estimator", "add_fact", **dict(sent, statement="Another"))
        self.assertEqual(self.no("version_moved", "estimator", "add_fact", **dict(FACT, id="three", base_version=1))[
            "changed_rows"], ["fact/one-lane", "fact/two"])
        self.assertEqual(self.no("version_moved", "estimator", "add_fact", **dict(FACT, id="three", base_version=9))[
            "changed_rows"], [])

    def test_every_write_keeps_who_and_when(self):
        self.start()
        change = self.ok("reader", "show")["changes"][0]["change"]
        self.assertEqual((change["agent"], change["model"], change["level"], change["at"], change["rows"]),
                         ("estimator", "model-a", "propose", NOON,
                          ["conditions"]))


class Rows(Desk):
    def test_quantities(self):
        self.start()
        self.no("lump_sum_not_marked", "estimator", "add_quantity", **form("1", "Wall", "1", "L.S."))
        self.no("lump_sum_quantity_must_be_one", "estimator", "add_quantity", **form("1", "Wall", "2", "each", True))
        self.no("fractional_cent", "estimator", "add_quantity", kind="buyer_sum", item="S", words="Survey",
                amount="1.005", included=True, source=PLANS)
        self.no("unknown_item", "estimator", "add_quantity", **OURS)
        self.ok("estimator", "add_quantity", kind="buyer_sum", item="S", words="Survey", amount="500", included=True,
                source=PLANS)
        self.no("item_kind_changed", "estimator", "add_quantity", **form("S", "Survey", "1", "each", replace=True))
        self.no("empty_schedule", "reader", "price")
        self.ok("estimator", "add_quantity", **form("2", "Lay pipe", "120", "m", pay_basis="remeasured"))
        self.no("missing_text", "estimator", "add_quantity", **{k: v for k, v in OURS.items() if k != "difference_note"})
        self.no("unknown_row", "checker", "add_quantity", agrees_with="item/2")
        self.assertEqual(self.ok("checker", "add_quantity", agrees_with="item/S")["rows"],
                         [dict(row="item/S", state="agreed")])
        self.ok("estimator", "add_quantity", **OURS)
        self.assertEqual(self.ok("estimator", "add_quantity", kind="ours", item="2", replace=True, dropped="Wrong sheet")[
            "rows"], [dict(row="quantity/2", state=None)])
        self.no("unknown_row", "estimator", "add_quantity", kind="ours", item="2", replace=True, dropped="Again")

    def test_left_out(self):
        self.one_item()
        self.ok("estimator", "add_quantity", kind="buyer_sum", item="S", words="Survey", amount="500", included=False,
                source=PLANS)
        reply = self.ok("estimator", "add_quantity", **form("2", "Paint", "10", "m2", included=False))
        self.assertEqual(reply["rows"], [dict(row="item/2", state="proposed")])
        reply = self.price()
        self.assertEqual(set(reply["excluded"]), {"2", "S"})
        self.assertEqual(reply["excluded"]["2"], reply["excluded"]["S"])
        self.assertEqual([(row["row"], row["dollars"]) for row in reply["to_ask"]],
                         [("conditions", "110.00"), ("rate/1", "110.00"), ("item/2", None), ("item/S", None)])
        self.assertIn("Paint", self.price(version=self.version())["to_ask"][2]["question"])
        # A left-out item's own rows don't count, but the item itself does.
        self.ok("estimator", "add_quantity", **form("1", "Build a wall", "1", "ls", True, included=False, replace=True))
        self.assertNotIn("rate/1", [row["row"] for row in self.price()["to_ask"]])
        self.assertEqual(self.price()["held"], [dict(row="conditions", part=None, reason="nothing_included")])

    def test_match(self):
        self.one_item()
        match = dict(item="1", standard_item="mobilization", why="The same.", source=PLANS)
        self.no("unknown_item", "estimator", "propose_match", **dict(match, item="9"))
        self.no("unknown_standard_item", "estimator", "propose_match", **dict(match, standard_item="teleport"))
        self.no("unit_mismatch", "estimator", "propose_match", **dict(match, standard_item="pipe"))
        self.ok("estimator", "propose_match", **match)
        self.assertEqual(self.held(), {("rate/1", "stale_basis")})
        self.ok("estimator", "propose_match", item="1", replace=True, dropped="Not the same")
        self.assertEqual(self.held(), set())

    def test_show_one_item(self):
        self.start(("add_quantity", form("3", "Traffic", "1", "ls", True)), ("add_quantity", form("4", "Dig", "5", "m3")),
                   ("add_quote", SIGNS), ("propose_rate", TRAFFIC))
        reply = self.ok("reader", "show", item="3")
        self.assertEqual([row["row"] for row in reply["rows"]], ["conditions", "item/3", "quote/signs", "rate/3"])
        self.assertEqual([row["id"] for row in reply["rates"]], ["rate/3/flaggers"])
        self.no("unknown_item", "reader", "show", item="9")
        self.no("unknown_version", "reader", "show", version=99)


class Rates(Desk):
    """What propose_rate refuses, and what price withholds."""

    def refuse(self, reason, **inputs):
        self.no(reason, "estimator", "propose_rate", **inputs)

    def test_refusals(self):
        self.start(("add_quantity", form("1", "Set up", "1", "ls", True)),
                   ("add_quantity", form("2", "Lay pipe", "120", "m")),
                   ("add_quantity", form("3", "Traffic", "1", "ls", True)),
                   ("add_quantity", form("4", "Dig", None, "m3")), ("add_quote", SIGNS))
        one = dict(item="1", why="By count.", source=PLANS, parts=[lump("a", "5")])
        crew, pipe = PIPE["parts"]
        for reason, inputs in (
                ("unknown_item", dict(one, item="9")), ("unknown_item", dict(HUT, spread_over=["1", "9"])),
                ("item_not_complete", dict(one, item="4")), ("lump_sum_needs_parts", dict(one, parts=[])),
                ("lump_sum_needs_parts", dict(one, parts=[lump("a", "5", quantity=["1", "1.0", "1"])])),
                ("typed_total", dict(one, parts=[lump("a", "5", unit="lump", money=new("5", "lump"))])),
                ("typed_total", dict(HUT, spread_over=["1"], parts=[lump("a", "5", money=new("5", "Sum"))])),
                ("days_only_on_lump_sum", dict(PIPE, days="2", production_per_hour="4")),
                ("two_kinds_of_hours", dict(TRAFFIC, production_per_hour="4")),
                ("material_needs_work_quantity", dict(TRAFFIC, parts=[pipe])),
                ("share_of_share", dict(SET_UP, parts=[dict(SET_UP["parts"][0], of=["1"])])),
                ("book_item_not_in_book", dict(PIPE, parts=[dict(crew, money=dict(book="ghost"))])),
                ("book_has_rate", dict(PIPE, parts=[dict(crew, burden_rate="0", money=new("95", "h", "pipe-crew"))])),
                ("not_cleared_for_paid_use", dict(PIPE, parts=[dict(crew, money=dict(book="old-crew"))])),
                ("quote_not_usable", dict(one, parts=[lump("a", "5", money=dict(quote="ghost"))])),
                ("unit_mismatch", dict(one, parts=[lump("a", "5", unit="m", money=dict(quote="signs"))])),
                ("unit_mismatch", dict(PIPE, parts=[dict(pipe, money=new("40", "m2"))])),
                ("bad_value", dict(HUT, parts=[pipe])), ("bad_value", dict(HUT, spread_over=[])),
                ("unknown_field", dict(one, total="5")), ("unknown_field", dict(one, parts=[lump("a", "5", total="5")])),
                ("unknown_field", dict(PIPE, parts=[dict(crew, burden_rate="0.2")])),
                ("unknown_field", dict(one, parts=[dict(id="w", kind="waiting", paid_use="yes", zero_rate_reviewed=True)])),
                ("missing_source", dict(one, parts=[dict(
                    id="w", kind="waiting", paid_use="yes", events="2", minutes_each="30", terms_ref="ghost",
                    terms=dict(free_minutes="0", charge="exact_minutes", block_minutes=None, rate_per_hour="60"))]))):
            with self.subTest(reason=reason, inputs=inputs):
                self.refuse(reason, **inputs)
        self.settings(book=None)
        self.refuse("no_book", **PIPE)
        self.settings(book=str(self.root / "gone.json"))
        self.refuse("book_faulty", **PIPE)

    def test_fields_of_another_kind(self):
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")))
        waits = dict(id="w", kind="waiting", paid_use="yes", events="2", minutes_each="30", terms_ref="plans", terms=dict(
            free_minutes="10", charge="exact_minutes", block_minutes=None, rate_per_hour="90"))
        given = dict(item="2", why="Waiting.", source=PLANS, no_shared_cost="None.")
        for kind in ("waiting", "delivered"):
            for extra in (dict(money=None), dict(money=dict(new=0)), dict(of=123), dict(total="9"),
                          dict(zero_rate_reviewed=True)):
                with self.subTest(kind=kind, extra=extra):
                    self.no("unknown_field", "estimator", "propose_rate", **given, parts=[dict(waits, kind=kind, **extra)])
        self.no("unknown_field", "estimator", "propose_rate", **given, parts=[dict(waits, sensitivity_km=["1"])])
        for value in (None, 0, True, "x", [], {}, [0], [{}], {"a": 1}, dict(charge=[])):
            for field in ("events", "terms", "terms_ref"):
                with self.subTest(field=field, value=value):
                    reply = self.call("estimator", "propose_rate", **given, parts=[dict(waits, **{field: value})],
                                      base_version=2)
                    self.assertNotEqual(reply.get("reason"), "program_fault")
                    if reply["ok"]:  # A blank is held, not refused.
                        self.job += "x"
                        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")))
        self.ok("estimator", "propose_rate", **given, parts=[waits])

    def test_share_of_share_either_way(self):
        self.start(*(("add_quantity", form(n, "Work", "1", "ls", True)) for n in "123"), ("propose_rate", SET_UP))
        self.refuse("share_of_share", item="2", why="A share.", source=PLANS,
                    parts=[dict(id="s", kind="share_of_cost", name="More", fraction="0.1", of=["3"])])

    def test_long_book_rate_and_unpaid_job(self):
        rows = deepcopy(BOOK["rows"])
        rows["p"] = dict(rows["r1"], item="dues", kind="payroll", percent="0.1234567", of=["base"])
        del rows["p"]["amount"]
        rows["w"] = dict(rows["r1"], item="hand", kind="wage", trade="hand", wage_set="nonunion", sectors=["civil"],
                         amount="33.3333333", parts=dict(base="33.3333333"), missing=["dues"])
        self.write("book.json", dict(BOOK, rows=rows, must_state=dict(crew=[], payroll=[], wage=["dues"])))
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")), paid=False, sector="civil")
        crew = PIPE["parts"][0]
        self.refuse("rate_too_long", **dict(PIPE, parts=[dict(crew, money=dict(book="hand"))]))
        self.ok("estimator", "propose_rate", **dict(PIPE, parts=[dict(crew, money=dict(book="old-crew"))]))
        self.assertNotIn("rate_rights_unknown", [row["reason"] for row in self.price()["warnings"]])
        self.ok("estimator", "set_conditions", **dict(CONDITIONS, sector="civil"))
        self.assertEqual(self.price()["held"], [dict(row="rate/2", part="crew", reason="not_cleared_for_paid_use")])
        self.ok("estimator", "set_conditions", **dict(CONDITIONS, paid=False))
        self.assertEqual(self.held(), {("rate/2", "conditions_changed")})

    def test_held_reasons(self):
        self.start(("add_quantity", form("1", "Set up", "1", "ls", True)), ("add_quantity", form("2", "Lay pipe", "120", "m")),
                   ("add_quantity", form("3", "Traffic", "1", "ls", True)), ("add_quote", SIGNS),
                   ("propose_rate", PIPE), ("propose_rate", TRAFFIC), ("propose_rate", SET_UP), ("propose_rate", HUT))
        self.assertEqual(self.held(), set())
        self.ok("estimator", "add_quote", **dict(SIGNS, status="left_out", replace=True))
        self.assertEqual(self.held(), {("rate/3", "quote_not_usable"), ("rate/1", "share_base_unknown"),
                                       ("shared/site-hut", "allocation_base_unknown")})
        self.ok("estimator", "add_quote", **dict(SIGNS, replace=True))
        self.ok("estimator", "add_quantity", **form("2", "Lay pipe", "130", "m", replace=True))
        self.assertEqual(self.held(), {("rate/2", "stale_basis"), ("rate/1", "share_base_unknown"),
                                       ("shared/site-hut", "allocation_base_unknown")})
        self.ok("estimator", "propose_rate", **dict(PIPE, replace=True))
        self.ok("estimator", "add_quantity", **form("4", "Paint", "10", "m2"))
        self.assertIn(("shared/site-hut", "target_list_not_checked"), self.held())
        self.ok("estimator", "propose_rate", **dict(HUT, replace=True))
        self.assertNotIn(("shared/site-hut", "target_list_not_checked"), self.held())
        self.assertEqual(self.ok("estimator", "propose_rate", shared="site-hut", replace=True, dropped="No hut")["rows"],
                         [dict(row="shared/site-hut", state="proposed")])
        dropped = self.price()["to_ask"][-1]
        self.assertEqual((dropped["row"], dropped["dollars"]), ("shared/site-hut", None))
        self.assertIn("No hut", dropped["question"])

    def test_an_amount_longer_than_a_typed_figure_may_be(self):
        self.one_item(markup="0")
        self.ok("estimator", "propose_rate", item="1", why="By count.", source=PLANS, replace=True,
                no_shared_cost="There is none.", parts=[lump("stone", "999999999999999")])
        reply = self.price()
        self.assertEqual(reply["totals"]["form_total"][1], "1999999999999998.00")
        self.assertEqual(reply["seen"]["not_seen"]["form"], "1999999999999998.00")

    def test_zero_rate_waits_for_the_owner(self):
        self.one_item()
        free = dict(item="1", why="By count.", source=PLANS, no_shared_cost="There is none.", replace=True,
                    parts=[lump("stone", "50"), lump("gift", "0", zero_rate_reason="The client gives it.")])
        self.ok("estimator", "propose_rate", **free)
        self.assertEqual(self.price()["held"], [dict(row="rate/1", part="gift", reason="zero_rate_not_reviewed")])
        self.yes("rate/1")
        self.assertEqual(self.held(), set())

    def test_rights(self):
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")), ("propose_rate", dict(
            PIPE, no_shared_cost="None.", parts=[dict(PIPE["parts"][0], money=dict(book="odd-crew"))])))
        reply = self.price()
        self.assertIn(dict(reason="rate_rights_unknown", row="rate/2", part="crew"), reply["warnings"])
        self.assertEqual(reply["blocks_seal"], ["rate_rights_unknown", "rows_not_answered"])
        self.assertIsNone(reply["seal_question"])
        self.no("rate_rights_unknown", "closer", "seal")


class ClientPrices(Desk):
    def setUp(self):
        super().setUp()
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")),
                   ("propose_rate", dict(PIPE, no_shared_cost="None.")))

    def use(self):
        return dict(PIPE, no_shared_cost="None.", replace=True, parts=[
            dict(PIPE["parts"][0], burden_rate="0", money=dict(quote="ours")), PIPE["parts"][1]])

    def test_the_clients_price_wins(self):
        self.no("typed_total", "estimator", "add_quote", **dict(CLIENT, unit="lump sum"))
        self.no("missing_expiry", "estimator", "add_quote", **dict(SIGNS, valid_until=None))
        self.no("missing_field", "estimator", "add_quote", **{k: v for k, v in CLIENT.items() if k != "given_for"})
        self.no("unknown_field", "estimator", "add_quote", **dict(SIGNS, given_for="this_job"))
        self.no("bad_value", "estimator", "add_quote", **dict(SIGNS, status="asked"))
        reply = self.ok("estimator", "add_quote", **dict(CLIENT, given_for="old-lane"))
        differs = dict(reason="book_differs", row="quote/ours", part=None, client=["85"] * 3, book="90")
        self.assertIn(differs, reply["warnings"])
        self.assertEqual(self.price()["held"], [dict(row="rate/2", part="crew", reason="client_price/ours")])
        self.no("client_price/ours", "estimator", "propose_rate", **dict(PIPE, replace=True))
        reply = self.ok("estimator", "propose_rate", **self.use())
        self.assertIn(dict(reason="client_price_age", row="rate/2", part="crew", days=8), reply["warnings"])
        question = next(row["question"] for row in self.price()["to_ask"] if row["row"] == "rate/2")
        for word in ("85", "90", "quote/ours", "Marigold Works"):
            self.assertIn(word, question)

    def test_only_the_owner_ends_it(self):
        self.ok("estimator", "add_quote", **CLIENT)
        ends = [("add_quote", dict(CLIENT, status="left_out", replace=True)),
                ("add_quote", dict(CLIENT, range="80", replace=True)), ("add_quote", dict(CLIENT, id="same-day")),
                ("set_conditions", dict(CONDITIONS, firm="Other Works")),
                ("set_conditions", dict(CONDITIONS, pricing_date="2031-03-01"))]
        for command, inputs in ends:
            with self.subTest(command=command, inputs=inputs):
                self.no("client_price_needs_answer", "estimator", command, **inputs)
        self.yes(quotes=["ours"], read_as="no")
        left = dict(ends[0][1], source=dict(id="answer-1", page="message 12"))
        self.no("client_price_needs_answer", "estimator", "add_quote", **left)
        self.yes(quotes=["ours"])
        left["source"] = dict(id="answer-2", page="message 12")
        self.ok("estimator", "add_quote", **left)
        self.ok("estimator", "add_quote", **dict(CLIENT, replace=True))
        self.no("client_price_needs_answer", "estimator", "add_quote", **left)  # Each answer works once.

    def test_a_later_price_replaces_it_by_itself(self):
        self.ok("estimator", "add_quote", **CLIENT)
        self.ok("estimator", "add_quote", **dict(CLIENT, id="newer", range="88", given_on="2031-03-04"))
        self.assertEqual(self.held(), {("rate/2", "client_price/newer")})
        self.no("quote_not_usable", "estimator", "propose_rate", **self.use())


class Answers(Desk):
    def test_refusals(self):
        self.start()
        ask = dict(ASKED, rows=["conditions"], asked_version=1)
        self.no("not_asked", "daily", "save_answer", **ask)
        self.ok("estimator", "add_quantity", **form("1", "Wall", "1", "ls", True))
        ask["asked_version"] = 2
        for reason, change in (
                ("not_allowed", None), ("text_too_long", dict(words="x" * 4001)), ("unknown_version", dict(asked_version=3)),
                ("unknown_version", dict(asked_version=0)), ("impossible_date", dict(said_on="2031-03-11")),
                ("impossible_date", dict(said_on="2031-03-09")), ("not_asked", dict(rows=["item/1"])),
                ("not_asked", dict(rows=["seal"])), ("not_asked", dict(quotes=["ghost"])),
                ("bad_value", dict(rows=["conditions", "conditions"]))):
            with self.subTest(reason=reason, change=change):
                self.no(reason, "daily" if change else "checker", "save_answer", **dict(ask, **(change or {})))
        self.ok("estimator", "set_conditions", **dict(CONDITIONS, days="9"))
        self.no("row_changed_since_asked", "daily", "save_answer", **ask)

    def asked_about(self, row):
        return next(entry["question"] for entry in self.price()["to_ask"] if entry["row"] == row)

    def quoted_signs(self):
        """Two signs at $25 each from a quote, as the whole of item 1."""
        self.start(("add_quantity", form("1", "Put up signs", "1", "ls", True)), ("add_quote", SIGNS),
                   ("propose_rate", dict(item="1", why="By count.", source=PLANS, no_shared_cost="There is none.",
                                         parts=[lump("signs", None, money=dict(quote="signs"))])))

    def saved_questions(self):
        return [row["content"]["questions"] for row in self.ok("reader", "show")["rows"] if row["row"].startswith("answer/")]

    def test_a_quote_in_another_unit_is_asked_about_as_it_was_given(self):
        self.quoted_signs()
        first = self.asked_about("rate/1")
        self.assertIn("2 each at $25 per each, counted as two, from supplier Sign Barn", first)
        self.assertNotIn("can't be used", first)
        self.yes("rate/1")

        self.ok("estimator", "add_quote", **dict(SIGNS, unit="kg", replace=True))
        held = [dict(row="rate/1", part="signs", reason="quote_not_usable")]
        self.assertEqual(self.price()["held"], held)
        question = self.asked_about("rate/1")
        self.assertIn("2 each at $25 per kg, counted as two, from supplier Sign Barn", question)
        self.assertIn("The price is per kg, and this part needs a price per each, so it can't be used.", question)
        self.assertNotIn("$25 per each", question)
        self.assertNotRegex(question, r"quote_not_usable|unit_mismatch|None")

        # The saved yes keeps the question as it was put. It lets nothing through, and the first answer stays.
        self.yes("rate/1")
        self.assertEqual(self.saved_questions(), [[first], [question]])
        reply = self.price()
        self.assertEqual((reply["held"], reply["totals"]["form_total"], reply["seal_question"]), (held, None, None))
        self.assertIn("held_lines", reply["blocks_seal"])

        self.ok("estimator", "add_quote", **dict(SIGNS, replace=True))
        self.assertEqual(self.held(), set())
        self.assertEqual(self.saved_questions(), [[first], [question]])

    def test_the_same_unit_in_another_spelling_is_no_mismatch(self):
        self.quoted_signs()
        self.ok("estimator", "add_quote", **dict(SIGNS, unit="Each.", replace=True))
        self.assertEqual(self.held(), set())
        self.assertIn("2 each at $25 per each,", self.asked_about("rate/1"))
        self.assertNotIn("can't be used", self.asked_about("rate/1"))

    def test_a_price_left_out_is_not_called_a_price_in_another_unit(self):
        self.quoted_signs()
        self.ok("estimator", "add_quote", **dict(SIGNS, unit="kg", status="left_out", range=None, given_on=None,
                                                 valid_until=None, replace=True))
        self.assertEqual(self.held(), {("rate/1", "quote_not_usable")})
        self.assertIn("2 each at a price not given, counted as two", self.asked_about("rate/1"))
        self.assertNotIn("The price is per", self.asked_about("rate/1"))

    def test_a_rate_keeps_its_own_unit_when_the_work_changes(self):
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")),
                   ("propose_rate", dict(PIPE, no_shared_cost="None.")))
        before = self.asked_about("rate/2")
        self.assertIn("$40 per m, 3% waste", before)
        self.ok("estimator", "add_quantity", **form("2", "Lay pipe", "120", "m2", replace=True))
        self.assertEqual(self.held(), {("rate/2", "stale_basis")})
        question = self.asked_about("rate/2")
        self.assertIn("$40 per m, 3% waste", question)
        self.assertIn("The price is per m, and this part needs a price per m2, so it can't be used.", question)
        self.ok("estimator", "add_quantity", **form("2", "Lay pipe", "120", None, replace=True))
        self.assertIn("The price is per m, and the unit this part needs is not given, so it can't be used.",
                      self.asked_about("rate/2"))

    def test_own_proposal(self):
        self.settings(agents=dict(self.owner["agents"], estimator=dict(model="model-a", level="answer")))
        self.one_item()
        ask = dict(ASKED, rows=["rate/1"], asked_version=3)
        self.no("own_proposal", "estimator", "save_answer", **ask)
        self.settings(own_answers="allow")
        self.ok("estimator", "save_answer", **ask)

    def test_own_price_and_own_closing_time(self):
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")))
        self.ok("daily", "add_quote", **CLIENT)
        later, sooner = "2031-03-25T14:00:00-03:00", "2031-03-15T14:00:00-03:00"
        asked = dict(ASKED, rows=[], asked_version=3)
        self.no("own_proposal", "daily", "save_answer", **asked, quotes=["ours"])
        self.ok("closer", "save_answer", **asked, quotes=["ours"])
        gone = dict(CLIENT, status="left_out", source=dict(id="answer-1", page="m"), replace=True)
        self.no("client_price_needs_answer", "closer", "add_quote", **gone)  # It saved the answer itself.
        self.ok("closer", "save_answer", **asked, closes_at=later)
        moved = dict(CONDITIONS, closes_at=later, source=dict(id="answer-2", page="m"))
        self.no("closing_needs_answer", "closer", "set_conditions", **moved)
        self.ok("daily", "set_conditions", **moved)
        asked.update(asked_version=self.version())
        for closes_at in (None, "2031-03-30T14:00:00-03:00"):
            self.no("own_proposal", "daily", "save_answer", **asked, closes_at=closes_at)
        self.ok("daily", "save_answer", **asked, closes_at=sooner)
        self.ok("estimator", "add_quantity", **form("4", "Plant trees", "20", "each", included=False))
        self.yes("item/4")  # An answer that says nothing of closing is not about the conditions.
        asked.update(asked_version=self.version())
        self.settings(own_answers="allow")
        self.ok("daily", "save_answer", **asked, closes_at=None, quotes=["ours"])

    def test_the_latest_answer_decides_and_follows_the_row(self):
        self.one_item()
        state = lambda: next(r["state"] for r in self.ok("reader", "show")["rows"] if r["row"] == "rate/1")
        self.yes("rate/1")
        self.assertEqual(state(), "accepted")
        rate = dict(item="1", why="By count.", source=PLANS, no_shared_cost="There is none.", replace=True)
        self.ok("estimator", "propose_rate", **dict(rate, parts=[lump("stone", "60")]))
        self.assertEqual(state(), "proposed")
        self.ok("checker", "propose_rate", **dict(rate, parts=[lump("stone", "50")]))
        self.assertEqual(state(), "accepted")  # The exact row is back, and no later answer names it.
        self.yes("rate/1", read_as="unclear")
        self.assertEqual(state(), "proposed")
        self.yes("rate/1", read_as="no")
        self.assertEqual(self.price()["blocks_seal"], ["held_lines", "row_refused", "rows_not_answered"])

    def test_closing_needs_the_owner(self):
        self.one_item()
        later = dict(CONDITIONS, closes_at="2031-03-27T14:00:00-03:00")
        self.no("closing_needs_answer", "estimator", "set_conditions", **later)
        self.no("closing_needs_answer", "estimator", "set_conditions", **dict(CONDITIONS, closes_at=None))
        self.ok("estimator", "set_conditions", **dict(CONDITIONS, closes_at="2031-03-20T13:00:00-04:00"))  # One moment.
        self.yes(closes_at="2031-03-27T13:00:00-04:00")
        answer = dict(id="answer-1", page="message 12")
        self.no("closing_needs_answer", "estimator", "set_conditions", **dict(CONDITIONS, closes_at=None, source=answer))
        self.ok("estimator", "set_conditions", **dict(later, source=answer))
        self.ok("estimator", "set_conditions", **CONDITIONS)  # Earlier needs no answer, and the old one is spent.
        self.no("closing_needs_answer", "estimator", "set_conditions", **dict(later, source=answer))

    def test_new_money_past_the_book(self):
        self.start(("add_quantity", form("2", "Lay pipe", "120", "m")),
                   ("propose_rate", dict(PIPE, no_shared_cost="None.")))
        self.yes("rate/2", read_as="no", words="No, use 95.")
        answer = dict(id="answer-1", page="message 12")

        def typed(amount):
            return dict(PIPE, no_shared_cost="None.", replace=True, parts=[
                dict(PIPE["parts"][0], burden_rate="0", money=new(amount, "h", "pipe-crew", source=answer)),
                PIPE["parts"][1]])
        self.ok("estimator", "propose_rate", **typed("95"))
        self.no("book_has_rate", "estimator", "propose_rate", **typed("96"))
        self.ok("estimator", "propose_rate", **dict(typed("95"), why="The same money, in other words."))


class Sealing(Desk):
    def ready(self, **conditions):
        self.one_item(**conditions)
        self.yes("conditions", "rate/1")

    def test_closing_time(self):
        self.ready()
        self.yes("seal")
        self.clock = "2031-03-20T13:00:00-04:00"
        self.no("tender_closed", "closer", "seal")
        self.clock = "2031-03-20T12:59:59-04:00"
        self.ok("daily", "seal")

    def test_order_and_levels(self):
        self.start()
        self.no("empty_schedule", "daily", "seal")
        self.no("not_allowed", "estimator", "seal")
        self.ok("estimator", "add_quantity", **form("1", "Build a wall", "1", "ls", True))
        self.no("held_lines", "daily", "seal")
        self.ok("estimator", "propose_rate", item="1", why="By count.", source=PLANS, no_shared_cost="None.",
                parts=[lump("stone", "50")])
        self.no("rows_not_answered", "daily", "seal")
        self.yes("conditions", "rate/1")
        self.yes("seal", read_as="no")
        self.no("no_seal_answer", "daily", "seal")
        self.no("no_seal_answer", "closer", "seal")
        self.yes("seal", read_as="unclear")
        self.no("no_seal_answer", "daily", "seal")
        self.ok("closer", "seal")

    def test_unseen_rules(self):
        self.one_item()
        self.ok("checker", "propose_rate", agrees_with="rate/1")
        self.settings(small_line="1000")
        # It is agreed and small, but it is mostly typed, so it is still asked.
        self.assertEqual([row["row"] for row in self.price()["to_ask"]], ["conditions", "rate/1"])
        self.settings(seal_with_unseen="any")
        self.assertEqual(self.price()["blocks_seal"], ["rows_not_answered"])
        self.yes("rate/1")
        self.assertEqual(self.price()["blocks_seal"], [])
        self.settings(seal_with_unseen="none")
        self.assertEqual(self.price()["blocks_seal"], ["rows_not_answered"])

    def test_a_loss_needs_the_owner(self):
        self.start(("add_quantity", form("1", "Sort beads", "1000", "each")), ("propose_rate", dict(
            item="1", why="By count.", source=PLANS, no_shared_cost="None.",
            parts=[lump("beads", "3.02", quantity="1")])), markup="0", closes_at=None)
        self.assertEqual(self.held(), {("rate/1", "form_rate_rounds_to_zero")})
        self.ok("estimator", "propose_rate", item="1", why="By count.", source=PLANS, no_shared_cost="None.", replace=True,
                parts=[lump("beads", "14", quantity="1")])
        self.yes("conditions", "rate/1")
        self.assertIn("Loss on item 1: $4.00", self.price()["seal_question"])
        self.no("owner_must_sign", "closer", "seal")
        self.yes("seal")
        self.ok("closer", "seal")

    def test_reopen(self):
        self.ready()
        self.yes("seal")
        sealed = self.ok("daily", "seal")["version"]
        stored = self.price()
        self.no("sealed", "estimator", "add_fact", **FACT)
        self.settings(reopen={self.job: [sealed]})
        self.assertEqual(self.ok("estimator", "add_fact", **FACT)["rows"], [dict(row="fact/one-lane", state=None)])
        self.assertEqual(self.price(version=sealed), stored)
        self.assertFalse(self.price()["sealed"])
        self.no("no_seal_answer", "daily", "seal")  # The seal used that yes.
        self.yes("seal")
        self.ok("daily", "seal")
        self.assertEqual([(s["number"], s["version"]) for s in self.price()["seals"]], [(1, sealed), (2, sealed + 3)])
        self.no("sealed", "estimator", "add_fact", **dict(FACT, id="late"))
        self.assertIn("seal", [row["row"] for row in self.ok("reader", "show")["rows"]])


class Disk(Desk):
    """Two writers, a crash and a history that can't be trusted."""

    def head(self):
        return self.root / "heads" / (self.job + ".json")

    def stop(self, save, command, **inputs):
        """Send a write whose save is this one, which never returns."""
        with mock.patch.object(commands, "save", save), self.assertRaises(KeyboardInterrupt):
            self.call("estimator", command, **inputs)

    def crash(self, command, **inputs):
        """Save the version and stop before its trusted head is saved."""
        real, kept = commands.save, self.version()

        def save(*given):
            real(*given)
            raise KeyboardInterrupt
        self.stop(save, command, **inputs)
        self.assertEqual(self.version(), kept + 1)

    def forge(self, change):
        """Write by hand a next version that links to the last one."""
        last = json.loads(sorted((self.root / "jobs" / self.job).glob("*.json"))[-1].read_bytes())
        row = dict(last, version=last["version"] + 1, previous=last["digest"], data=dict(last["data"], change=change))
        del row["digest"]
        row["digest"] = digest(row)
        (self.root / "jobs" / self.job / f"{row['version']:012d}.json").write_bytes(canonical(row) + b"\n")

    def test_crash_before_the_head(self):
        self.crash("set_conditions", request_id="first", base_version=0, **CONDITIONS)
        self.assertEqual(json.loads(self.head().read_bytes()).keys(), {"next"})
        self.assertTrue(self.ok("estimator", "set_conditions", request_id="first", base_version=0, **CONDITIONS)["repeated"])
        for number in (2, 3):  # A second crash in a row is safe too.
            self.crash("add_fact", **dict(FACT, id=f"f{number}"))
            self.assertEqual(self.ok("reader", "show")["version"], number)
        self.ok("estimator", "add_fact", **FACT)
        head = json.loads(self.head().read_bytes())
        self.assertEqual((head["version"], head.keys()), (4, {"version", "digest"}))

    def test_crash_before_the_version(self):
        def stop(*_):
            raise KeyboardInterrupt
        self.stop(stop, "set_conditions", **CONDITIONS)
        self.no("no_such_job", "reader", "show")
        self.start()
        self.stop(stop, "add_fact", **FACT)
        self.assertEqual(self.ok("reader", "show")["version"], 1)
        self.ok("estimator", "add_fact", **dict(FACT, id="another"))

    def test_a_forged_later_version(self):
        self.start()
        self.forge(dict(agent="nobody"))
        self.no("head_mismatch", "reader", "show")
        (self.root / "jobs" / self.job / "000000000002.json").unlink()
        self.crash("add_fact", **FACT)  # A noted version is taken, and one put in its place is not.
        self.assertEqual(self.ok("reader", "show")["version"], 2)
        (self.root / "jobs" / self.job / "000000000002.json").unlink()
        self.forge(dict(agent="nobody"))
        self.no("head_mismatch", "reader", "show")
        self.head().unlink()
        self.no("head_mismatch", "reader", "show")

    def test_a_forged_first_version(self):
        self.start()
        self.head().unlink()
        self.no("head_mismatch", "reader", "show")

    def test_a_save_that_fails_leaves_the_head_as_it_was(self):
        for fault, reason in ((ValueError("concurrent_save"), "concurrent_save"), (OSError("full"), "program_fault")):
            with mock.patch.object(commands, "save", side_effect=fault), mock.patch("sys.stderr"):
                self.no(reason, "estimator", "set_conditions", **CONDITIONS)
        self.start()
        with mock.patch.object(commands, "save", side_effect=OSError("full")), mock.patch("sys.stderr"):
            self.no("program_fault", "estimator", "add_fact", **FACT)

    def test_links(self):
        self.start()
        away = self.root / "away.json"
        self.head().rename(away)
        for target in (away, self.root / "gone"):
            self.head().symlink_to(target)
            self.no("head_mismatch", "reader", "show")
            self.no("head_mismatch", "estimator", "add_fact", **FACT)
            self.head().unlink()
        away.rename(self.head())
        self.assertEqual(self.ok("reader", "show")["version"], 1)
        real = self.root / "jobs" / self.job
        for name, target in (("linked", real), ("dangling", self.root / "gone")):
            (self.root / "jobs" / name).symlink_to(target)
            self.job = name
            self.no("head_mismatch", "estimator", "set_conditions", **dict(CONDITIONS, base_version=0))
        self.assertFalse((self.root / "gone").exists())

    def test_settings_are_read_once_the_lock_is_held(self):
        self.one_item()
        self.settings(seal_with_unseen="any")
        (self.root / "other").mkdir()
        real = commands.fcntl.flock
        for change, reason in ((dict(agents=dict(self.owner["agents"], closer=dict(model="model-c", level="read"))),
                                "not_allowed"), (dict(heads=str(self.root / "other")), "bad_owner_setting")):
            def wait(*given):
                real(*given)
                self.settings(**change)
            with self.subTest(reason=reason), mock.patch.object(commands.fcntl, "flock", wait):
                self.assertEqual(self.call("closer", "seal")["reason"], reason)
                self.assertEqual(self.version(), 3)

    def test_untrusted_histories(self):
        self.start(("add_fact", FACT), ("add_fact", dict(FACT, id="two")))
        good, first = self.head().read_bytes(), self.root / "jobs" / self.job / "000000000001.json"
        entry = json.loads(first.read_text())
        old = canonical(dict(version=1, digest=entry["digest"])) + b"\n"
        mark = json.loads(good)["digest"]
        for head in (old, b"{", b"[]", b"null", b"{}", b"[" * 100000, canonical(dict(version=0, digest=mark)),
                     canonical(dict(version=3, digest="bad")), canonical(dict(version=True, digest=mark)),
                     canonical(dict(version=3, digest=mark, next=None)), canonical(dict(next=mark)), canonical(dict(version=3, digest="0" * 64)), canonical(dict(version=4, digest="0"))):
            with self.subTest(head=head):
                self.head().write_bytes(head)
                self.assertIsNone(self.no("head_mismatch", "reader", "price")["version"])
        self.head().write_bytes(good)
        first.write_bytes(first.read_bytes().replace(b"model-a", b"model-z"))
        self.no("head_mismatch", "estimator", "add_fact", **dict(FACT, id="three"))

    def test_two_processes_at_once(self):
        self.start()
        env = dict(os.environ, FREEBID_OWNER=str(self.root / "owner.json"))
        calls = [subprocess.Popen([sys.executable, "-m", "freebid.commands", "--as", "estimator", "add_fact"], cwd=ROOT,
                                  env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE) for _ in range(6)]
        for number, child in enumerate(calls):
            child.stdin.write(json.dumps(dict(FACT, id=f"f{number}", job=self.job, base_version=1,
                                              request_id=f"p{number}")).encode())
        for child in calls:
            child.stdin.close()
        replies = []
        for child in calls:
            replies.append(json.loads(child.stdout.read()))
            child.stdout.close()
            self.assertEqual(child.wait(), 0 if replies[-1]["ok"] else 1)
        self.assertEqual(sorted(reply.get("reason", "saved") for reply in replies), ["saved"] + ["version_moved"] * 5)
        self.assertEqual(self.ok("reader", "show")["version"], 2)

    def line(self, raw, command="show"):
        """Send raw bytes to the command line. It answers in JSON and never prints a traceback."""
        done = subprocess.run([sys.executable, "-m", "freebid.commands", "--as", "reader", command], cwd=ROOT,
                              env=dict(os.environ, FREEBID_OWNER=str(self.root / "owner.json")), input=raw,
                              capture_output=True)
        self.assertNotIn(b"Traceback", done.stderr)
        self.assertEqual(done.returncode, 1)
        return json.loads(done.stdout)["reason"]

    def test_json_that_cannot_be_read(self):
        for raw in (b'{"job":1e99999999999999999999999}', b'{"job":' + b"9" * 5000 + b"}", b"\xff", b"", b"{",
                    *(b'{"job":"J","a":' + b"[" * deep + b"]" * deep + b"}" for deep in (100, 995, 100000)), b'{"job":"J","a":' + b"[" * 100 + b"1" + b"]" * 100 + b"}"):
            with self.subTest(raw=raw[:40]):
                self.assertEqual(self.line(raw), "bad_value")
        for inside in (b"", b"1"):  # The outer object and 99 lists are 100 deep.
            self.assertEqual(self.line(b'{"job":"J","a":' + b"[" * 99 + inside + b"]" * 99 + b"}"), "unknown_field")

    def test_a_fault_in_the_program_is_a_refusal(self):
        self.start()
        said = io.StringIO()
        with mock.patch.object(commands, "_load", side_effect=AttributeError("no such thing")), \
                mock.patch("sys.stderr", said):
            self.no("program_fault", "estimator", "add_fact", **FACT)
        self.assertIn("AttributeError: no such thing", said.getvalue())
        self.assertNotIn("Traceback", said.getvalue())

    def test_command_line_without_settings_or_json(self):
        env = {key: value for key, value in os.environ.items() if key != "FREEBID_OWNER"}
        for extra, reason in (({}, "no_owner_setting"), (dict(FREEBID_OWNER=str(self.root / "owner.json")), "bad_value")):
            done = subprocess.run([sys.executable, "-m", "freebid.commands", "--as", "reader", "price"], cwd=ROOT,
                                  env=dict(env, **extra), input=b"{", capture_output=True)
            self.assertEqual((done.returncode, json.loads(done.stdout)["reason"]), (1, reason))


class Mcp(Desk):
    META = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                      "io.modelcontextprotocol/clientCapabilities": {}}}

    def talk(self, *messages):
        """Drive the server as a real child process. Return its reply to each line that gets one."""
        lines = [line if isinstance(line, bytes) else json.dumps(line).encode() for line in messages]
        done = subprocess.run([sys.executable, "-m", "freebid.mcp", "--as", "estimator"], cwd=ROOT, capture_output=True,
                              env=dict(os.environ, FREEBID_OWNER=str(self.root / "owner.json")),
                              input=b"\n".join(lines) + b"\n", timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        return [json.loads(line) for line in done.stdout.splitlines()]

    def ask(self, key, method, **params):
        return dict(jsonrpc="2.0", id=key, method=method, params=dict(params, **self.META))

    def test_list_equals_the_table(self):
        listed = self.talk(self.ask("a", "tools/list"))[0]["result"]
        self.assertEqual([tool["name"] for tool in listed["tools"]], list(COMMANDS))
        self.assertEqual((len(COMMANDS), listed["resultType"], listed["cacheScope"]), (12, "complete", "public"))
        for tool in listed["tools"]:
            command, schema = COMMANDS[tool["name"]], tool["inputSchema"]
            names = {name.rstrip("?") for way in command.ways for name in way} | {"job"}
            names |= {"base_version", "request_id"} if command.writes else set()
            self.assertEqual((schema["type"], set(schema["properties"])), ("object", names))

    def test_calls_and_refusals(self):
        made = dict(CONDITIONS, job=self.job, base_version=0, request_id="one")
        found, saved, again, refused = self.talk(
            self.ask(1, "server/discover"), self.ask(2, "tools/call", name="set_conditions", arguments=made),
            self.ask(3, "tools/call", name="set_conditions", arguments=made),
            self.ask(4, "tools/call", name="price", arguments=dict(job=self.job)))
        self.assertEqual(found["result"]["supportedVersions"], ["2026-07-28"])
        self.assertEqual(set(found["result"]["capabilities"]), {"tools"})
        self.assertFalse(saved["result"]["isError"])
        self.assertEqual(again["result"]["structuredContent"], dict(saved["result"]["structuredContent"], repeated=True))
        self.assertTrue(refused["result"]["isError"])
        reply = refused["result"]["structuredContent"]
        self.assertEqual(reply, self.call("estimator", "price"))
        self.assertEqual((json.loads(refused["result"]["content"][0]["text"]), reply["reason"]), (reply, "empty_schedule"))

    def test_protocol_errors(self):
        other = dict(jsonrpc="2.0", id=5, method="tools/list", params={"_meta": dict(
            self.META["_meta"], **{"io.modelcontextprotocol/protocolVersion": "1900-01-01"})})
        replies = self.talk(
            b"{", b"[]", dict(jsonrpc="2.0", id=None, method="tools/list"), dict(jsonrpc="2.0", method="notifications/x"),
            dict(jsonrpc="2.0", id=4, method="tools/list"), other, self.ask(6, "tools/call", name="publish"),
            self.ask(7, "resources/list"), self.ask(8, "tools/call", name="price", arguments=[]))
        self.assertEqual([row["error"]["code"] for row in replies],
                         [-32700, -32600, -32600, -32602, -32022, -32602, -32601, -32602])
        self.assertEqual(replies[4]["error"]["data"], {"supported": ["2026-07-28"], "requested": "1900-01-01"})

    def test_a_line_it_cannot_read_does_not_end_the_server(self):
        bad = (b'{"jsonrpc":"2.0","id":1,"method":"x","params":1e99999999999999999999999}', b"[" * 100000,
               b'{"a":' + b"[" * 995 + b"]" * 995 + b"}", b"\xff")
        *faults, last = self.talk(*bad, self.ask(2, "tools/list"))
        self.assertEqual([row["error"]["code"] for row in faults], [-32700] * 4)
        self.assertEqual(last["id"], 2)

    def test_a_fault_in_the_program_is_a_tool_error(self):
        server = mcp.Server("estimator", str(self.root / "owner.json"))
        with mock.patch.object(commands, "_load", side_effect=KeyError("gone")), mock.patch("sys.stderr"):
            result = server.answer(self.ask(1, "tools/call", name="price", arguments=dict(job="j")))["result"]
        self.assertEqual((result["isError"], result["structuredContent"]["reason"]), (True, "program_fault"))

    def test_an_older_client(self):
        hello = dict(jsonrpc="2.0", id=0, method="initialize", params=dict(
            protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="test", version="1")))
        opened, pong, listed = self.talk(hello, dict(jsonrpc="2.0", method="notifications/initialized"),
                                         dict(jsonrpc="2.0", id=1, method="ping"),
                                         dict(jsonrpc="2.0", id=2, method="tools/list"))
        self.assertEqual((opened["result"]["protocolVersion"], pong["result"]), ("2025-06-18", {}))
        self.assertEqual([tool["name"] for tool in listed["result"]["tools"]], [tool["name"] for tool in mcp.tools()])


if __name__ == "__main__":
    unittest.main()
