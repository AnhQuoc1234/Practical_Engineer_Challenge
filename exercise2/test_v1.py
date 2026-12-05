import json
import subprocess
import sys
import unittest
from pathlib import Path

from v1 import calculate_order_v1, process_orders

EXERCISE2_DIR = Path(__file__).resolve().parent
V1_SCRIPT = EXERCISE2_DIR / "v1.py"
SAMPLE_V1 = EXERCISE2_DIR / "sample_v1.json"


def run_cli(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    """Run v1.py as a subprocess without raising on a non-zero exit code."""
    return subprocess.run(
        [sys.executable, str(V1_SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
    )


class TestCalculateOrderV1(unittest.TestCase):
    def test_sample_v1_fixture(self) -> None:
        with open(SAMPLE_V1, encoding="utf-8") as f:
            orders = json.load(f)
        self.assertEqual(
            process_orders(orders),
            [
                {
                    "id": "S1",
                    "automatic_discount": 0,
                    "voucher_discount": 0,
                    "shipping": 30000,
                    "total": 30000,
                },
                {
                    "id": "S2",
                    "automatic_discount": 0,
                    "voucher_discount": 0,
                    "shipping": 30000,
                    "total": 30001,
                },
                {
                    "id": "S3",
                    "automatic_discount": 0,
                    "voucher_discount": 0,
                    "shipping": 30000,
                    "total": 469999,
                },
            ],
        )

    def test_discount_threshold_and_floor(self) -> None:
        # Exactly 440,000 => no discount
        self.assertEqual(
            calculate_order_v1({"id": "D0", "subtotal": 440000, "shipping": 25000}),
            {
                "id": "D0",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 25000,
                "total": 465000,
            },
        )
        # From 440,001 => 10% discount = 44,000
        self.assertEqual(
            calculate_order_v1({"id": "D1", "subtotal": 440001, "shipping": 25000}),
            {
                "id": "D1",
                "automatic_discount": 44000,
                "voucher_discount": 0,
                "shipping": 25000,
                "total": 421001,
            },
        )
        # 440,009 -> 10% discount = 44,000 (rounded down, not up)
        self.assertEqual(
            calculate_order_v1({"id": "D2", "subtotal": 440009, "shipping": 25000}),
            {
                "id": "D2",
                "automatic_discount": 44000,
                "voucher_discount": 0,
                "shipping": 25000,
                "total": 421009,
            },
        )

    def test_discount_cap_and_shipping_excluded_from_discount(self) -> None:
        # 749,999 => 10% = 74,999 (still below the cap)
        self.assertEqual(
            calculate_order_v1({"id": "C0", "subtotal": 749999, "shipping": 30000}),
            {
                "id": "C0",
                "automatic_discount": 74999,
                "voucher_discount": 0,
                "shipping": 30000,
                "total": 705000,
            },
        )
        # 750,000 => 10% = 75,000 (exactly the cap)
        self.assertEqual(
            calculate_order_v1({"id": "C1", "subtotal": 750000, "shipping": 50000}),
            {
                "id": "C1",
                "automatic_discount": 75000,
                "voucher_discount": 0,
                "shipping": 50000,
                "total": 725000,
            },
        )
        # 750,010 => 10% = 75,001 but capped at 75,000; shipping is not discounted
        self.assertEqual(
            calculate_order_v1({"id": "C2", "subtotal": 750010, "shipping": 50000}),
            {
                "id": "C2",
                "automatic_discount": 75000,
                "voucher_discount": 0,
                "shipping": 50000,
                "total": 725010,
            },
        )

    def test_free_shipping_uses_pre_discount_subtotal(self) -> None:
        # 959,999 -> shipping still charged
        self.assertEqual(
            calculate_order_v1({"id": "F0", "subtotal": 959999, "shipping": 40000}),
            {
                "id": "F0",
                "automatic_discount": 75000,
                "voucher_discount": 0,
                "shipping": 40000,
                "total": 924999,
            },
        )
        # 960,000 => free shipping, even though 960,000 - 75,000 = 885,000 < 960,000
        self.assertEqual(
            calculate_order_v1({"id": "F1", "subtotal": 960000, "shipping": 40000}),
            {
                "id": "F1",
                "automatic_discount": 75000,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 885000,
            },
        )

    def test_zero_subtotal_and_zero_shipping_is_valid(self) -> None:
        self.assertEqual(
            calculate_order_v1({"id": "Z", "subtotal": 0, "shipping": 0}),
            {
                "id": "Z",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 0,
            },
        )

    def test_max_boundary_and_extra_fields_ignored(self) -> None:
        self.assertEqual(
            calculate_order_v1(
                {
                    "id": "MAX",
                    "subtotal": 1_000_000_000,
                    "shipping": 1_000_000_000,
                    "voucher": "PROMO50",
                    "note": "ignored",
                }
            ),
            {
                "id": "MAX",
                "automatic_discount": 75000,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 999_925_000,
            },
        )

    def test_invalid_inputs_rejected(self) -> None:
        bad_cases = [
            {"id": "B1", "subtotal": True, "shipping": 0},
            {"id": "B2", "subtotal": 1000, "shipping": False},
            {"id": "B3", "subtotal": "1000", "shipping": 0},
            {"id": "B4", "subtotal": 1000, "shipping": None},
            {"id": "B5", "subtotal": 1000.0, "shipping": 0},
            {"id": "B6", "subtotal": 1000, "shipping": 10.5},
            {"id": "B7", "subtotal": -1, "shipping": 0},
            {"id": "B8", "subtotal": 960000, "shipping": -1},
            {"id": "B9", "subtotal": 1_000_000_001, "shipping": 0},
            {"id": "B10", "subtotal": 0, "shipping": 1_000_000_001},
            {"id": "B11", "subtotal": 0},
            {"id": "B12", "shipping": 0},
        ]
        for case in bad_cases:
            with self.subTest(id=case["id"]):
                self.assertEqual(
                    calculate_order_v1(case),
                    {"id": case["id"], "error": "INVALID_INPUT"},
                )

    def test_nan_and_infinity_rejected(self) -> None:
        # Python's json module accepts NaN / Infinity and parses them as float.
        orders = json.loads(
            '[{"id": "N1", "subtotal": NaN, "shipping": 0},'
            ' {"id": "N2", "subtotal": 0, "shipping": Infinity},'
            ' {"id": "N3", "subtotal": -Infinity, "shipping": 0}]'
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
                    calculate_order_v1(bad),
                    {"id": None, "error": "INVALID_INPUT"},
                )

    def test_missing_empty_or_non_string_id_rejected(self) -> None:
        # Assumption: the raw id value is echoed back so a missing id becomes null.
        cases = [
            ({"subtotal": 1000, "shipping": 0}, None),
            ({"id": "", "subtotal": 1000, "shipping": 0}, ""),
            ({"id": 123, "subtotal": 1000, "shipping": 0}, 123),
            ({"id": None, "subtotal": 1000, "shipping": 0}, None),
            ({"id": ["a"], "subtotal": 1000, "shipping": 0}, ["a"]),
        ]
        for order, expected_id in cases:
            with self.subTest(order=repr(order)):
                self.assertEqual(
                    calculate_order_v1(order),
                    {"id": expected_id, "error": "INVALID_INPUT"},
                )

    def test_empty_array(self) -> None:
        self.assertEqual(process_orders([]), [])

    def test_duplicate_ids_are_processed_independently(self) -> None:
        # Assumption: ids are unique per the spec so     duplicates are not detected.
        result = process_orders(
            [
                {"id": "DUP", "subtotal": 1000, "shipping": 0},
                {"id": "DUP", "subtotal": 2000, "shipping": 0},
            ]
        )
        self.assertEqual([r["total"] for r in result], [1000, 2000])

    def test_batch_isolation_keeps_processing_after_errors(self) -> None:
        batch = [
            {"id": "OK1", "subtotal": 500000, "shipping": 20000},
            {"id": "ERR1", "subtotal": "500000", "shipping": 20000},
            {"id": "OK2", "subtotal": 960000, "shipping": 30000},
        ]
        self.assertEqual(
            process_orders(batch),
            [
                {
                    "id": "OK1",
                    "automatic_discount": 50000,
                    "voucher_discount": 0,
                    "shipping": 20000,
                    "total": 470000,
                },
                {"id": "ERR1", "error": "INVALID_INPUT"},
                {
                    "id": "OK2",
                    "automatic_discount": 75000,
                    "voucher_discount": 0,
                    "shipping": 0,
                    "total": 885000,
                },
            ],
        )

    def test_batch_with_non_dict_elements_keeps_order_and_length(self) -> None:
        batch = [
            {"id": "A", "subtotal": 1000, "shipping": 0},
            5,
            None,
            {"id": "B", "subtotal": 2000, "shipping": 0},
        ]
        result = process_orders(batch)
        self.assertEqual(len(result), 4)
        self.assertEqual(result[0]["id"], "A")
        self.assertEqual(result[1], {"id": None, "error": "INVALID_INPUT"})
        self.assertEqual(result[2], {"id": None, "error": "INVALID_INPUT"})
        self.assertEqual(result[3]["id"], "B")


class TestCli(unittest.TestCase):
    def test_cli_file_and_stdin_modes(self) -> None:
        file_run = run_cli(str(SAMPLE_V1))
        stdin_run = run_cli(stdin=SAMPLE_V1.read_text(encoding="utf-8"))
        self.assertEqual(file_run.returncode, 0)
        self.assertEqual(stdin_run.returncode, 0)
        self.assertEqual(json.loads(file_run.stdout), json.loads(stdin_run.stdout))
        self.assertEqual(len(json.loads(file_run.stdout)), 3)

    def test_cli_empty_array_prints_empty_array(self) -> None:
        run = run_cli(stdin="[]")
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), [])

    def test_cli_root_not_array_fails_cleanly(self) -> None:
        for payload in ['{"id": "X", "subtotal": 1, "shipping": 0}', "5", "null"]:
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
        run = run_cli(str(EXERCISE2_DIR / "does_not_exist.json"))
        self.assertEqual(run.returncode, 1)
        self.assertIn("cannot read input", run.stderr)
        self.assertNotIn("Traceback", run.stderr)


if __name__ == "__main__":
    unittest.main()
