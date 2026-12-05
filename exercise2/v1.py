import json
import sys
from typing import Any

MAX_AMOUNT = 1_000_000_000
DISCOUNT_THRESHOLD = 440_000
DISCOUNT_PERCENT = 10
MAX_AUTOMATIC_DISCOUNT = 75_000
FREE_SHIPPING_THRESHOLD = 960_000


def is_valid_amount(value: Any) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= MAX_AMOUNT
    )


def calculate_order_v1(order: Any) -> dict[str, Any]:
    if not isinstance(order, dict):
        return {"id": None, "error": "INVALID_INPUT"}

    order_id = order.get("id")
    if not isinstance(order_id, str) or not order_id:
        return {"id": order_id, "error": "INVALID_INPUT"}

    subtotal = order.get("subtotal")
    shipping_input = order.get("shipping")
    if not is_valid_amount(subtotal) or not is_valid_amount(shipping_input):
        return {"id": order_id, "error": "INVALID_INPUT"}

    automatic_discount = 0
    if subtotal > DISCOUNT_THRESHOLD:
        automatic_discount = min(
            (subtotal * DISCOUNT_PERCENT) // 100,
            MAX_AUTOMATIC_DISCOUNT,
        )

    voucher_discount = 0
    shipping = 0 if subtotal >= FREE_SHIPPING_THRESHOLD else shipping_input
    total = subtotal - automatic_discount - voucher_discount + shipping

    return {
        "id": order_id,
        "automatic_discount": automatic_discount,
        "voucher_discount": voucher_discount,
        "shipping": shipping,
        "total": total,
    }


def process_orders(orders: list[Any]) -> list[dict[str, Any]]:
    return [calculate_order_v1(order) for order in orders]


def main(argv: list[str]) -> int:
    """Read a JSON array from file path arg or stdin and print JSON results.

    Returns 0 on success, 1 if the input cannot be read or is not an array
    (message goes to stderr, nothing is printed to stdout).
    """
    try:
        if len(argv) > 1:
            with open(argv[1], encoding="utf-8") as f:
                rows = json.load(f)
        else:
            rows = json.load(sys.stdin)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error: cannot read input: {exc}", file=sys.stderr)
        return 1

    if not isinstance(rows, list):
        print("Error: input JSON root must be an array.", file=sys.stderr)
        return 1

    print(json.dumps(process_orders(rows), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))