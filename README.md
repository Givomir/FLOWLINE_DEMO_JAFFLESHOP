# PowerCenter mapping XML → dbt converter

## Overview

A deterministic Python tool that reads an Informatica PowerCenter repository export
(`FLOWLINE_DEMO_JAFFLESHOP.xml`, one folder, three mappings, 16 targets) and writes a
dbt project for DuckDB: one model per target, one CTE per mapping instance, plus
`sources.yml`, `not_null` tests and `conversion_report.md`. It supports Source
Qualifier, Expression (without variable ports), Filter, Sorter, Joiner and Aggregator. Anything else
on the path of a connected target column is listed in the report and makes the model
fail to compile in dbt; nothing is dropped silently. The source logic is reproduced as
it is, including what looks like mistakes in the XML. 9 of 16 models convert; they were
built with dbt and compared with the `dbt-labs/jaffle-shop` reference.

The generated output for the sample is committed in [examples/output/](examples/output/)
(models and [conversion_report.md](examples/output/conversion_report.md)).

### Results (latest run: 286 tests passed)

Comparison: row counts plus `EXCEPT ALL` in both directions, built into schema
`converted` of the reference DuckDB (`tests/test_end_to_end.py`).

| Model | Rows ours / reference | Result | Known differences (asserted by tests) |
|---|---|---|---|
| stg_customers | 935 / 935 | exact match | none |
| stg_order_items | 90,900 / 90,900 | exact match | none; the generated `not_null` test on `order_id` passes |
| stg_orders | 61,948 / 61,948 | ids, customer, location and day equal | cents and dollar columns swapped by the XML; `tax_paid_cents` receives dollars cast to NUMBER(15,0): 61,296 rows lose their cents |
| stg_products | 10 / 10 | id, name, type, description equal | price columns swapped; flags are 1/0 instead of booleans |
| stg_supplies | 65 / 65 | name and cost equal on (`supply_id`, `product_id`) | reference has no join (ours: Normal Join, drops nothing here); `supply_cost_cents` has no reference column; `is_perishable` always 0; reference `supply_uuid` has no counterpart |
| products (core) | 10 / 10 | as stg_products | as stg_products |
| supplies (core) | 65 / 65 | as stg_supplies | as stg_supplies |
| customers (core) | 935 / 935 | id, name, lifetime orders, first/last order date, customer type equal | lifetime spend, pretax spend and tax are the reference × 100 (they sum `stg_orders` columns that hold cents) |
| order_items (core) | 90,900 / 90,900 | ids, day, product name, supply cost per product equal | product price × 100; flags 1/0; `has_perishable_supply` always 0; `product_type` has no reference column |
| 7 other models | — | fail loudly | each raises `converter: model <name>: …` in dbt (see Scope) |

The generated tests pass: `not_null` on `stg_order_items.order_id` and, for both
Aggregators, "group-by input is never NULL".

Each known difference is checked twice: a reference expression that reproduces our
column gives 0 rows both ways, and a naive same-name comparison differs.

## How to run

Tested with Python 3.13, dbt-core 1.12.7, dbt-duckdb 1.11.1, duckdb 2.0.1, pytest 9.2.0
(pinned in `requirements.txt`). Run everything from the repository root.

On Windows without long path support, clone into a short path: one of dbt-core's
dependencies installs files with very long names, and `pip install` fails with
"No such file or directory" when the full path exceeds 260 characters (seen when
reproducing from a deeply nested temporary directory).

```
git clone https://github.com/Givomir/FLOWLINE_DEMO_JAFFLESHOP.git pwc-to-dbt-converter
cd pwc-to-dbt-converter
python -m venv .venv
.venv\Scripts\activate            # Windows; elsewhere: source .venv/bin/activate
pip install -r requirements.txt

python -m pytest                  # end-to-end tests are skipped without the reference DuckDB
python -m converter FLOWLINE_DEMO_JAFFLESHOP.xml --out out
```

The converter exits 1 when any model could not be converted (the sample has 7) or there
are folder-level errors such as an ambiguous `ref()`, 0 with `--allow-unsupported`, and 2
on malformed XML, unsafe output names (path separators, `..`, `:`, or names that collide
after lower-casing) or an output directory it did not create. A source definition without
`OWNERNAME` fails the models that read it.

### Reference DuckDB (for the end-to-end tests)

The task links to `jaffle_shop_duckdb`, which has only customers, orders and payments.
The XML matches the newer `dbt-labs/jaffle-shop`, which declares dbt ≥ 2.0 and therefore
needs `--no-version-check` on dbt-core 1.12:

