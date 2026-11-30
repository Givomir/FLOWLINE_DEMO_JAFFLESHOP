# SPEC: Informatica PowerCenter mapping → dbt converter

## 1. Goal

A command-line tool that reads a PowerCenter repository export (XML) and writes an
equivalent dbt project: one SQL model per mapping target, `sources.yml`, a minimal
`dbt_project.yml`, and a report of everything it could not convert.

The conversion is **deterministic code**: no LLM is called at runtime. Coding agents are
used to build the converter, not to convert the XML.

Out of scope: workflows and sessions (scheduling, connections, partitions), parameter
files, full coverage of the expression language.

## 2. Input and reference

### 2.1 The sample export

`FLOWLINE_DEMO_JAFFLESHOP.xml` (Oracle, one folder):

| Mapping | Targets |
|---|---|
| `m_FL_JS_STAGING_FULL` | STG_CUSTOMERS, STG_LOCATIONS, STG_ORDERS, STG_ORDER_ITEMS, STG_PRODUCTS, STG_SUPPLIES |
| `m_FL_JS_MARTS_CORE` | CUSTOMERS, ORDERS, ORDER_ITEMS, PRODUCTS, SUPPLIES |
| `m_FL_JS_MARTS_ENRICHED` | CUSTOMER_360, ORDER_FINANCIALS, ORDER_ITEM_ENRICHED, PRODUCT_DAILY_PERFORMANCE, STORE_DAILY_KPIS |

Transformations used: Source Qualifier (28), Expression (25, with 31 local variable
ports), Joiner (16: 10 Master Outer, 6 Normal), Sorter (15, none with Distinct),
Aggregator (9), Router (2), Union as Custom Transformation `pmuniontrans` (2), Filter (1).
No SQL overrides, no Lookup, no Update Strategy.

Per mapping (checked programmatically against the XML):

| Mapping | Instances (src / transf / tgt) | Connectors | Transformations |
|---|---|---|---|
| `m_FL_JS_STAGING_FULL` | 7 / 24 / 6 | 165 | SQ 7, Expression 8, Sorter 6, Joiner 1 (Normal), Router 1, Union 1 |
| `m_FL_JS_MARTS_CORE` | 12 / 29 / 5 | 277 | SQ 12, Joiner 7, Aggregator 4, Expression 4, Sorter 2 |
| `m_FL_JS_MARTS_ENRICHED` | 9 / 45 / 5 | 624 | Expression 13, SQ 9, Joiner 8, Sorter 7, Aggregator 5, Router 1, Union 1, Filter 1 |

- The **staging** mapping is not trivial: `STG_SUPPLIES` goes through a Joiner and
  `STG_LOCATIONS` through a Router and a Union.
- Local variable ports: 29 in the enriched mapping, **2 in the core mapping**
  (`EXP_CUSTOMER_ORDER_NUM`, self-referencing, therefore stateful; it feeds
  `ORDERS.CUSTOMER_ORDER_NUMBER`).
- One mapping parameter, `$$RUN_DATE` (date/time, default `12/31/2025 00:00:00`), used in
  the enriched mapping.

Expression functions used: IIF, ISNULL, SUM, MAX, MIN, COUNT, TRUNC, UPPER, LTRIM,
RTRIM, DATE_DIFF, TO_DATE, TO_CHAR. `IIF` always has 3 arguments, `COUNT(*)` occurs,
no conditional aggregate (`SUM(x, cond)`), no `||`, `!=` or `<>`. Some expressions
contain CR/LF.

### 2.2 How the XML is structured (findings)

- **Instance is not definition.** A `SOURCE`/`TARGET` `INSTANCE` points to its table
  through `TRANSFORMATION_NAME`. The same table can appear as several instances in one
  mapping (for example `STG_CUSTOMERS` and `STG_CUSTOMERS1`, both reading
  `STG_CUSTOMERS`), each with its own Source Qualifier. Each instance becomes its own CTE.
