"""Inputs that could hide a disagreement are refused (Astra's hunt on PR 20)."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from freebid.measure import MeasureError
from freebid.score import main, score
from tests.test_score_omit_open import curb, gate, make_run


class InputGuards(unittest.TestCase):
    def test_item_key_with_spaces_is_refused(self):
        runs = [make_run("job", "a", [curb(), gate("Gate", "1 gate")]),
                make_run("job", "b", [curb()])]
        runs[0]["items"][1]["item"] += " "
        with self.assertRaises(MeasureError) as caught:
            score(runs, omit={runs[0]["items"][1]["item"]: "padded"})
        self.assertEqual(caught.exception.code, "bad_choice")

    def test_omit_key_with_spaces_is_refused(self):
        runs = [make_run("job", "a", [curb()]), make_run("job", "b", [curb()])]
        with self.assertRaises(MeasureError) as caught:
            score(runs, omit={" item_5/open": "padded"})
        self.assertEqual(caught.exception.code, "bad_choice")

    def test_words_that_print_as_nothing_are_refused(self):
        """Astra's hunt on PR 23. Each prints as nothing, whatever its Unicode category."""
        for words in ("\u2800", "\u3164", "\uffa0", "\u115f\u1160", "\ufe0f", "\u034f", " \u0301 "):
            runs = [make_run("job", "a", [curb(), gate("Gate", words)]),
                    make_run("job", "b", [curb()])]
            runs[0]["items"][1]["words"] = words
            with self.subTest(ascii(words)), self.assertRaises(MeasureError) as caught:
                score(runs, omit={runs[0]["items"][1]["item"]: "a person settled it"})
            self.assertEqual(caught.exception.code, "bad_choice")
        for words in ("\ubb38", "cl\u00f4ture", "clo\u0302ture", "\u2116 3"):
            runs = [make_run("job", name, [dict(curb(), words=words)]) for name in "ab"]
            with self.subTest(words):
                self.assertTrue(score(runs)["same"])

    def test_a_field_given_twice_in_a_file_is_refused(self):
        run = json.dumps(make_run("job", "a", [curb(), gate("Gate", "1 gate")]))
        doubled = run[:-1] + ', "items": []}'
        with tempfile.TemporaryDirectory() as folder:
            first, second = os.path.join(folder, "a.json"), os.path.join(folder, "b.json")
            with open(first, "w", encoding="utf-8") as handle:
                handle.write(doubled)
            with open(second, "w", encoding="utf-8") as handle:
                json.dump(make_run("job", "b", [curb()]), handle)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main([first, second])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue()), {"error": "duplicate_field"})


if __name__ == "__main__":
    unittest.main()
