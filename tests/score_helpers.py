"""Build independent inputs for the scoring tests."""


def make_item(item, *, words="Work item", unit="m", quantity="10",
              kind="measured", sheet="C-1", sum_text="10"):
    return {
        "item": item,
        "words": words,
        "unit": unit,
        "quantity": quantity,
        "kind": kind,
        "sheet": sheet,
        "sum": sum_text,
    }


def make_run(job, run_name, items, *, open_notes=()):
    return {
        "job": job,
        "run": run_name,
        "item_list": "printed",
        "items": list(items),
        "coverage": [],
        "open": list(open_notes),
    }