```
git clone https://github.com/dbt-labs/jaffle-shop.git ../jaffle-shop
git -C ../jaffle-shop checkout 5beb145
dbt deps  --project-dir ../jaffle-shop --profiles-dir reference --no-version-check
dbt seed  --project-dir ../jaffle-shop --profiles-dir reference --no-version-check --full-refresh --vars "load_source_data: true"
dbt build --project-dir ../jaffle-shop --profiles-dir reference --no-version-check
python -m pytest                  # now includes the end-to-end tests (~35 s)
```

This creates `reference/jaffle_shop.duckdb` (git-ignored): raw data in schema `raw`,
reference models in `main`. **The end-to-end tests write a schema `converted` into that
database** (via `dbt build`); delete the file and rebuild to reset it.

To build the converter's output yourself into the same schema (exits 1, because the 7
unsupported models fail loudly):

```
python -m converter FLOWLINE_DEMO_JAFFLESHOP.xml --out out --allow-unsupported
dbt build --project-dir out --profiles-dir reference
```

## Scope and assumptions

- **Supported:** Source Qualifier (one associated source; outputs cast to the XML source
  types), Expression (no variable ports), Filter, Sorter (pass-through; `Distinct` →
  `select distinct`), Joiner (all four join types), Aggregator (SUM, COUNT, MIN, MAX, also
  inside expressions; group-by ports required), connector renames, several instances
  of one table, `source()` / `ref()` (a table written by exactly one mapping is a
  `ref()`), casts of the final select to the target types with a warning when a cast can
  lose data. Expression functions: IIF, ISNULL, UPPER, LTRIM/RTRIM, TRUNC, TO_CHAR,
  TO_DATE (literal formats YYYY, YY, MM, DD, HH24, MI, SS).
- **Failure scope:** columns are demanded backwards from the connected target columns.
  An unsupported construct fails a model only on such a path; then every unsupported
  construct on the path is reported. Elsewhere it is a warning.
- **Assumptions:** session settings are ignored (`Pre SQL TRUNCATE` → every model is a
  `table`); intermediate ports are not cast (the sessions run with high precision off);
  Oracle `DATE` → `timestamp`; `varchar2` lengths are not enforced; an unconnected
  target column is loaded as NULL with a warning.

### Not handled, and the blocking constructs per failed model

| Model | Mapping | Blocking constructs (errors in the report) |
|---|---|---|
| stg_locations | staging | Router `RTR_REGION`, Union `UN_REGIONS` |
| orders | core | the stateful variable port `CUSTOMER_ORDER_NUMBER` |
| customer_360 | enriched | Router, Union, 26 ports that use variable ports |
| order_financials | enriched | Router, Union, 12 ports that use variable ports |
| order_item_enriched | enriched | 6 ports that use variable ports |
| product_daily_performance | enriched | 3 ports that use variable ports |
| store_daily_kpis | enriched | Router, Union, 13 ports that use variable ports |

`DATE_DIFF` and the mapping parameter `$$RUN_DATE` (enriched mapping) are not
supported either; they appear only inside variable-port expressions, which fail first.
In the Aggregator: no group-by port, conditional aggregates `SUM(x, cond)`, nested
aggregates, AVG and the other aggregate functions, variable ports (none in the sample).
Also unsupported: Lookup, Update Strategy and other transformation types (none in the
sample), SQL overrides and source filters (all empty in the sample), reusable
transformations, workflows and sessions.

## Where the output is most likely wrong

Ordered by likely impact on the converted models:

1. **Port-level precision and scale are not applied.** High precision is off; the
   exact Informatica semantics for `decimal(12,0)` ports holding fractions were not
   verified. Only the source and target casts are applied.
2. **Input ports with an `ERROR(...)` default** reject rows with a NULL input in
   Informatica; the SQL keeps them. A `not_null` test is generated where the value
   reaches a target column (one in the sample, `stg_order_items.order_id`; it passes).
3. **Two-digit years:** `TO_DATE(…, 'YY')` uses DuckDB's `%y` (00–68 → 20xx, 69–99 →
   19xx). Informatica's rule is not verified; the sample data is 2024–2025.
4. **Error handling:** output-port default values apply only on transformation errors
   and are not translated (reported per transformation). Division by zero returns `inf`
   in DuckDB; Informatica's behaviour is unverified.
