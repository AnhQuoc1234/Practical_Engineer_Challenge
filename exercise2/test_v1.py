import json
import subprocess
import sys
import unittest
from pathlib import Path

from v1 import calculate_order_v1, process_orders

EXERCISE2_DIR = Path(__file__).resolve().parent
V1_SCRIPT = EXERCISE2_DIR / "v1.py"
SAMPLE_V1 = EXERCISE2_DIR / "sample_v1.json"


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
        # From 40,001 => 10% discount = 44,000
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
        # 440,009 -> 10% discount = 44,000 (not rounded up)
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
        # From 750,000 => 10% discount = 75,000 discount (exact cap)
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
        # From 750,010 => 10% discount = 75,001 but cap at 75,000 and shipping not discounted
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
        # From 959,999 -> shipping still charge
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
        # From 960,000 => free shipping even 960,000 - 75,000 = 885,000 < 960,000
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

    def test_cli_file_and_stdin_modes(self) -> None:
        file_run = subprocess.run(
            [sys.executable, str(V1_SCRIPT), str(SAMPLE_V1)],
            capture_output=True,
            text=True,
            check=True,
        )
        stdin_payload = SAMPLE_V1.read_text(encoding="utf-8")
        stdin_run = subprocess.run(
            [sys.executable, str(V1_SCRIPT)],
            input=stdin_payload,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(file_run.stdout), json.loads(stdin_run.stdout))
        self.assertEqual(len(json.loads(file_run.stdout)), 3)


if __name__ == "__main__":
    unittest.main()
