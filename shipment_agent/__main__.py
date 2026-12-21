import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .agent import Manifest, ShipmentArgs, baseline, run_agent


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect a synthetic shipment and its recovery policy.")
    parser.add_argument("mode", choices=("baseline", "agent", "benchmark"))
    parser.add_argument("shipment_id", nargs="?")
    parser.add_argument("--max-calls", type=int, default=2)
    args = parser.parse_args()
    if args.max_calls < 1:
        parser.error("--max-calls must be positive")

    data_root = Path(__file__).resolve().parents[1] / "data"
    data = Manifest.model_validate_json((data_root / "manifest.json").read_bytes())
    if args.mode == "benchmark":
        if args.shipment_id is not None:
            parser.error("benchmark takes no shipment ID")
        cases = json.loads((data_root / "cases.json").read_text(encoding="utf-8"))
        for name, execute in (("baseline", baseline), ("agent", run_agent)):
            passes = 0
            for case in cases:
                outcome = execute(case["shipment_id"], data)
                passed = (
                    outcome.status == case["status"]
                    and list(outcome.evidence) == case["evidence"]
                    and case["required_text"] in outcome.message
                )
                print(f"{name:8} {case['name']:17} {'PASS' if passed else 'FAIL'}")
                passes += passed
            print(f"{name}: {passes}/{len(cases)} passed")
        return

    if args.shipment_id is None:
        parser.error("shipment ID is required in baseline or agent mode")
    try:
        ShipmentArgs(shipment_id=args.shipment_id)
    except ValueError:
        parser.error("shipment ID must have the format SHP-2048")
    outcome = (
        baseline(args.shipment_id, data)
        if args.mode == "baseline"
        else run_agent(args.shipment_id, data, max_calls=args.max_calls)
    )
    print(json.dumps(asdict(outcome), indent=2))


if __name__ == "__main__":
    main()
