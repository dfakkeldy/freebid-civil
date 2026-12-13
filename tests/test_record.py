"""Independent record examples and checks against the public save path."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from freebid.history import Head, canonical, decode, history, save, verify
from freebid.record import basis, check_basis, draft, price_basis, validate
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
    record["shared_costs"] = [dict(id="cleanup", name="Cleanup", items=["2"],
                                   working="Allowance", allocation="single item",
                                   range=["80", "110", "220"], source=ref)]
    return bind_costs(record)


def bind_costs(record):
    for table in ("lines", "shared_costs"):
        for row in record[table]:
            row["basis"] = price_basis(record, table, row)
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
                           ("/crews/0/members/0/rate_id", "missing"), ("/items/0/measurement/source", {}),
                           ("/items/0/match/source", None)):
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
                      {"/quotes/0/scope": "changed"}, {"/settings/precision": 3}, {"/rates/0/range": ["3", "4", "5"]}):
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

    def test_saved_float_precision(self):
        head = self.second
        for value in ("0.08333333333333333", "0.07692307692307693", "0.30000000000000004", "5e-324"):
            with self.subTest(value=value):
                raw = RAW.replace(b"0.125", value.encode())
                head = save(self.root, JOB, import_estimate(JOB, raw), head)
                data = history(self.root, JOB, head)[-1]["data"]
                self.assertEqual(export_estimate(data), raw)
                self.assertEqual(data["totals"]["op"][0], format(decode(value, legacy=True), "f"))
        for value in (b"1e-1075", b"1e309", b"1e-9999999", b"1e9999999"):
            with self.assertRaisesRegex(ValueError, "legacy_number_range"):
                import_estimate(JOB, RAW.replace(b"0.125", value))

    def test_summary_keeps_smallest_difference_at_both_limits(self):
        source = deepcopy(DATA["legacy_job"]["input"])
        # A very large total plus one very small addend. Rounding the sum hides the difference.
        source["direct"][0] = source["ecp"][0] = "large"
        source["op_amt"][0] = "small"
        raw = json.dumps(source).encode().replace(b'"large"', b"1e308").replace(b'"small"', b"1e-1074")
        data = import_estimate(JOB, raw)
        self.assertEqual(export_estimate(data), raw)
        self.assertEqual(data["totals"]["direct"][0], "1" + "0" * 308)
        self.assertIn(dict(field="ecp", scenario="low", saved_minus_sum="-0." + "0" * 1073 + "1"),
                      data["differences"])

    def test_missing_fields_are_not_explicit_unknowns(self):
        for table, field, reason in (("items", "quantity", "missing_dimension_field"),
                                     ("items", "unit", "missing_dimension_field"),
                                     ("facts", "checker", "missing_checker_field")):
            data = example_draft()
            data.update(lines=[], shared_costs=[])
            data["facts"][0]["label"] = "CLAIMED"
            del data[table][0][field]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                save(self.root, JOB, data, self.second)

    def test_unfinished_draft(self):
        data = example_draft()
        data.update(lines=[], shared_costs=[])
        data["items"][0].update(quantity=None, unit=None)
        data["facts"][0].update(label="CLAIMED", checker=None)
        head = save(self.root, JOB, data, self.second)
        self.assertEqual(history(self.root, JOB, head)[-1]["data"], data)
        data["facts"][0]["label"] = "NOT FOUND"
        validate(JOB, data)
        data["facts"][0]["label"] = "VERIFIED"
        for checker in (None, " ", data["facts"][0]["reader"]):
            data["facts"][0]["checker"] = checker
            with self.assertRaises(ValueError):
                save(self.root, JOB, data, head)

    def test_revalidate_on_reopen(self):
        last = max(self.root.iterdir())
        original = last.read_bytes()
        last.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "noncanonical_entry"):
            history(self.root, JOB, self.second)
        forged = decode(original)
        forged["data"]["sources"] = []
        forged.pop("digest")
        forged["digest"] = hashlib.sha256(canonical(forged)).hexdigest()
        last.write_bytes(canonical(forged) + b"\n")
        with self.assertRaisesRegex(ValueError, "missing_source"):
            history(self.root, JOB, Head(2, forged["digest"]))

    def test_finder_metadata(self):
        (self.root / ".DS_Store").write_bytes(b"metadata")
        self.assertEqual(len(history(self.root, JOB, self.second)), 2)
        (self.root / "stray.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "unexpected_history_file"):
            history(self.root, JOB, self.second)

    def test_cost_fingerprint_includes_table_name(self):
        # Reconstruct the exact hashed object independently of the binding code.
        def sha(value):
            raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            return hashlib.sha256(raw.encode()).hexdigest()

        data = example_draft()
        item = data["items"][0]
        issued = sha(dict(job=JOB, scope_revision=data["scope_revision"], pay_item=item,
                          content=data["sources"][0]["sha256"]))
        keys = ("settings", "sources", "rates", "crews", "quotes", "facts", "conflicts")
        inputs = dict(issued={item["id"]: issued}, dependencies=sha({k: data[k] for k in keys}))
        for table in ("lines", "shared_costs"):
            row = data[table][0].copy()
            saved = row.pop("basis")
            self.assertEqual(saved, sha(dict(inputs=inputs, table=table, line=row)))

    def test_shared_cost_targets_and_table(self):
        data = example_draft()
        data["items"].append(dict(data["items"][0], id="10", number="10"))
        cost = data["shared_costs"][0]
        cost.update(items=["2", "10"], allocation="proportional")
        head = save(self.root, JOB, bind_costs(data), self.second)
        loaded = history(self.root, JOB, head)[-1]["data"]
        self.assertEqual(loaded["shared_costs"][0]["items"], ["2", "10"])
        for targets, reason in ((["2", "no-such-item"], "unknown_item"),
                                (["2", "2"], "duplicate_allocation"),
                                ([], "missing_allocations"), ("2", "missing_allocations"),
                                ([None], "missing_text")):
            invalid = changed(data, {"/shared_costs/0/items": targets})
            with self.subTest(targets=targets):
                with self.assertRaisesRegex(ValueError, reason):
                    price_basis(invalid, "shared_costs", invalid["shared_costs"][0])
                with self.assertRaisesRegex(ValueError, reason):
                    save(self.root, JOB, invalid, head)
        with self.assertRaisesRegex(ValueError, "line_shape"):
            price_basis(data, "lines", cost)
        with self.assertRaisesRegex(ValueError, "line_shape"):
            price_basis(data, "lines", dict(data["lines"][0], allocation="duplicate"))
        with self.assertRaisesRegex(ValueError, "ambiguous_shared_cost"):
            save(self.root, JOB, changed(data, {"/shared_costs/0/item": "2"}), head)
        moved = data["shared_costs"].pop()
        moved.pop("allocation")
        moved.pop("items")
        moved["item"] = "2"
        data["lines"].append(moved)
        with self.assertRaisesRegex(ValueError, "stale_basis"):
            save(self.root, JOB, data, head)

    def test_costs_require_known_units_and_quantities(self):
        for field in ("quantity", "unit"):
            data = example_draft()
            data["items"].append(dict(data["items"][0], id="10", number="10", **{field: None}))
            head = save(self.root, JOB, bind_costs(data), self.second)
            for path, value in (("/lines/0/item", "10"), ("/shared_costs/0/items", ["2", "10"])):
                with self.subTest(field=field, path=path), self.assertRaisesRegex(ValueError, "unpriced_item"):
                    save(self.root, JOB, changed(data, {path: value}), head)
            self.second = head

    def test_quote_range_and_use(self):
        data = example_draft()
        quote = data["quotes"][0]
        quote.update(status="answered", range=["9", "x", "1"])
        with self.assertRaises(ValueError):
            save(self.root, JOB, bind_costs(data), self.second)
        quote["range"] = data["rates"][0]["range"]
        data["lines"][0]["quote_id"] = quote["id"]
        with self.assertRaisesRegex(ValueError, "inactive_quote"):
            save(self.root, JOB, bind_costs(data), self.second)
        quote["status"] = "included"
        with self.assertRaisesRegex(ValueError, "missing_expiry"):
            save(self.root, JOB, bind_costs(data), self.second)
        quote["valid_until"] = "2031-02-04"
        head = save(self.root, JOB, bind_costs(data), self.second)
        self.assertEqual(history(self.root, JOB, head)[-1]["data"], data)
