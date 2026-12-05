import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

from v2 import calculate_order_v2, process_orders

EXERCISE3_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXERCISE3_DIR.parent
V2_SCRIPT = EXERCISE3_DIR / "v2.py"
SAMPLE_V2 = EXERCISE3_DIR / "sample_v2.json"
V1_SCRIPT = REPO_ROOT / "exercise2" / "v1.py"

# Load v1 for regression tests to campare against v1
_v1_spec = importlib.util.spec_from_file_location("v1", V1_SCRIPT)
assert _v1_spec is not None and _v1_spec.loader is not None
_v1_module = importlib.util.module_from_spec(_v1_spec)
_v1_spec.loader.exec_module(_v1_module)
calculate_order_v1 = _v1_module.calculate_order_v1


def run_cli(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    """Run v2.py as a subprocess without raising on a non-zero exit code."""
    return subprocess.run(
        [sys.executable, str(V2_SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
    )


def expected(order_id, automatic_discount, shipping, total):
    return {
        "id": order_id,
        "automatic_discount": automatic_discount,
        "voucher_discount": 0,
        "shipping": shipping,
        "total": total,
    }


class TestCalculateOrderV2(unittest.TestCase):
    def test_sample_v2_fixture(self) -> None:
        with open(SAMPLE_V2, encoding="utf-8") as f:
            orders = json.load(f)
        self.assertEqual(
            process_orders(orders),
            [
                expected("S1", 0, 30000, 30000),
                expected("S2", 0, 30000, 30001),
                expected("S3", 0, 30000, 469999),
            ],
        )

    def test_discount_uses_eligible_not_subtotal(self) -> None:
        # subtotal > 440,000, but eligible == 440,000 => no discount
        self.assertEqual(
            calculate_order_v2(
                {"id": "E0", "subtotal": 900000, "eligible": 440000, "shipping": 25000}
            ),
            expected("E0", 0, 25000, 925000),
        )
        # eligible == 440,009 => 10% discount = 44,000 
        self.assertEqual(
            calculate_order_v2(
                {"id": "E1", "subtotal": 900000, "eligible": 440009, "shipping": 25000}
            ),
            expected("E1", 44000, 25000, 881000),
        )
        # eligible == 800,000 => cap at 75,000
        self.assertEqual(
            calculate_order_v2(
                {"id": "E2", "subtotal": 900000, "eligible": 800000, "shipping": 25000}
            ),
            expected("E2", 75000, 25000, 850000),
        )

    def test_discount_threshold_and_cap_follow_eligible(self) -> None:
        # Same subtotal (800,000) andonly eligible will change.
        cases = [
            ("T0", 440000, 0),      # = threshold => no discount
            ("T1", 440001, 44000),  # just above the threshold
            ("T2", 749999, 74999),  #  below the cap
            ("T3", 750000, 75000),  # = the cap
            ("T4", 750010, 75000),  # capped
        ]
        for order_id, eligible, discount in cases:
            with self.subTest(id=order_id):
                self.assertEqual(
                    calculate_order_v2(
                        {
                            "id": order_id,
                            "subtotal": 800000,
                            "eligible": eligible,
                            "shipping": 10000,
                        }
                    ),
                    expected(order_id, discount, 10000, 800000 - discount + 10000),
                )

    def test_free_shipping_and_total_use_full_subtotal(self) -> None:
        # subtotal >= 960,000 free shipping even when eligible == 0
        self.assertEqual(
            calculate_order_v2(
                {"id": "FS1", "subtotal": 960000, "eligible": 0, "shipping": 30000}
            ),
            expected("FS1", 0, 0, 960000),
        )
        # subtotal >= 960,000 with partial eligible 500,000
        self.assertEqual(
            calculate_order_v2(
                {"id": "FS2", "subtotal": 960000, "eligible": 500000, "shipping": 30000}
            ),
            expected("FS2", 50000, 0, 910000),
        )

    def test_free_shipping_boundary_is_independent_of_eligible(self) -> None:
        # eligible at the discount threshold, subtotal at the free-shipping line
        self.assertEqual(
            calculate_order_v2(
                {"id": "FB1", "subtotal": 960000, "eligible": 440000, "shipping": 30000}
            ),
            expected("FB1", 0, 0, 960000),
        )
        # one below the free-shipping line: shipping is still charged
        self.assertEqual(
            calculate_order_v2(
                {"id": "FB2", "subtotal": 959999, "eligible": 0, "shipping": 30000}
            ),
            expected("FB2", 0, 30000, 989999),
        )
        # large eligible does not unlock free shipping when subtotal is below the line
        self.assertEqual(
            calculate_order_v2(
                {"id": "FB3", "subtotal": 959999, "eligible": 959999, "shipping": 30000}
            ),
            expected("FB3", 75000, 30000, 914999),
        )

    def test_eligible_close_to_subtotal(self) -> None:
        # eligible == subtotal is valid
        self.assertEqual(
            calculate_order_v2(
                {"id": "N0", "subtotal": 500000, "eligible": 500000, "shipping": 20000}
            ),
            expected("N0", 50000, 20000, 470000),
        )
        # eligible == subtotal - 1 is valid
        self.assertEqual(
            calculate_order_v2(
                {"id": "N1", "subtotal": 500000, "eligible": 499999, "shipping": 20000}
            ),
            expected("N1", 49999, 20000, 470001),
        )

    def test_max_boundary(self) -> None:
        self.assertEqual(
            calculate_order_v2(
                {
                    "id": "MAX",
                    "subtotal": 1_000_000_000,
                    "eligible": 1_000_000_000,
                    "shipping": 1_000_000_000,
                    "note": "ignored",
                }
            ),
            expected("MAX", 75000, 0, 999_925_000),
        )

    def test_eligible_validation_and_zero_boundary(self) -> None:
        self.assertEqual(
            calculate_order_v2(
                {"id": "Z0", "subtotal": 0, "eligible": 0, "shipping": 0}
            ),
            expected("Z0", 0, 0, 0),
        )

        bad_cases = [
            {"id": "V1", "subtotal": 500000, "shipping": 20000},
            {"id": "V2", "subtotal": 500000, "eligible": None, "shipping": 20000},
            {"id": "V3", "subtotal": 500000, "eligible": True, "shipping": 20000},
            {"id": "V4", "subtotal": 500000, "eligible": False, "shipping": 20000},
            {"id": "V5", "subtotal": 500000, "eligible": 100.0, "shipping": 20000},
            {"id": "V6", "subtotal": 500000, "eligible": "100", "shipping": 20000},
            {"id": "V7", "subtotal": 500000, "eligible": -1, "shipping": 20000},
            {"id": "V8", "subtotal": 500000, "eligible": 500001, "shipping": 20000},
            {"id": "V9", "subtotal": 0, "eligible": 1, "shipping": 0},
            {
                "id": "V10",
                "subtotal": 1_000_000_000,
                "eligible": 1_000_000_001,
                "shipping": 0,
            },
        ]
        for case in bad_cases:
            with self.subTest(id=case["id"]):
                self.assertEqual(
                    calculate_order_v2(case),
                    {"id": case["id"], "error": "INVALID_INPUT"},
                )

    def test_invalid_subtotal_or_shipping_with_valid_eligible(self) -> None:
        bad_cases = [
            {"id": "W1", "subtotal": "500000", "eligible": 0, "shipping": 0},
            {"id": "W2", "subtotal": None, "eligible": 0, "shipping": 0},
            {"id": "W3", "subtotal": 500000, "eligible": 0, "shipping": "0"},
            {"id": "W4", "subtotal": 960000, "eligible": 0, "shipping": -1},
            {"id": "W5", "subtotal": 500000.0, "eligible": 0, "shipping": 0},
        ]
        for case in bad_cases:
            with self.subTest(id=case["id"]):
                self.assertEqual(
                    calculate_order_v2(case),
                    {"id": case["id"], "error": "INVALID_INPUT"},
                )

    def test_nan_and_infinity_rejected(self) -> None:
        # Python's json module accepts NaN / Infinity and parses them as float.
        orders = json.loads(
            '[{"id": "N1", "subtotal": 100, "eligible": NaN, "shipping": 0},'
            ' {"id": "N2", "subtotal": NaN, "eligible": 0, "shipping": 0},'
            ' {"id": "N3", "subtotal": 100, "eligible": 0, "shipping": Infinity}]'
        )
        self.assertEqual(
            process_orders(orders),
            [
                {"id": "N1", "error": "INVALID_INPUT"},
                {"id": "N2", "error": "INVALID_INPUT"},
                {"id": "N3", "error": "INVALID_INPUT"},
            ],
        )

    def test_non_dict_elements_rejected(self) -> None:
        # Assumption: an element that is not an object has no usable id => id is null.
        for bad in [5, None, "abc", [], [1, 2], 1.5, True]:
            with self.subTest(element=repr(bad)):
                self.assertEqual(
                    calculate_order_v2(bad),
                    {"id": None, "error": "INVALID_INPUT"},
                )

    def test_missing_empty_or_non_string_id_rejected(self) -> None:
        # Assumption: the raw id value is echoed back so a missing id will become null.
        base = {"subtotal": 1000, "eligible": 1000, "shipping": 0}
        cases = [
            ({**base}, None),
            ({"id": "", **base}, ""),
            ({"id": 123, **base}, 123),
            ({"id": None, **base}, None),
            ({"id": ["a"], **base}, ["a"]),
        ]
        for order, expected_id in cases:
            with self.subTest(order=repr(order)):
                self.assertEqual(
                    calculate_order_v2(order),
                    {"id": expected_id, "error": "INVALID_INPUT"},
                )

    def test_empty_array(self) -> None:
        self.assertEqual(process_orders([]), [])

    def test_regression_matches_v1_when_eligible_equals_subtotal(self) -> None:
        subtotals = [
            0,
            1,
            439999,
            440000,
            440001,
            440009,
            749999,
            750000,
            750010,
            959999,
            960000,
            1_000_000_000,
        ]
        shippings = [0, 1, 35000, 1_000_000_000]
        for idx, subtotal in enumerate(subtotals):
            for shipping in shippings:
                v1_case = {"id": f"R{idx}", "subtotal": subtotal, "shipping": shipping}
                v2_case = {**v1_case, "eligible": subtotal}
                with self.subTest(subtotal=subtotal, shipping=shipping):
                    self.assertEqual(
                        calculate_order_v2(v2_case),
                        calculate_order_v1(v1_case),
                    )

        # Invalid subtotal/shipping also match v1 error response
        invalid_v1_cases = [
            {"id": "IR1", "subtotal": True, "shipping": 0},
            {"id": "IR2", "subtotal": -1, "shipping": 0},
            {"id": "IR3", "subtotal": 960000, "shipping": "0"},
            {"id": "IR4", "subtotal": 1_000_000_001, "shipping": 0},
        ]
        for v1_case in invalid_v1_cases:
            v2_case = {**v1_case, "eligible": 0}
            with self.subTest(id=v1_case["id"]):
                self.assertEqual(
                    calculate_order_v2(v2_case),
                    calculate_order_v1(v1_case),
                )

    def test_batch_isolation_keeps_order_after_errors(self) -> None:
        batch = [
            {"id": "OK1", "subtotal": 960000, "eligible": 500000, "shipping": 30000},
            {"id": "ERR1", "subtotal": 500000, "eligible": 600000, "shipping": 30000},
            5,
            {"id": "OK2", "subtotal": 600000, "eligible": 600000, "shipping": 20000},
        ]
        self.assertEqual(
            process_orders(batch),
            [
                expected("OK1", 50000, 0, 910000),
                {"id": "ERR1", "error": "INVALID_INPUT"},
                {"id": None, "error": "INVALID_INPUT"},
                expected("OK2", 60000, 20000, 560000),
            ],
        )

class TestCli(unittest.TestCase):
    def test_cli_file_and_stdin_modes(self) -> None:
        file_run = run_cli(str(SAMPLE_V2))
        stdin_run = run_cli(stdin=SAMPLE_V2.read_text(encoding="utf-8"))
        self.assertEqual(file_run.returncode, 0)
        self.assertEqual(stdin_run.returncode, 0)
        self.assertEqual(json.loads(file_run.stdout), json.loads(stdin_run.stdout))
        self.assertEqual(len(json.loads(file_run.stdout)), 3)

    def test_cli_empty_array_prints_empty_array(self) -> None:
        run = run_cli(stdin="[]")
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), [])

    def test_cli_root_not_array_fails_cleanly(self) -> None:
        payloads = [
            '{"id": "X", "subtotal": 1, "eligible": 1, "shipping": 0}',
            "5",
            "null",
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                run = run_cli(stdin=payload)
                self.assertEqual(run.returncode, 1)
                self.assertEqual(run.stdout, "")
                self.assertIn("must be an array", run.stderr)
                self.assertNotIn("Traceback", run.stderr)

    def test_cli_invalid_json_fails_cleanly(self) -> None:
        run = run_cli(stdin="[{not json")
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, "")
        self.assertIn("cannot read input", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_cli_missing_file_fails_cleanly(self) -> None:
        run = run_cli(str(EXERCISE3_DIR / "does_not_exist.json"))
        self.assertEqual(run.returncode, 1)
        self.assertIn("cannot read input", run.stderr)
        self.assertNotIn("Traceback", run.stderr)


if __name__ == "__main__":
    unittest.main()