5. **Aggregator settings and edge cases:** the Integration Service can be configured
   to treat NULLs as 0 in aggregates (a server setting, not in the export; the default,
   NULL, is assumed). NULL group keys form no group in Informatica but one in SQL, and a
   port that is neither group-by nor aggregate returns the last row in Informatica but
   `any_value()` in SQL: both are checked by generated tests on the data, not emulated.
6. **`||` with NULL operands:** DuckDB returns NULL; Informatica's behaviour is
   unverified (not used in the sample).
7. **`ref()` matching by table name only:** the target's owner is not in the XML.
   Ambiguous matches are reported and fail the models that read them.
8. **Reference mismatch:** the comparison relies on column maps in the test, because
   the XML's logic differs from the reference project.

## Findings in the XML

Reproduced as they are; the end-to-end test asserts them as known differences.

- **Swapped columns.** `SRT_ORDERS → STG_ORDERS` sends `SUBTOTAL_IN/100` to
  `SUBTOTAL_CENTS` and the raw cents to `SUBTOTAL` (same for `TAX_PAID`, `ORDER_TOTAL`);
  `EXP_PRODUCTS → STG_PRODUCTS` swaps `PRODUCT_PRICE` and `PRODUCT_PRICE_CENTS`.
- **Lossy casts.** `STG_ORDERS.TAX_PAID_CENTS` is `NUMBER(15,0)` and receives dollars
  (for example 0.42 → 0): 61,296 of 61,948 rows lose their cents.
- **`IS_PERISHABLE`** is `IIF(PERISHABLE = 'Y' OR PERISHABLE = '1', 1, 0)`; the data holds
  true/false, so it is always 0 (the reference has 30 perishable supplies).
- **Double division in core.** `EXP_ORDERS_CALC` divides `SUBTOTAL_CENTS` (already
  dollars after the swap) by 100 again. Not converted yet (core `orders` needs a
  variable port), so not observed in data.
- **Join sides in core.** `JNR_CUSTOMERS_ORDERS` keeps all order aggregates and drops
  customers without orders (customers are the master side of a Master Outer Join); the
  reference keeps all customers. `JNR_ADD_SUPPLY_COST` keeps all supply aggregates and
  drops items whose product has no supplies. Neither case occurs in the data.
- **Order number (unverified reading).** In `EXP_CUSTOMER_ORDER_NUM`, `v_PREV_CUSTOMER_ID`
  is assigned `CUSTOMER_ID` before `v_ORDER_SEQUENCE` compares them, so the comparison
  would always be true and the sequence would never reset per customer. Not verified;
  the port is stateful and unsupported.

## Agent mistakes and how they were caught

From [NOTES.md](NOTES.md), "Mistakes" and "Review of the draft docs".

- **Draft docs.** `SPEC.md` (written with AI help before the first session) was accurate
  but incomplete: it did not say the staging mapping contains a Joiner, a Router and a
  Union, or that 2 of the 31 variable ports are in core; its section 7.3 comparison on
  "shared columns" could not work. Caught by a read-only script counting constructs per
  mapping and by reading the reference models next to the XML connectors.
- **Operator precedence (found in review).** The agent put `||` on the level of `+ -`
  and NOT below comparisons, as in SQL, without checking the reference. Review against
  the PowerCenter 10.5 Transformation Language Reference ("Operator Precedence") found
  it. `NOT A = B`
  had been translated as `not (A = B)` instead of `(NOT A) = B` (A = 2, B = 1 gives TRUE
  instead of FALSE). Fixed in the parser; the printer now parenthesises every non-atomic
  operand; a DuckDB test evaluates the case.
- **A "red" check that was not red.** Before implementing step 3, `git stash` was used
  to hide the new module, but it ignores untracked files, so the tests ran against the
  module. Redone by moving the module aside.
- **Weak tests.** Two Joiner tests passed before the Joiner existed (one compared two
  models that both failed identically; one matched "port" inside "supported"). Found by
  listing which tests passed before implementing; tightened. Also: an invalid regex in
  `pytest.raises(match=…)`, an off-by-one count of the sample's 200 expressions, a
  garbled assertion, a filler test, a wrong anti-hard-coding assertion, and a helper
  that sorted rows containing NULLs — all caught before commit.
- **Unsourced claim.** The agent stated that Informatica raises a row error on division
  by zero without a source; now marked unverified.
- **NULL group keys (found in review against the documentation).** The Aggregator
  fixture expected NULL group keys to form one group, and the agent's plan accepted it.
  The Developer Transformation Guide ("Group By Ports") says no group is created for
  them. The converter keeps SQL grouping and generates a test that the group-by inputs
  are never NULL.