- **Transformations are scoped to their mapping.** Non-reusable transformations with the
  same name (for example `SQ_STG_CUSTOMERS`) exist in more than one mapping.
- **Connectors work field to field and can rename.** `SQ_RAW_CUSTOMERS.ID →
  STG_CUSTOMERS.CUSTOMER_ID` is a rename with no transformation in between. Ports are
  renamed on the way into a Joiner (`CUSTOMER_ID → CUSTOMER_ID1`). Fields are tracked
  per instance.
- **A table that is a target in one mapping and a source in another** (all `STG_*`)
  becomes a `ref()`, not a `source()`.
- **Session settings are ignored** (`SESSIONEXTENSION`, connections, partitions, bulk
  load, reject files). A target `Pre SQL` of `TRUNCATE TABLE` (a `TABLEATTRIBUTE` of
  the target `INSTANCE`) means a full reload on every run, so every model is
  materialized as `table`. Two session settings still matter for semantics and are
  documented, not translated: `Enable high precision = NO` and the `DateTime Format
  String`.
- **The XML's logic differs from the reference project.** Examples: connectors swap the
  cents and dollar columns of `STG_ORDERS` and `STG_PRODUCTS`; `IS_PERISHABLE` tests
  for `'Y'`/`'1'` while the data holds `True`/`False`. The converter reproduces the XML
  as it is (see `NOTES.md`, "Suspected traps").

### 2.3 Reference project

The task links to `jaffle_shop_duckdb`, but that project only has customers, orders and
payments. The XML matches the newer **`dbt-labs/jaffle-shop`** (customers, orders, order
items, products, supplies, stores). I compare against that one, run on DuckDB:

The exact commands are in `NOTES.md`. In short: the project venv (`requirements.txt`),
the profile in `reference/profiles.yml`, then `dbt deps`, `dbt seed --full-refresh
--vars "load_source_data: true"` and `dbt build`, all with `--no-version-check`.

Verified: `--no-version-check` is needed because the project declares dbt >= 2.0; it
builds on dbt-core 1.12.7 with dbt-duckdb 1.11.1 and duckdb 2.0.1. Raw data lands in
schema `raw` with the same table names as the XML sources (`raw_customers`,
`raw_items`, ...); reference models land in schema `main` (staging as views, marts as
tables). The raw column types differ from the XML: money is `INTEGER` cents,
`raw_supplies.perishable` is `BOOLEAN`, `raw_stores.tax_rate` is `DOUBLE`.

## 3. Approach

1. **Parse** the XML into objects: sources, targets, and per mapping its
   transformations (fields, port types, datatypes, attributes, groups), instances and
   connectors.
2. **Build a graph per mapping** from instances and connectors, and sort it
   topologically.
3. **Translate each instance into one CTE**, keeping only the fields that are connected
   downstream.
4. **For each target instance**, walk back to its sources and emit one dbt model: the
   CTEs it needs, then a final `SELECT` that maps the connected fields to the target
   column names.
5. **References:** a table written by another mapping in the export → `{{ ref('<model>') }}`;
   otherwise → `{{ source('<owner>', '<table>') }}` and an entry in `sources.yml`
   (owner `RAW` → source `raw`).
6. **Report and fail loudly.** Every unsupported construct becomes a line in
   `conversion_report.md`. If it lies on the path of a connected target column, the
   model also fails to compile, through
   `{% if execute %}{{ exceptions.raise_compiler_error("converter: <reason>") }}{% endif %}`
   (the `execute` guard keeps the failure to that model and its downstream models).
   If it feeds no connected column, it is a warning only. The tool never drops logic
   silently and never "fixes" the source logic.
7. **Types.** Source Qualifier outputs are cast to the XML source types and the final
   select to the XML target types (Oracle `DATE` → `timestamp`, `NUMBER(p,s)` →
   `decimal(p,s)`, `varchar2` lengths not enforced), with a report warning when a cast
   can lose data. Intermediate ports are not cast.

**Decision: SQL dialect.** DuckDB, with the dialect-specific pieces (date functions,
`any_value`) in one module. Reason: one place to change for another warehouse, without
building a full abstraction in four hours.

