"""Independent record examples and checks against the public save path."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from freebid.history import Head, canonical, decode, history, save, verify
from freebid.record import basis, check_basis, draft, validate
from freebid.legacy import export_estimate, import_estimate

FIXTURE = Path(__file__).with_name("record_examples.json").read_bytes()
DATA = json.loads(FIXTURE)
JOB = DATA["binding"]["base"]["job"]
RAW = json.dumps(DATA["legacy_job"]["input"], ensure_ascii=False, indent=2).encode()


def changed(source, edits):
    result = deepcopy(source)
    for path, value in edits.items():
        *parents, field = path.strip("/").split("/")
        obj = result
        for key in parents:
            obj = obj[int(key)] if isinstance(obj, list) else obj[key]
        obj[int(field) if isinstance(obj, list) else field] = value
    return result


class IndependentExamples(unittest.TestCase):
    def test_expected_file(self):
        self.assertEqual(hashlib.sha256(FIXTURE).hexdigest(),
                         "50f1fc1dc38409e8448f4894c63e1e2c2a562bb1ee572d7a35d8125b11f001e4")

    def test_framing(self):
        chain = DATA["chain"]
        entries = chain["entries"]
        for key, expected in chain["hashed_text"].items():
            fields = dict(entries[key])
            digest = fields.pop("digest")
            self.assertEqual(canonical(fields), expected.encode())
            self.assertEqual(hashlib.sha256(expected.encode()).hexdigest(), digest)
        for case in chain["cases"]:
            with self.subTest(case=case["id"]):
                anchor = entries[case["trusted_head"]]
                head = Head(anchor["version"], anchor["digest"])
                rows = [entries[k] for k in case["entries"]]
                if case["expect"] == "accept":
                    self.assertEqual(verify(JOB, rows, head), head)
                else:
                    with self.assertRaisesRegex(ValueError, case["reason"]):
                        verify(JOB, rows, head)

    def test_exact_head_required(self):
        chain = DATA["chain"]["entries"]
        for head in (None, Head(True, chain["a1"]["digest"]), Head(1, chain["a1"]["digest"])):
            with self.assertRaises(ValueError):
                verify(JOB, [chain["a1"], chain["a2"]], head)
        with self.assertRaises(ValueError):
            verify(JOB, [dict(chain["a1"], version=True)], Head(1, chain["a1"]["digest"]))

    def test_no_ambiguous_json(self):
        for case in DATA["duplicate_keys"]["cases"]:
            for parser in (decode, lambda raw: import_estimate(JOB, raw.encode())):
                with self.assertRaisesRegex(ValueError, "duplicate_key"):
                    parser(case["text"])
        for value in ("1.01", "NaN", "Infinity", "1e20"):
            with self.assertRaises(ValueError):
                decode(value)

    def test_binding(self):
        examples = DATA["binding"]
        original = examples["base"]
        pinned = dict(examples["derivation"], basis=basis(**original))
        for case in examples["cases"]:
            with self.subTest(case=case["id"]):
                current = changed(original, case["set"])
                if case["expect"] == "reject":
                    with self.assertRaisesRegex(ValueError, case["reason"]):
                        check_basis(pinned, **current)
                else:
                    self.assertEqual(check_basis(pinned, **current), case["expect"] == "current")
        self.assertTrue(check_basis(pinned, **changed(original, {"/pay_item/quantity": "40.0"})))

    def test_structured_import_and_original_bytes(self):
        expected = DATA["legacy_job"]["expected"]
        data = import_estimate(JOB, RAW)
        for key, count in expected["counts"].items():
            self.assertEqual(len(data[key]), count)
        self.assertEqual([x["id"] for x in data["items"]], ["2", "10"])
        self.assertEqual({x["id"]: x["range"] for x in data["items"]}, expected["item_ranges"])
        self.assertEqual({x["id"]: x["range"] for x in data["rates"]}, expected["rate_ranges"])
        self.assertEqual([dict(item=int(x["item"]), name=x["name"], range=x["range"])
                          for x in data["lines"]], expected["line_ranges"])
        self.assertEqual(data["totals"], expected["totals"])
        self.assertEqual(data["text"], expected["text"])
        self.assertEqual(data["lines"][-1]["rate_text"], DATA["legacy_job"]["input"]["lines"][-1]["rate"])
        self.assertEqual(data["differences"], [])
        self.assertEqual(export_estimate(data), RAW)
        self.assertEqual(json.loads(export_estimate(data)), DATA["legacy_job"]["input"])

    def test_import_refuses_malformed_and_missing_sources(self):
        original = DATA["legacy_job"]["input"]
        for patch in ({"/rates/0/src": " "}, {"/lines/0/basis": ""}, {"/lines/0/item": 4},
                      {"/items/2/low": True}, {"/items/2/likely": 0}, {"/direct": [1, 2]}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                import_estimate(JOB, json.dumps(changed(original, patch)).encode())

    def test_legacy_discrepancies_preserved(self):
        altered = changed(DATA["legacy_job"]["input"], {"/ecp/0": 451, "/rates/0/date": "2031-02"})
        raw = json.dumps(altered).encode()
        data = import_estimate(JOB, raw)
        self.assertEqual(data["rates"][0]["date"], "2031-02")
        self.assertEqual(len(data["differences"]), 2)
        self.assertEqual(export_estimate(data), raw)
        data["lines"][0]["name"] = "Altered"
        with self.assertRaises(ValueError):
            export_estimate(data)


def example_draft():
    from freebid.record import price_basis

    base = DATA["binding"]["base"]
    record = draft(JOB, base["scope_revision"])
    record["sources"] = [dict(base["sources"][0], kind="document")]
    record["settings"] = {"currency": "CAD", "precision": 2, "rounding": "half_up"}
    ref = dict(base["pay_item"]["source"], page="1")
    record["items"] = [dict(base["pay_item"], source=ref, number="2",
                            measurement=dict(quantity="40.0", sheet="A", sum="20 + 20", source=ref),
                            match=dict(scope="apply tape", model="example", source=ref))]
    record["notices"] = [dict(id="notice", identifier="sample", stage="initial",
                              relation="possible", source=ref)]
    record["facts"] = [dict(id="qty", label="VERIFIED", statement="40 m",
                            reader="example", checker="second reader", source=ref)]
    record["requirements"] = [dict(id="bond", status="unknown", source=ref)]
    record["conflicts"] = [dict(id="width", statement="wide", other_statement="narrow", source=ref,
                                other_source=dict(ref, page="2"), price_effect="unknown",
                                question="Which width?", answer=None)]
    record["quotes"] = [dict(id="quote", scope="supply", status="asked", valid_until=None, source=ref)]
    rate = DATA["legacy_job"]["input"]["rates"][0]
    record["rates"] = [dict(id=rate["id"], name=rate["name"], kind="material",
                            unit=rate["unit"], source=ref, date=rate["date"], source_text=rate["src"],
                            place="example", includes=["delivery"], paid_use="unknown",
                            range=DATA["legacy_job"]["expected"]["rate_ranges"][rate["id"]])]
    record["crews"] = [dict(id="crew", name="Example", unit="m", shift_hours="8",
                            output_per_shift="40", source=ref, members=[dict(rate_id=rate["id"], count="1")])]
    record["lines"] = [dict(id="apply", name="Apply", item="2",
                            working="40 m of tape", rate_id=rate["id"], crew_id="crew",
                            range=["100", "130", "160"], source=ref)]
    record["shared_costs"] = [dict(id="cleanup", name="Cleanup", item="2",
                                   working="Allowance", allocation="single item",
                                   range=["80", "110", "220"], source=ref)]
    for row in record["lines"] + record["shared_costs"]:
        row["basis"] = price_basis(record, row)
    return record


class DraftChecks(unittest.TestCase):
    def test_sources_required_throughout(self):
        sample = example_draft()
        validate(JOB, sample)
        for key in ("items", "lines", "shared_costs", "rates", "crews", "facts",
                    "notices", "quotes", "conflicts", "requirements"):
            for ref in (None, {}, {"id": "missing", "revision": "r1", "page": "1"}):
                with self.subTest(table=key, ref=ref), self.assertRaises(ValueError):
                    validate(JOB, changed(sample, {f"/{key}/0/source": ref}))

    def test_draft_labels_and_locations(self):
        sample = example_draft()
        sample["lines"] = []
        sample["shared_costs"] = []
        for label in ("VERIFIED", "CLAIMED", "INFERRED", "ASSUMPTION", "NOT FOUND", "PLACEHOLDER"):
            validate(JOB, changed(sample, {"/facts/0/label": label, "/facts/0/basis_label": "CLAIMED"}))
        for key, value in (("/facts/0/label", "CERTAIN"), ("/facts/0/label", "PLACEHOLDER"),
                           ("/items/0/measurement/quantity", "45"), ("/quotes/0/status", "included"),
                           ("/requirements/0/status", True), ("/conflicts/0/other_source", None),
                           ("/crews/0/members/0/rate_id", "missing"), ("/items/0/measurement/source", {})):
            with self.subTest(path=key), self.assertRaises(ValueError):
                validate(JOB, changed(sample, {key: value}))

    def test_edits_require_fresh_bindings(self):
        sample = example_draft()
        for key, value in (("/lines/0/range", ["1", 2, "3"]), ("/lines/0/basis", None),
                           ("/lines/0/range/1", "131"), ("/shared_costs/0/allocation", "other"),
                           ("/lines/0/working", "different basis"), ("/facts/0/statement", "revised")):
            with self.subTest(field=key), self.assertRaises(ValueError):
                validate(JOB, changed(sample, {key: value}))

    def test_issued_inputs_bind_costs_and_shared_pool(self):
        sample = example_draft()
        for edits in ({"/items/0/quantity": "80", "/items/0/measurement/difference_note": "changed"},
                      {"/items/0/unit": "each"}, {"/items/0/description": "new words"},
                      {"/scope_revision": "S2"}, {"/crews/0/output_per_shift": "20"},
                      {"/settings/precision": 3}, {"/rates/0/range": ["3", "4", "5"]}):
            for key in ("lines", "shared_costs"):
                with self.subTest(table=key, edits=edits), self.assertRaisesRegex(ValueError, "stale_basis"):
                    revised = changed(sample, edits)
                    revised[key] = []
                    validate(JOB, revised)


class Files(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "job"
        self.first = save(self.root, JOB, import_estimate(JOB, RAW), None)
        self.second = save(self.root, JOB, example_draft(), self.first)

    def test_reopen_and_append_only(self):
        old, current = history(self.root, JOB, self.second)
        self.assertEqual(export_estimate(old["data"]), RAW)
        self.assertEqual(current["data"], example_draft())
        for head in (None, self.first):
            with self.assertRaises(ValueError):
                save(self.root, JOB, example_draft(), head)
        current["data"]["lines"][0]["working"] = "changed"
        self.assertEqual(history(self.root, JOB, self.second)[1]["data"], example_draft())
        with self.assertRaises(ValueError):
            history(self.root, "different", self.second)

    def test_past_edit_and_rewrite(self):
        paths = sorted(self.root.iterdir())
        first, second = history(self.root, JOB, self.second)
        first["data"]["text"]["left_out"] = "modified"
        paths[0].write_bytes(canonical(first) + b"\n")
        with self.assertRaisesRegex(ValueError, "digest_mismatch"):
            history(self.root, JOB, self.second)
        first["data"] = example_draft()
        for row, path in zip([first, second], paths):
            row.pop("digest")
            if row["version"] == 2:
                row["previous"] = first["digest"]
            row["digest"] = hashlib.sha256(canonical(row)).hexdigest()
            path.write_bytes(canonical(row) + b"\n")
        with self.assertRaisesRegex(ValueError, "head_mismatch"):
            save(self.root, JOB, example_draft(), self.second)

    def test_truncation_and_indirection(self):
        last = max(self.root.iterdir())
        outside = self.root.parent / "copy"
        last.rename(outside)
        with self.assertRaisesRegex(ValueError, "head_mismatch"):
            history(self.root, JOB, self.second)
        last.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "unexpected_history_file"):
            history(self.root, JOB, self.second)

    def test_competing_saves(self):
        from concurrent.futures import ThreadPoolExecutor

        def attempt(note):
            data = example_draft()
            data["notices"][0]["identifier"] = note
            try:
                return save(self.root, JOB, data, self.second)
            except ValueError as exc:
                self.assertIn(str(exc), {"concurrent_save", "head_mismatch"})
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            heads = [head for head in pool.map(attempt, ("A", "B")) if head]
        self.assertEqual(len(heads), 1)
        self.assertEqual(len(history(self.root, JOB, heads[0])), 3)
