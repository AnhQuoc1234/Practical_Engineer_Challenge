# Assessment A02
This repository contains my solution to the three exercises of assessment A02.

| Exercise | Topic | Status |
|---|---|---|
| 1 | Clean `orders.csv`, reconcile the revenue report | Done |
| 2 | Checkout pricing CLI, version v1 | Done |
| 3 | Checkout pricing CLI, version v2 (adds `eligible`) | Done |

## Repository layout

```
Practical_Engineer_Challenge/
├── README.md
├── DE_BAI.docx / DE_BAI.md    # the assessment brief
├── orders.csv                 # raw input data for Exercise 1
├── report.txt                 # Exercise 1 written report
├── exercise1/
│   ├── clean.csv              # 20 valid orders
│   ├── excluded.csv           # 30 excluded rows with reasons
│   └── summary.json           # totals
├── exercise2/
│   ├── starter.py             # starter provided in the brief (not used as is)
│   ├── v1.py                  # v1 CLI + pricing logic
│   ├── test_v1.py             # automated tests (19)
│   ├── sample_v1.json         # input sample
│   ├── output_v1.json         # actual output on the sample
│   └── test_results_v1.txt    # actual test run log
└── exercise3/
    ├── v2.py                  # v2 CLI + pricing logic
    ├── test_v2.py             # automated tests (20), includes v1 regression
    ├── sample_v2.json         # input sample
    ├── output_v2.json         # actual output on the sample
    └── test_results_v2.txt    # actual test run log
```

`exercise3/test_v2.py` imports `exercise2/v1.py` by path for the regression
tests, so the `exercise2/` and `exercise3/` folders must stay side by side.

## Requirements

- Python 3.10 or newer (developed and tested with Python 3.12.3).
- Standard library only. No packages to install. Tests use `unittest`.

All commands below are run from the `Practical_Engineer_Challenge/` folder (the one that contains `exercise1/`, `exercise2/` and `exercise3/`).

---

## Exercise 1: Data cleaning and report review

**Input:** `orders.csv` in the project folder (50 data rows, lines 2 to 51; line 1 is the header).

**Rules applied.** Only `COMPLETED` orders count. For each `order_id` the first
row is kept. A row gets exactly one exclusion reason, checked in this order:

1. `DUPLICATE`: `order_id` already seen earlier in the file
2. `STATUS`: status is not `COMPLETED`
3. `MISSING_AMOUNT`: amount is empty
4. `NEGATIVE_AMOUNT`: amount is below 0
5. `CURRENCY`: currency is not `VND` or `USD`

`USD` amounts are converted at **1 USD = 24,200 VND**. An amount of 0 is valid
and is kept.

**Results**

| Item | Value |
|---|---|
| Valid orders | 20 |
| Excluded rows | 30 |
| `STATUS` (PENDING 8, REFUNDED 7, CANCELLED 7) | 22 |
| `DUPLICATE` (rows 26, 38, 41, 45, 47) | 5 |
| `MISSING_AMOUNT` (row 21, O012) | 1 |
| `NEGATIVE_AMOUNT` (row 28, O018) | 1 |
| `CURRENCY` (row 48, O024, EUR) | 1 |
| Corrected revenue | 9,672,400 VND |
| Highest revenue customer | C07, 2,002,400 VND |

The written report (`report.txt`) covers the summary, the errors a naive sum
would make, why profit and budget cannot be decided from this file, and the
reconciliation method.

**How the results were checked**

- 20 rows in `exercise1/clean.csv` plus 30 rows in `exercise1/excluded.csv` equal the 50 data rows
  of `orders.csv`, with no overlap and no gaps.
- Sum of `revenue_vnd` in `exercise1/clean.csv` equals `exercise1/summary.json` `revenue_vnd` and
  equals the sum of `revenue_by_customer`: 9,672,400 VND.