- **Unary minus (found by an independent AI code review of the submitted snapshot,
  commit `5e00fa0`; not by the agent or by me).** The translator printed a unary
  operator without parenthesising a non-atomic operand: `-(A+B)` became `(-a + b)`.
  Reproduced in DuckDB: with A = 2, B = 3 it gave 1 instead of -5, and `-(A-B)*2` gave
  -10 instead of 2. The agent's earlier precedence fix had parenthesised binary
  operands but not this one. Fixed with regression tests evaluated in DuckDB; the sample
  has no unary minus, so the generated models did not change. The same review led to
  three smaller fixes: a source without `OWNERNAME` now fails the models that read it
  (it produced `source('', …)`), folder-level errors now make the exit code 1, and
  unsafe or colliding output names are refused.
- **Smaller ones.** A CRLF-line-ending artefact made all supply SKUs look missing from
  products (caught because it contradicted the join row counts); DuckDB checks were first
  attempted in a venv without duckdb (deferred instead of assumed); duckdb 2.0 removed
  `fetchone()` on relations; core `supplies` was first misread as a failed model (it was
  only skipped by dbt).

## Process

Work was done with a coding agent in blocks, each stopped for review:

1. Analysis: read-only inspection of the XML, check of every claim in SPEC section 2,
   lineage of `STG_CUSTOMERS`, ambiguities; then the doc fixes as a separate commit.
2. Steps 0–1: pinned environment, reference build, check of the dbt failure guard,
   XML parser.
3. Block A: graph and `ref()` resolution, expression parser, DuckDB dialect and
   translator with DuckDB semantics tests. Then the operator precedence fix.
4. Block B: transforms with column-level failure scope, emitter and CLI. Then two
   changes requested in review: exit code 1 on failed models, and reporting every
   unsupported construct on a path instead of the nearest one.
5. Block C: anti-hard-coding test, end-to-end comparison.
6. Tier 2 Joiner and Aggregator: planned SQL and fixtures approved before coding.
7. Final: committed example output, this README, repository review.

The git history has one commit per step (`git log --oneline`).

### Human review and assistance

I worked with two AI tools and want to be explicit about who did what.

- **Coding agent (Claude Code)** wrote all the code, tests and most of NOTES.md, in
  the blocks above, stopping for my review after each one.
- **A second Claude chat** (claude.ai) acted as my reviewer and advisor. Before the
  coding session it helped me analyse the task and draft SPEC.md and CLAUDE.md. During
  the session I pasted each agent report into it; it checked claims against the XML and
  the Informatica documentation, and drafted most of the prompts, which I reviewed,
  edited where needed and sent. The prompts in docs/agent_prompts.md are the versions I
  actually sent.

Review points that changed the result:
- **Scope.** I reduced the original spec to tiers, and stopped before Tier 3 because
  stateful variable ports need a decision about row order, not more code.
- **Operator precedence.** The PowerCenter 10.5 Transformation Language Reference
  showed `||` and NOT placed wrongly; fixed with a failing test first.
- **Joiner and Aggregator.** The agent planned both from memory (docs.informatica.com
  returned 403). Before approving them, I checked the join types, NULL keys, NULLs in
  aggregates and the "last row" rule against the documentation. One fixture expectation
  that I wrote myself, "NULL group keys form one group", turned out to be wrong for
  Informatica; it became a generated not_null test instead.
- **Exit code and report.** I rejected two of the agent's own decisions: exit code 0
  with failed models, and reporting only the nearest blocker.
- **Faithful conversion.** I decided to reproduce the XML as it is, including the
  swapped columns, instead of "fixing" it.

## Prompts

- [docs/agent_prompts.md](docs/agent_prompts.md)
- [docs/agent_conversation.md](docs/agent_conversation.md)

## What I would do next

Ordered by risk:

1. **Variable ports.** The only blocker left in core `orders` and in two enriched marts.
   Inline non-stateful ones in port order. Stateful ones (self- or forward-referencing,
   like the order number) need window functions and a defined row order, which a table
   does not have; decide per case or keep them unsupported. Includes `DATE_DIFF` and
   `$$RUN_DATE` (parameter default).
2. **Router and Union.** Router groups are not exclusive; the DEFAULT group takes rows
   for which no condition is true (NULL counts as false). Union maps ports through
   `FIELDDEPENDENCY`. Unlocks `stg_locations` and, with the above, the enriched marts.
3. **Conditional aggregates** (`SUM(x, cond)`), not in the sample: verify the filter
   semantics in the documentation, then `sum(case when cond then x end)`.
