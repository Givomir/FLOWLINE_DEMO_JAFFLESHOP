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

Expression functions used: IIF, ISNULL, SUM, MAX, MIN, COUNT, TRUNC, UPPER, LTRIM,
RTRIM, DATE_DIFF, TO_DATE, TO_CHAR.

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
  load, reject files). A target `Pre SQL` of `TRUNCATE TABLE` means a full reload on
  every run, so every model is materialized as `table`.

### 2.3 Reference project

The task links to `jaffle_shop_duckdb`, but that project only has customers, orders and
payments. The XML matches the newer **`dbt-labs/jaffle-shop`** (customers, orders, order
items, products, supplies, stores). I compare against that one, run on DuckDB:

```
pip install dbt-duckdb
git clone https://github.com/dbt-labs/jaffle-shop.git
# profiles.yml: profile "default", type duckdb, path jaffle_shop.duckdb
dbt deps --no-version-check
dbt seed --full-refresh --vars "load_source_data: true" --no-version-check
dbt build --no-version-check
```

`--no-version-check` is needed because the project declares dbt >= 2.0; it runs on
dbt-core 1.12 with dbt-duckdb 1.11. Raw data lands in schema `raw` with the same table
names as the XML sources (`raw_customers`, `raw_items`, ...). Reference models land in
schema `main`.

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
6. **Report**: every unsupported construct becomes a `-- TODO(converter): ...` comment in
   the SQL and a line in `conversion_report.md`. The tool never drops logic silently.

**Decision: SQL dialect.** DuckDB, with the dialect-specific pieces (date functions,
`any_value`) in one module. Reason: one place to change for another warehouse, without
building a full abstraction in four hours.

## 4. Transformation rules

| Transformation | dbt / SQL | Notes |
|---|---|---|
| Source Qualifier | `select <connected fields> from source/ref` | Honour `Select Distinct`, `Source Filter`. SQL override → copy as-is with TODO. |
| Expression | `select <passthrough>, <translated expr> as <port>` | Inline local variable ports into the output expressions in port order. A variable that refers to itself or to a later port is stateful (previous row) → unsupported, TODO. |
| Filter | `where <condition>` | A NULL condition is FALSE in Informatica, as in SQL. |
| Joiner | `inner` / `left` / `full` join | Master ports have `MASTER` in `PORTTYPE`. Normal = inner. **Master Outer = keep all detail rows → `detail left join master`** (per the Informatica Transformation Guide). Detail Outer = `master left join detail`. Full Outer = `full join`. |
| Aggregator | `group by` the `GROUPBY` ports | **Decision:** output ports that are neither group-by nor aggregate (Informatica returns the last row) → `any_value()` plus a warning. Conditional aggregate `SUM(x, cond)` → `sum(case when cond then x end)`. |
| Sorter | dropped | Order has no meaning in a table. If `Distinct = YES` → `select distinct`. |
| Router | one CTE per output group with `where <group condition>` | Groups are **not** exclusive: a row goes to every group whose condition is true. DEFAULT group: `not coalesce(c1, false) and not coalesce(c2, false) ...`. |
| Union (`pmuniontrans`) | `union all` of the input groups | Map columns by port name, not by position. |
| Anything else (Lookup, Update Strategy, Sequence Generator, Normalizer, ...) | TODO + report | Not in the sample. |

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
| unknown function | parse error → TODO + report |

## 6. Output

```
out/
  dbt_project.yml          minimal, so the models can run
  models/
    sources.yml
    m_fl_js_staging_full/    stg_customers.sql ...
    m_fl_js_marts_core/      customers.sql ...
    m_fl_js_marts_enriched/  customer_360.sql ...
  conversion_report.md     per model: supported, warnings, TODOs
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
   row counts, then `EXCEPT` in both directions on the shared columns. The enriched
   marts have no reference model: only check that they build.
4. **Anti-hard-coding check:** change the sample XML (for example a filter condition or
   a join type) and assert that the generated SQL changes accordingly.

## 8. Acceptance criteria

- One command converts the sample export and writes the dbt project and the report.
- All generated models compile and run on DuckDB.
- Staging models and core marts match the reference on the shared columns, or every
  difference is explained in the README.
- Every unsupported construct appears in the report and as a TODO in the SQL.
- No jaffle shop SQL is hard-coded anywhere.
- Tests pass with one command.

## 9. Known risks (feed into the README)

- Master/detail direction in outer joins.
- Router groups that overlap, and NULL in router conditions.
- Aggregator ports with "last row" semantics.
- Date functions and format strings between Informatica/Oracle and DuckDB.
- Type and naming differences (Oracle NUMBER/VARCHAR2 vs DuckDB, upper-case names).
- Reference project mismatch: the task links to a project that does not match the XML.