- Edge cases checked by hand: row 4 (O030 = 0) is kept; row 23 (O006 = 22 USD)
  becomes 532,400 VND; row 21 (O012) is `MISSING_AMOUNT` and row 38 (same
  `order_id`) is `DUPLICATE`.
- Bridge from the naive sum to the corrected total:
  22,150,144 (all amounts added as VND) − 1,190,022 (duplicates) − 11,820,000
  (non-COMPLETED) + 100 (negative) − 200 (EUR) + 532,378 (USD conversion
  instead of adding 22) = 9,672,400.

---

## Exercise 2: Checkout pricing, v1

### Rules (amounts in VND)

- `subtotal > 440,000`: automatic discount = `min(subtotal * 10 // 100, 75,000)`,
  rounded down. The discount is never applied to shipping.
- `subtotal >= 960,000`: shipping is free. The check uses the subtotal before
  the discount.
- `voucher_discount` is always 0.
- `total = subtotal - automatic_discount - voucher_discount + shipping`, where
  `shipping` is the fee after the free-shipping rule.
- `subtotal` and `shipping` must be integers from 0 to 1,000,000,000.
  Booleans, strings, null, floats, negatives and out-of-range values give
  `INVALID_INPUT`. Extra fields are ignored.

`v1.py` was written from the provided `starter.py`, whose logic was incomplete
(it applied the discount to shipping, used a wrong threshold, returned too few
fields and did no validation).

### Input and output

Input is a JSON array of objects with `id` (string), `subtotal`, `shipping`.
Output is a JSON array in the same order. A valid item returns `id`,
`automatic_discount`, `voucher_discount`, `shipping`, `total`. An invalid item
returns only `id` and `error` (`"INVALID_INPUT"`). One bad item never stops the
rest of the array.

### How to run

```bash
python3 exercise2/v1.py exercise2/sample_v1.json        # file input
python3 exercise2/v1.py < exercise2/sample_v1.json      # stdin
```

### How to test

```bash
python3 exercise2/test_v1.py -v
```

Result: **19 tests, all pass** (see `exercise2/test_results_v1.txt`). They cover:
the sample file; the discount threshold and rounding (440,000 / 440,001 /
440,009); the 75,000 cap (749,999 / 750,000 / 750,010) and shipping excluded
from the discount; free shipping (959,999 vs 960,000); zero and maximum
values; 12 invalid-input cases; NaN and Infinity; non-object items; missing,
empty or non-string `id`; empty array; batch isolation; and CLI behaviour
(file, stdin, empty array, root not an array, invalid JSON, missing file).

### Actual output on `sample_v1.json`

| id | subtotal | shipping | automatic_discount | shipping (final) | total |
|---|---|---|---|---|---|
| S1 | 0 | 30,000 | 0 | 30,000 | 30,000 |
| S2 | 1 | 30,000 | 0 | 30,000 | 30,001 |
| S3 | 439,999 | 30,000 | 0 | 30,000 | 469,999 |

`voucher_discount` is 0 in every row. Full output: `exercise2/output_v1.json`.

---

## Exercise 3: Checkout pricing, v2

### What changed from v1

v2 adds the input field `eligible`: the part of the order value that qualifies
for the promotion.

1. **New validation.** `eligible` is required and must be an integer from 0 to
   `subtotal` (inclusive). Missing, null, boolean, float, string, negative, or
   greater than `subtotal` gives `INVALID_INPUT`.
2. **Discount uses `eligible`.** The threshold (`> 440,000`), the 10% rounded
   down amount and the 75,000 cap are computed from `eligible` instead of
   `subtotal`.
3. **Shipping and total still use the full `subtotal`.** Free shipping
   (`subtotal >= 960,000`) and `total = subtotal - automatic_discount -
   voucher_discount + shipping` are unchanged.

All other rules, the JSON interface, extra-field tolerance and per-item error
isolation are the same as v1. The command line error handling is identical.

### How to run