## 4. Transformation rules

| Transformation | dbt / SQL | Notes |
|---|---|---|
| Source Qualifier | `select <connected fields> from source/ref` | Honour `Select Distinct`, `Source Filter`. SQL override → unsupported. Outputs cast to the source field types. |
| Expression | `select <passthrough>, <translated expr> as <port>` | Inline local variable ports into the output expressions in port order. A variable that refers to itself or to a later port is stateful (previous row) → unsupported. An input-side `ERROR(...)` default → warning plus a `not_null` test. |
| Filter | `where <condition>` | A NULL condition is FALSE in Informatica, as in SQL. |
| Joiner | `inner` / `left` / `full` join | Master ports have `MASTER` in `PORTTYPE`. Normal = inner. **Master Outer = keep all detail rows → `detail left join master`** (per the Informatica Transformation Guide). Detail Outer = `master left join detail`. Full Outer = `full join`. NULL keys never match; the two ports of a condition must have the same datatype, otherwise the model fails (PowerCenter 10.5 Transformation Guide, "Defining a Join Condition"). |
| Aggregator | `group by` the `GROUPBY` ports | SUM, COUNT (incl. `COUNT(*)`), MIN, MAX, also inside expressions. Output ports that are neither group-by nor aggregate (Informatica returns the last row) → `any_value()` plus a warning plus a generated singular test that each group has one value. NULL group keys form no group in Informatica: SQL grouping is kept and a generated test checks the group-by inputs are never NULL. **Unsupported:** no group-by port, conditional aggregates `SUM(x, cond)`, nested aggregates, other aggregate functions, variable ports. |
| Sorter | dropped | Order has no meaning in a table. If `Distinct = YES` → `select distinct`. |
| Router | one CTE per output group with `where <group condition>` | Groups are **not** exclusive: a row goes to every group whose condition is true. DEFAULT group: `not coalesce(c1, false) and not coalesce(c2, false) ...`. |
| Union (`pmuniontrans`) | `union all` of the input groups | Map columns by port name, not by position. |
| Anything else (Lookup, Update Strategy, Sequence Generator, Normalizer, ...) | unsupported (report + compile error) | Not in the sample. |

**Tiers.** The converter is built and tested in this order; until a tier is done, its
constructs are unsupported and fail loudly.

| Tier | Constructs | Sample targets it completes |
|---|---|---|
| 1 | Parser, graph, Source Qualifier, Expression without variable ports, Filter, Sorter (pass-through / distinct), connector renames, `source()`/`ref()`, casts | `STG_CUSTOMERS`, `STG_ORDERS`, `STG_ORDER_ITEMS`, `STG_PRODUCTS` |
| 2 | Joiner, Aggregator (synthetic fixtures first) — done | `STG_SUPPLIES`, core `SUPPLIES`, `CUSTOMERS`, `ORDER_ITEMS` (core `ORDERS` needs a Tier 3 variable port) |
| 3 | Router, Union, local variable ports, `$$` parameters | `STG_LOCATIONS`, enriched marts |

## 5. Expression translation

A small tokenizer and recursive-descent parser for the Informatica expression language,
then SQL printed from the tree. No regex rewriting: nested `IIF` breaks it. The
translator receives the port datatypes, because some functions depend on them.

| Informatica | DuckDB |
|---|---|
| `IIF(c, a, b)` | `case when c then a else b end` |
| `IIF(c, a)` | `case when c then a else <default> end`; default is `0` for numeric, `''` for string, `null` for date/time (Informatica Transformation Language Reference) |
| `ISNULL(x)` | `(x is null)` |
| `TRUNC(date)` / `TRUNC(date, 'MM')` | `date_trunc('day', x)` / `date_trunc('month', x)`; numeric `TRUNC` → `trunc(x)` (decided by datatype) |
| `DATE_DIFF(d1, d2, 'DD')` | `date_diff('day', d2, d1)`: Informatica returns `d1 - d2` **sign with a test** |
| `TO_DATE(s, fmt)` / `TO_CHAR(d, fmt)` | `strptime` / `strftime`, mapping the format codes |
| `LTRIM`, `RTRIM`, `UPPER`, `SUM`, `MAX`, `MIN`, `COUNT` | same name |
| `!=`, `<>` | `<>` |
| `\|\|`, string literals in single quotes, `NULL` | unchanged |
| unknown function | parse error → unsupported (report + compile error) |
| `a / b` | must be non-integer division in DuckDB (checked by a test) |
| format `YY` (two-digit year) | assumed century must be covered by a test; listed risk |

