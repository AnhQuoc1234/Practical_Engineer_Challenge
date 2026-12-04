"""Automated tests for checkout pricing CLI v2."""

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

_v1_spec = importlib.util.spec_from_file_location("v1", V1_SCRIPT)
assert _v1_spec is not None and _v1_spec.loader is not None
_v1_module = importlib.util.module_from_spec(_v1_spec)
_v1_spec.loader.exec_module(_v1_module)
calculate_order_v1 = _v1_module.calculate_order_v1


class TestCalculateOrderV2(unittest.TestCase):
    def test_sample_v2_fixture(self) -> None:
        with open(SAMPLE_V2, encoding="utf-8") as f:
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

    def test_discount_uses_eligible_not_subtotal(self) -> None:
        # subtotal > 440,000, but eligible == 440,000 -> no discount
        self.assertEqual(
            calculate_order_v2(
                {
                    "id": "E0",
                    "subtotal": 900000,
                    "eligible": 440000,
                    "shipping": 25000,
                }
            ),
            {
                "id": "E0",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 25000,
                "total": 925000,
            },
        )
        # eligible == 440,009 => 10% discount = 44,000
        self.assertEqual(
            calculate_order_v2(
                {
                    "id": "E1",
                    "subtotal": 900000,
                    "eligible": 440009,
                    "shipping": 25000,
                }
            ),
            {
                "id": "E1",
                "automatic_discount": 44000,
                "voucher_discount": 0,
                "shipping": 25000,
                "total": 881000,
            },
        )
        # eligible == 800,000 => cap at 75,000
        self.assertEqual(
            calculate_order_v2(
                {
                    "id": "E2",
                    "subtotal": 900000,
                    "eligible": 800000,
                    "shipping": 25000,
                }
            ),
            {
                "id": "E2",
                "automatic_discount": 75000,
                "voucher_discount": 0,
                "shipping": 25000,
                "total": 850000,
            },
        )

    def test_free_shipping_and_total_use_full_subtotal(self) -> None:
        # subtotal >= 960,000 free shipping even when eligible == 0
        self.assertEqual(
            calculate_order_v2(
                {
                    "id": "FS1",
                    "subtotal": 960000,
                    "eligible": 0,
                    "shipping": 30000,
                }
            ),
            {
                "id": "FS1",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 960000,
            },
        )
        # subtotal >= 960,000 with partial eligible 500,000
        self.assertEqual(
            calculate_order_v2(
                {
                    "id": "FS2",
                    "subtotal": 960000,
                    "eligible": 500000,
                    "shipping": 30000,
                }
            ),
            {
                "id": "FS2",
                "automatic_discount": 50000,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 910000,
            },
        )

    def test_eligible_validation_and_zero_boundary(self) -> None:
        self.assertEqual(
            calculate_order_v2(
                {"id": "Z0", "subtotal": 0, "eligible": 0, "shipping": 0}
            ),
            {
                "id": "Z0",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 0,
            },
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
        ]
        for case in bad_cases:
            with self.subTest(id=case["id"]):
                self.assertEqual(
                    calculate_order_v2(case),
                    {"id": case["id"], "error": "INVALID_INPUT"},
                )

    def test_regression_matches_v1_when_eligible_equals_subtotal(self) -> None:
        subtotals = [
            0,
            1,
            439999,
            440000,
            440001,
            440009,
            750000,
            750010,
            959999,
            960000,
            1_000_000_000,
        ]
        for idx, subtotal in enumerate(subtotals):
            v1_case = {"id": f"R{idx}", "subtotal": subtotal, "shipping": 35000}
            v2_case = {**v1_case, "eligible": subtotal}
            with self.subTest(subtotal=subtotal):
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

    def test_batch_isolation_and_cli_modes(self) -> None:
        batch = [
            {"id": "OK1", "subtotal": 960000, "eligible": 500000, "shipping": 30000},
            {"id": "ERR1", "subtotal": 500000, "eligible": 600000, "shipping": 30000},
            {"id": "OK2", "subtotal": 600000, "eligible": 600000, "shipping": 20000},
        ]
        self.assertEqual(
            process_orders(batch),
            [
                {
                    "id": "OK1",
                    "automatic_discount": 50000,
                    "voucher_discount": 0,
                    "shipping": 0,
                    "total": 910000,
                },
                {"id": "ERR1", "error": "INVALID_INPUT"},
                {
                    "id": "OK2",
                    "automatic_discount": 60000,
                    "voucher_discount": 0,
                    "shipping": 20000,
                    "total": 560000,
                },
            ],
        )

        file_run = subprocess.run(
            [sys.executable, str(V2_SCRIPT), str(SAMPLE_V2)],
            capture_output=True,
            text=True,
            check=True,
        )
        stdin_run = subprocess.run(
            [sys.executable, str(V2_SCRIPT)],
            input=SAMPLE_V2.read_text(encoding="utf-8"),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(file_run.stdout), json.loads(stdin_run.stdout))
        self.assertEqual(len(json.loads(file_run.stdout)), 3)


if __name__ == "__main__":
    unittest.main()