```bash
python3 exercise3/v2.py exercise3/sample_v2.json        # file input
python3 exercise3/v2.py < exercise3/sample_v2.json      # stdin
```

### How to test

```bash
python3 exercise3/test_v2.py -v
```

Result: **20 tests, all pass** (see `exercise3/test_results_v2.txt`). They
cover: the sample file; threshold, rounding and cap driven by `eligible` even
when `subtotal` is larger; free shipping and total driven by `subtotal` even
when `eligible` is 0 or small; `eligible` equal to `subtotal` and to
`subtotal - 1`; 10 invalid `eligible` cases; invalid `subtotal` or `shipping`
with a valid `eligible`; NaN and Infinity; non-object items and bad `id`;
empty array; batch isolation; CLI behaviour; and a **regression check against
the real `v1.py`**.

**Regression (old behaviour is not broken):** when `eligible == subtotal`, v2
must return exactly what v1 returns. The test runs 12 subtotals (0, 1, 439,999,
440,000, 440,001, 440,009, 749,999, 750,000, 750,010, 959,999, 960,000,
1,000,000,000) against 4 shipping values (0, 1, 35,000, 1,000,000,000), and
also compares the error response for invalid `subtotal`/`shipping`.

### Actual output on `sample_v2.json`

| id | subtotal | eligible | shipping | automatic_discount | shipping (final) | total |
|---|---|---|---|---|---|---|
| S1 | 0 | 0 | 30,000 | 0 | 30,000 | 30,000 |
| S2 | 1 | 1 | 30,000 | 0 | 30,000 | 30,001 |
| S3 | 439,999 | 439,999 | 30,000 | 0 | 30,000 | 469,999 |

Full output: `exercise3/output_v2.json`.

---

## Assumptions and limitations

- **Items without a usable `id`.** The brief does not say what to return. My
  choice: an item that is not an object, or whose `id` is missing, returns
  `{"id": null, "error": "INVALID_INPUT"}`. An item with an empty or non-string
  `id` returns the raw `id` value with the error. These choices are fixed by
  tests.
- **Duplicate `id`s are not detected.** The brief says ids are unique, so each
  item is processed independently even if an id repeats.
- **v2 is not backward compatible on input.** An order without `eligible` is
  rejected with `INVALID_INPUT`, because the brief makes `eligible` required.
- **Command line errors.** If the input file cannot be read, the JSON is
  invalid, or the root is not an array, the program prints one line to stderr,
  prints nothing to stdout, and exits with code 1.
- **v2 is a separate copy of v1**, not a shared module. This keeps each version
  runnable on its own. The cost is that a fix must be applied in both files.
- **Exercise 1.** `report.txt` in the brief contained no original report, so the
  "errors" section describes the mistakes a naive sum of `orders.csv` would
  make, with their size in VND, rather than errors of a specific original
  report. The 1 USD = 24,200 VND rate comes from the brief, not from a market
  rate.
- Revenue is not profit. With no cost data, `orders.csv` cannot support a
  profit figure or a budget allocation (see `report.txt`).

## How I checked the results

- Automated tests for v1 and v2 (39 in total), including boundary values.
- Regression of v2 against the real v1 when `eligible == subtotal`.
- Exercise 1: row counts, three-way revenue consistency, and a manual check of
  edge-case rows (see Exercise 1 above).
- Additional random cross-checks of the pricing functions against an
  independent formula (hundreds of thousands of inputs around the 440,000,
  750,000 and 960,000 boundaries). These were one-off scripts and are not part
  of this repository.

## Use of AI

In this assignment, I used Claude and Geimini as an assistant :
- Reviewing my Exercise 1 outputs and report wording (it caught a wrong
  exchange rate in my draft and an incorrect row count).
- Reviewing my v1 and v2 code and suggesting missing test cases.
- Writing the additional tests in `test_v1.py` and `test_v2.py`.
- Drafting this README from my results.