## 6. Output

```
out/
  dbt_project.yml          minimal, so the models can run
  models/
    sources.yml
    m_fl_js_staging_full/    stg_customers.sql ...
    m_fl_js_marts_core/      customers.sql ...
    m_fl_js_marts_enriched/  customer_360.sql ...
    <mapping folder>/schema.yml  generated not_null tests (input ports with ERROR() defaults)
  conversion_report.md     per model: supported, warnings, unsupported constructs
```

**Decision: one folder per mapping**, and each model starts with a comment naming the
source mapping and target. Reason: in a migration tool, traceability back to the
original mapping matters more than dbt layer conventions.

Model names: lower-case target names. All models materialized as `table`.

## 7. Testing

1. **Expression translator unit tests:** literals, operators, nested `IIF`, `IIF` with two
   arguments per datatype, `ISNULL`, dates, unknown function.
2. **Transformation unit tests** with small hand-written XML fragments, one per type.
   Must include: a rename through a connector, two instances of the same source,
   Master Outer Join direction, overlapping Router groups and the DEFAULT group,
   Aggregator non-group port warning, stateful variable port detected.
3. **End-to-end:** convert the sample, build the generated project against the
   jaffle-shop DuckDB file in schema `converted` (so the reference in `main` is not
   overwritten), and compare each staging model and core mart with the reference:
   row counts, then `EXCEPT` in both directions. Comparing "shared columns" by name
   does not work: column names, types and meanings differ (`ordered_at` vs
   `ORDERED_AT_DAY`, booleans vs 1/0 flags, swapped cents and dollars). The test suite
   therefore holds an explicit column map per model (test code, never converter code)
   and asserts the known differences listed in `NOTES.md` as differences. Models that
   need a later tier are asserted to fail with the converter's error. The enriched
   marts have no reference model: only check that they build.
4. **Anti-hard-coding check:** change the sample XML (for example a filter condition or
   a join type) and assert that the generated SQL changes accordingly.
5. **DuckDB semantics checks:** `NUMBER(p,s)` cast rounding (positive, negative, .5),
   integer `/ 100` is not integer division, two-digit year century.

## 8. Acceptance criteria

- One command converts the sample export and writes the dbt project and the report.
- All converted models compile and run on DuckDB; models with unsupported constructs
  fail with the converter's error and nothing else.
- Staging models and core marts match the reference through the column map, or every
  difference is asserted by a test and explained in the README.
- Every unsupported construct appears in the report; on a connected path it also makes
  the model fail to compile.
- No jaffle shop SQL is hard-coded anywhere.
- Tests pass with one command.

## 9. Known risks (feed into the README)

- Master/detail direction in outer joins.
- Router groups that overlap, and NULL in router conditions.
- Aggregator ports with "last row" semantics.
- Date functions and format strings between Informatica/Oracle and DuckDB.
- Type and naming differences (Oracle NUMBER/VARCHAR2 vs DuckDB, upper-case names).
- Reference project mismatch: the task links to a project that does not match the XML,
  and the matching project's logic differs from the XML's logic.
- Port-level precision and scale are not applied (high precision is off; exact
  semantics unverified).
- Two-digit year (`YY`) century in `TO_DATE`.
- Division semantics (integer vs non-integer).
- Input ports with `ERROR(...)` defaults reject NULL rows in Informatica; the SQL keeps
  them and a `not_null` test reports them.
