import unittest
from pathlib import Path

from shipment_agent.agent import Call, Manifest, baseline, run_agent, scripted_planner


DATA = Manifest.model_validate_json(
    (Path(__file__).resolve().parents[1] / "data" / "manifest.json").read_bytes()
)


class ShipmentAgentTests(unittest.TestCase):
    def test_baseline_omits_recovery_policy(self):
        result = baseline("SHP-2048", DATA)
        self.assertEqual(result.evidence, ("SCAN-81244",))
        self.assertEqual(result.message, "Held at Pune.")

    def test_second_call_uses_observed_hold_cause(self):
        result = run_agent("SHP-2048", DATA)
        self.assertEqual(result.evidence, ("SCAN-81244", "OPS-07"))
        self.assertIn("next sort window", result.message)
        self.assertEqual(result.trace, ("call-1:lookup_shipment", "call-2:lookup_policy"))

    def test_in_transit_finishes_after_first_call(self):
        result = run_agent("SHP-2051", DATA)
        self.assertEqual(result.status, "answer")
        self.assertEqual(result.trace, ("call-1:lookup_shipment",))

    def test_missing_policy_hands_off_with_scan(self):
        result = run_agent("SHP-2086", DATA)
        self.assertEqual(result.status, "handoff")
        self.assertEqual(result.evidence, ("SCAN-81271",))

    def test_unknown_record_has_no_evidence(self):
        result = run_agent("SHP-9999", DATA)
        self.assertEqual((result.status, result.evidence), ("handoff", ()))

    def test_budget_prevents_second_dispatch(self):
        result = run_agent("SHP-2048", DATA, max_calls=1)
        self.assertEqual(result.message, "Tool call budget exhausted.")
        self.assertEqual(result.trace, ("call-1:lookup_shipment",))

    def test_unknown_tool_and_bad_argument_shape_are_rejected(self):
        cases = [
            (Call("test", "schedule_pickup", {}), "Tool call rejected (unknown_tool)."),
            (Call("test", "lookup_shipment", {"shipment_id": 2048}), "Invalid tool arguments."),
            (Call("test", "lookup_shipment", {"shipment_id": "SHP-2048", "hub": "Pune"}), "Invalid tool arguments."),
        ]
        for call, expected in cases:
            with self.subTest(call=call):
                result = run_agent("SHP-2048", DATA, lambda *_: call)
                self.assertEqual((result.status, result.message, result.trace), ("handoff", expected, ()))

    def test_other_shipment_is_outside_request(self):
        call = Call("test", "lookup_shipment", {"shipment_id": "SHP-2051"})
        result = run_agent("SHP-2048", DATA, lambda *_: call)
        self.assertEqual(result.message, "Tool call rejected (shipment_outside_request).")

    def test_policy_call_must_match_the_observed_cause(self):
        def wrong_policy(shipment_id, observations):
            if not observations:
                return scripted_planner(shipment_id, observations)
            return Call("call-2", "lookup_policy", {"cause": "weather_hold"})

        result = run_agent("SHP-2048", DATA, wrong_policy)
        self.assertEqual(result.message, "Tool call rejected (policy_without_matching_hold).")

    def test_duplicate_call_id_is_rejected(self):
        call = Call("call-1", "lookup_shipment", {"shipment_id": "SHP-2048"})
        result = run_agent("SHP-2048", DATA, lambda *_: call)
        self.assertEqual(result.message, "Missing or repeated tool call ID.")


if __name__ == "__main__":
    unittest.main()
