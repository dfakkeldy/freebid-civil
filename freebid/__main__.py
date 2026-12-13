"""Run three fictional quotes. The calculator sees only the inputs."""

import json
from pathlib import Path

from .estimate import calculate, display


def main():
    path = Path(__file__).resolve().parents[1] / "tests" / "section_p.json"
    inputs = {case["id"]: case["inputs"] for case in
              json.loads(path.read_text(encoding="utf-8"))["worked_examples"]}
    print("Brook Crossing  /  fictional estimate in CAD before tax")
    print("1,200 m³ of excavation and 20 m of pipe\n")
    for key, label in (("brook.v15_haul", "Fixed truck charge"),
                       ("brook.v16_fee_up_one_dollar", "Disposal up $1 per load"),
                       ("final_trip.hourly_offer", "Hourly trucks with overtime")):
        result = calculate(inputs[key])
        line = next(r for r in result["lines"] if r["allocation_id"] == "haul-17")
        print(label)
        print("  Haul cost", display(line["direct_cost"]), " ·  Offer per m³", display(line["offered_rate"]))
        print("  Haul extension", display(line["extension"]), " ·  With pipe", display(result["totals"]["bid_total"]))
        print("  Rounding variance", line["variance"], " ·  Review required")
        if any(s["type"] == "loss_acknowledgement" for s in result["signoffs"]):
            print("  The haul offer is below cost. Acknowledge the loss separately.")
        print()


if __name__ == "__main__":
    main()
