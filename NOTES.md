  # NOTES

Decisions, findings and mistakes, in order. This file feeds the README.

## 2026-11-30: Review of the draft docs

`CLAUDE.md` and `SPEC.md` were written with the help of an AI assistant before the first
coding session and were treated as a draft to check, not as verified fact.

How they were checked: a throwaway, read-only Python script (not committed) parsed
`FLOWLINE_DEMO_JAFFLESHOP.xml` with `xml.etree` and listed, per mapping, the sources,
targets, transformation types, instances, connectors and expressions. A second script
checked each number and claim in SPEC section 2. The reference project's staging models
and seed CSVs were read next to the XML.

Findings:

- **SPEC section 2 was accurate but incomplete.** Every count was correct (28 SQ, 25
  Expression with 31 local variable ports, 16 Joiners: 10 Master Outer and 6 Normal, 15
  Sorters without Distinct, 9 Aggregators, 2 Routers, 2 Unions, 1 Filter, the 13
  functions). It did not say that:
  - the staging mapping already contains a Joiner (`STG_SUPPLIES`) and a Router plus a
    Union (`STG_LOCATIONS`), so "staging = Tier 1" was wrong: only 4 of the 6 staging
    targets are Tier 1;
  - the variable ports are split 29 (enriched) / 2 (core), and the 2 in core are
    stateful and feed `ORDERS.CUSTOMER_ORDER_NUMBER`;
  - `$$RUN_DATE` exists, `IIF` always has 3 arguments, and expressions contain CR/LF.
  Found by counting transformation types per mapping instead of over the whole file.
- **SPEC section 7.3 could not work as written.** "`EXCEPT` on the shared columns"
  assumes the converted models and the reference share column names and meanings.
  They do not: `ordered_at` vs `ORDERED_AT_DAY`, booleans vs 1/0 flags, and the XML
  swaps cents and dollars. Found by putting the reference `stg_*.sql` models next to the
  XML connectors for the same targets. Replaced by an explicit column map in the tests
  plus asserted known differences.
- **Unverified environment claims** in SPEC 2.3 (dbt and adapter versions) were checked
  by building the reference (see below); they held.
- CLAUDE.md said unsupported logic becomes a `-- TODO` comment; the decision is now a
  report entry plus a compile error (see Decisions).

## Decisions (2026-11-30)

1. **Reproduce the XML faithfully.** The converter never "fixes" source logic. Suspected
   traps are listed below; the end-to-end comparison asserts them as known differences.
2. **Cast the final select to the target column types**, with a report warning when a
   cast can lose data. Oracle `DATE` → `timestamp` (Oracle DATE carries time).
   `varchar2` lengths are not enforced. DuckDB's `NUMBER(p,s)` cast rounding (positive,
   negative, .5) must be verified by a test before relying on it. Intermediate ports are
   not cast (high precision is off): listed risk.
3. **Cast Source Qualifier outputs to the XML source types.**
4. **Sorter pass-through is Tier 1.** `STG_SUPPLIES` (Joiner) and `STG_LOCATIONS`
   (Router, Union) are expected loud failures until Tiers 2 and 3.
5. **Failure scope:** a model fails only when an unsupported construct lies on the path
   of a connected target column; unused ports produce warnings.
6. **Input-side `ERROR(...)` defaults:** rows are not filtered; report a warning and
   generate a dbt `not_null` test on that column.
7. **Two-digit years (`YY`):** a test pins the century we assume; listed risk.
8. **Division:** a DuckDB test checks that integer `/ 100` is not integer division.
9. **Environment:** a fresh venv in this project with only `dbt-core`, `dbt-duckdb`,
   `duckdb` and `pytest`, pinned in `requirements.txt`. The `dbt 2.0.13` package found
   in another venv on this machine is not used.

## Suspected traps in the XML (reproduced as they are)

| Where | What | Effect against the reference |
|---|---|---|
| `m_FL_JS_STAGING_FULL`, connectors `SRT_ORDERS → STG_ORDERS` | `SUBTOTAL` (= `SUBTOTAL_IN/100`) goes to `SUBTOTAL_CENTS` and `SUBTOTAL_CENTS` (= raw cents) goes to `SUBTOTAL`; the same for `TAX_PAID` and `ORDER_TOTAL` | Cents and dollar columns swapped |
| `m_FL_JS_STAGING_FULL`, connectors `EXP_PRODUCTS → STG_PRODUCTS` | `PRODUCT_PRICE` (= `PRICE/100`) goes to `PRODUCT_PRICE_CENTS`, and the reverse | Swapped |
| `STG_ORDERS.TAX_PAID_CENTS` is `NUMBER(15,0)` | It receives dollars (for example 0.42) | Rounded to 0 by the target cast (report warning) |
| `EXP_SUPPLIES.IS_PERISHABLE` | `IIF(PERISHABLE = 'Y' OR PERISHABLE = '1', 1, 0)`; the data holds `True`/`False` | Always 0 |
| `m_FL_JS_MARTS_CORE`, `EXP_ORDERS_CALC` | Divides `SUBTOTAL_CENTS` (dollars after the swap) by 100 again | Amounts 100× too small |
| `m_FL_JS_MARTS_CORE`, `EXP_CUSTOMER_ORDER_NUM` | **Unverified reading:** `v_PREV_CUSTOMER_ID` is assigned `CUSTOMER_ID` before `v_ORDER_SEQUENCE` compares them, so the comparison is always true and the sequence never resets per customer | Stateful: unsupported anyway (Tier 3) |
| `EXP_PRODUCTS.IS_FOOD_ITEM` | `UPPER(LTRIM(RTRIM(TYPE))) = 'JAFFLE'` gives 1/0 | Reference has a case-sensitive boolean; same truth values on this data |

## Environment and reference build

Versions (pinned in `requirements.txt`): dbt-core 1.12.7, dbt-duckdb 1.11.1,
duckdb 2.0.1, pytest 9.2.0, on Python 3.13.

Reference: `dbt-labs/jaffle-shop` at commit `5beb145`, cloned next to this project in
`../jaffle-shop`. Build from this project's root, with the venv activated (the profile's
DuckDB path `reference/jaffle_shop.duckdb` is relative to the current directory;
`JAFFLE_DUCKDB` overrides it):

```
dbt deps  --project-dir ../jaffle-shop --profiles-dir reference --no-version-check
dbt seed  --project-dir ../jaffle-shop --profiles-dir reference --no-version-check --full-refresh --vars "load_source_data: true"
dbt build --project-dir ../jaffle-shop --profiles-dir reference --no-version-check   # PASS=43, NO-OP=3, ERROR=0
```

(First version: the profile required `JAFFLE_DUCKDB` as an absolute path and the
commands used Git Bash's `pwd -W`, which only works on Windows. Changed during the final
review after checking that dbt-duckdb resolves a relative path against the current
directory.)

Raw column types in DuckDB (they differ from the XML source definitions, which is why
the Source Qualifier casts to the XML types):

| Table | Rows | Columns |
|---|---|---|
| `raw.raw_customers` | 935 | id VARCHAR, name VARCHAR |
| `raw.raw_items` | 90,900 | id, order_id, sku VARCHAR |
| `raw.raw_orders` | 61,948 | id, customer VARCHAR, ordered_at TIMESTAMP, store_id VARCHAR, subtotal, tax_paid, order_total INTEGER |
| `raw.raw_products` | 10 | sku, name, type VARCHAR, price INTEGER, description VARCHAR |
| `raw.raw_stores` | 6 | id, name VARCHAR, opened_at TIMESTAMP, tax_rate DOUBLE |
| `raw.raw_supplies` | 65 | id, name VARCHAR, cost INTEGER, **perishable BOOLEAN**, sku VARCHAR |

No NULLs in the columns that carry `ERROR(...)` input defaults. Every supply SKU exists
in products, so the Normal Joiner in `STG_SUPPLIES` drops no rows on this data.
Casting `perishable` to `varchar` will give `'true'`/`'false'` (not checked yet);
`IS_PERISHABLE` is 0 either way.

## Verified: the failure guard (dbt-core 1.12.7)

Throwaway dbt project with three models: `a_ok`, `b_fail` (raises), `c_downstream`
(refs `b_fail`).

- With `{% if execute %}{{ exceptions.raise_compiler_error("...") }}{% endif %}`:
  `a_ok` OK, `b_fail` "Compilation Error ... converter: ...", `c_downstream` SKIP,
  exit code 1.
- Without the guard: "Encountered an error: Compilation Error" while parsing, nothing
  runs, exit code 2.

So the guard is required.

## Step 1: parser (2026-11-30)

- The parser reads; it does not interpret. Malformed input (not exactly one folder, an
  instance without a definition, a connector to an unknown instance or field, a repeated
  table attribute or definition name, a non-integer precision) raises `ParseError` and
  stops the run. This is different from an *unsupported construct* in valid XML, which
  is reported per model later.
- Sources are keyed by (database, name): a `SOURCE` instance always carries `DBDNAME`
  in the sample, and two databases can hold tables with the same name. Targets are keyed
  by name (target instances have no `DBDNAME`).
- Empty `EXPRESSION` and `DEFAULTVALUE` become `None`; everything else is kept verbatim,
  including CR/LF inside expressions.
- Not parsed yet, on purpose (later tiers): `GROUP`, `REF_FIELD`, `EXPRESSIONTYPE`,
  `FIELDDEPENDENCY`, `MAPPINGVARIABLE`, folder-level reusable transformations. An
  instance of a reusable transformation currently fails with "not defined".

## Step 2: graph and references (2026-11-30)

- `Graph` is generic (no transformation semantics): incoming/outgoing connectors per
  field, predecessors, a stable topological order (ties keep document order), upstream
  closure of an instance, connected/unconnected fields. Two connectors into one field or
  a cycle raise `GraphError`. Joiner, Router and Union need nothing special here.
- `ref()` matching is explicit and by exact name: a source definition becomes
  `ref(<target>)` only when exactly one mapping writes a target of that name and no
  other source definition (another database) has that name. Otherwise it is
  `Unresolved` with an error in the report, and the models reading it will fail loudly.
  The target's owner is not in the XML (only inside `Pre SQL` text), so it is not used.

## Step 3: expression parser (2026-11-30)

- Tokenizer (one regex) plus recursive-descent parser into frozen dataclasses. The
  parser only checks syntax; the translator decides which functions exist.
- Precedence, lowest first (corrected, see "Mistakes"; source: PowerCenter 10.5
  Transformation Language Reference, "Operator Precedence"): OR, AND, `= <> != ^=`,
  `< <= > >=`, `||`, `+ -`, `* / %`, unary `+ - NOT`. Equal precedence is left to right.
  Unlike SQL, NOT binds tighter than comparisons: `NOT A = B` is `(NOT A) = B`.
- `!=` and `^=` are normalised to `<>`. Function names and AND/OR/NOT/NULL are
  case-insensitive. `--` and `//` start comments. `$$NAME` is a parameter node.
- No escape for a quote inside a string literal (`''` lexes as two strings and fails
  loudly). Informatica's own escaping was not checked; not used in the sample.
- No exponent notation in numbers (`1e5` fails loudly).
- All 200 expressions and conditions in the sample parse.

## Step 4: dialect and SQL printing (2026-11-30)

- `Unsupported` (in `report.py`) is the one exception for "valid input we cannot
  translate"; expression syntax errors subclass it.
- **Kinds.** The translator tracks a kind per subexpression (number, string, date,
  boolean, null). A comparison used as a port value is printed as
  `cast(<cmp> as integer)` (Informatica TRUE = 1, NULL stays NULL); a number used as a
  condition becomes `<x> <> 0`. Mixed kinds (`'a' + 1`, IIF branches of different
  types) are unsupported rather than guessed. Every non-atomic operand is
  parenthesised (corrected; first version followed SQL precedence), so the SQL means
  the Informatica parse whatever SQL's precedence is. Unary minus is printed as
  `(-x)`, so `- -x` can never become a `--` comment.
- **Tier 1 functions:** IIF (2 and 3 arguments), ISNULL, UPPER, LTRIM/RTRIM (1 argument),
  TRUNC (1 argument; date or number by kind), TO_CHAR (date, literal format), TO_DATE
  (string, literal format). Aggregates fail with "only valid in an Aggregator (Tier 2)";
  DATE_DIFF, `$$` parameters, 2-argument TRUNC/LTRIM/RTRIM, TO_DATE without a format
  (it would depend on the session's DateTime Format String) and anything else fail.
- **`||`** is printed as `||` as SPEC section 5 says. **Unverified:** whether Informatica's
  `||` treats NULL as an empty string; DuckDB's `||` returns NULL. Not used in the
  sample.
- **Types.** Oracle `varchar2/char/nvarchar2` → `varchar`; `number(p,s)` → `decimal(p,s)`;
  `number` without precision (or > 38) is unsupported; `date`/`timestamp` → `timestamp`.
  `lossy_cast` warns when a decimal loses scale or may overflow, for double/real into
  decimal, for integers wider than the target, and for any type conversion into a
  number or timestamp.
- **Date formats:** YYYY, YY, MM, DD, HH24, MI, SS and the separators `- / : . , space`;
  anything else (MON, HH, RR, AM) fails loudly.
- **DuckDB checks (tests/test_duckdb_semantics.py), all verified on duckdb 2.0.1:**
  - casting to `decimal(p,s)` rounds half away from zero, like Oracle storing into
    NUMBER (0.5 → 1, -0.5 → -1, 2.5 → 3, -1.5 → -2), from double and from decimal;
    overflow raises a conversion error (loud);
  - integer `/ 100` is float division (42 / 100 = 0.42);
  - `%y` puts 00–68 in 20xx and 69–99 in 19xx. **Assumed** to match Informatica `YY`
    for the sample (2024–2025); Informatica's rule for other years is a risk;
  - **surprise:** division by zero returns `inf` in DuckDB (pinned by a test).
    **Unverified:** what Informatica does (I assumed a row error; no documentation
    checked), so whether this is a difference is open.
- All 45 expressions in the staging mapping translate. In the marts only aggregates
  (Tier 2) and DATE_DIFF (Tier 3) fail.

## Step 5: transforms (2026-11-30)

- One model per target instance; one CTE per instance on its path, named after the
  instance; columns are lower-case port names. Identifiers are quoted only when DuckDB
  reserves them (categories `reserved` and `type_function`; a test keeps the list in
  sync with `duckdb_keywords()`).
- **Column-level failure scope.** Columns are demanded backwards from the connected
  target columns. Each instance is translated only for the demanded ports, so an
  unsupported construct is an error only when it is on the path of a connected column
  (then the model fails); an unused unsupported port or variable port is a warning.
  **Every** unsupported construct on the path is reported (changed at the user's
  request; my first version stopped at the nearest one): after an error the walk goes
  on upstream, through all connected inputs of an unsupported transformation (they all
  shape its rows) or through the inputs a failing Expression port reads, directly or
  via variable ports. The report shows the full migration effort per model, e.g.
  `stg_locations` lists the Union and the Router.
- **Distinct widens the demand.** `Select Distinct` on a Source Qualifier and
  `Distinct` on a Sorter apply to every port the instance carries, so all connected
  ports are kept in that CTE even when this target needs fewer; otherwise the row set
  would depend on which target is being built.
- **Source Qualifier** reads its single associated source (via `source()` or `ref()`)
  and casts each column to the XML source type. SQL override, user-defined join,
  source filter and SQ pre/post SQL are unsupported (all empty in the sample).
- **Expression, Filter, Sorter** must read from exactly one upstream instance in Tier 1.
  An Expression input/output port with its own expression, an output port without an
  expression, or a reference to an output port is unsupported. An empty Filter
  condition means no `where`.
- **Defaults.** Input-side `ERROR(...)` default: warning, rows kept, and a `not_null`
  test on every target column that carries the value unchanged (traced forward through
  pass-through ports); if none does, a warning says no test was generated. Any other
  non-NULL input default (it replaces NULL inputs) is unsupported. Output-port defaults
  other than `ERROR(...)` apply only on transformation errors: one warning per
  transformation, not translated.
- **Final select:** every target column in definition order, cast to the target type;
  an unconnected column is `cast(null as <type>)` with a warning; a lossy cast is a
  warning. Columns from several instances, no connected column, or a table written by
  several target instances fail the model.
- **Failed model:** header, `-- ERROR` lines, `-- depends_on:` lines for the tables it
  reads (keeps the dbt DAG), the guarded `raise_compiler_error`, then `select 1`.
- On the sample: the four Tier 1 staging models convert; `stg_supplies` (Joiner) and
  `stg_locations` (Union) fail as expected; core `products` and `supplies` already
  convert; every other mart fails on a Tier 2/3 construct.

## Step 6: emitter and CLI (2026-11-30)

- `python -m converter <xml> --out <dir>` writes `dbt_project.yml` (project and profile
  name from the folder name, every model `table`), `models/sources.yml` (every source
  definition that is not a `ref()`, grouped by lower-case owner, schema = owner),
  `models/<mapping>/<model>.sql`, `models/<mapping>/schema.yml` with the `not_null`
  tests, and `conversion_report.md` (summary table, then the issues per model).
- Exit codes: 0 when every model converted; **1 when any model failed to convert**
  (changed at the user's request, so CI does not treat a partial migration as success;
  my first version returned 0); `--allow-unsupported` returns 0 anyway; 2 for malformed
  XML, an invalid mapping graph or an unsafe output directory.
- **Output directory safety:** the emitter writes a marker file. On a rerun it deletes
  only its own `models/`, `dbt_project.yml` and report (so stale models cannot linger)
  and keeps dbt's `target/` and `logs/`. It refuses a non-empty directory without the
  marker.
- `dbt parse` on the generated sample project succeeds (all 16 models, including the
  failure models' guarded Jinja). The end-to-end build and comparison are not run yet.

## Step 7: anti-hard-coding test (2026-11-30)

- `tests/test_anti_hardcoding.py` edits a copy of the sample with ElementTree (not text
  replacement): renames a source table and its instance, a target table that the marts
  also read, a source column and a target column (definitions and connectors), Source
  Qualifier / Expression / Sorter ports (connectors and expression references), an
  Expression instance (so instance name != transformation name), and shuffles the
  instance, connector and transformation order of every mapping.
- Both versions are converted; each Tier 1 staging model is run in an in-memory DuckDB
  on the same synthetic rows (same values by column position, some NULLs, strings that
  make the `IIF` conditions true sometimes); the row multisets must be equal.
- Checked that the test can fail: swapping two target connectors in the variant (a
  logic change, not a rename) makes it fail.

## Step 8: end-to-end comparison (2026-11-30)

`tests/test_end_to_end.py` (marker `e2e`, skipped without the reference DuckDB) converts
the sample, runs `dbt build` into schema `converted` of the reference database, and
compares with the reference models in `main` by row counts and `EXCEPT ALL` in both
directions. Column maps and known differences live in the test.

| Model | Rows ours / reference | Result | Known differences (asserted) |
|---|---|---|---|
| stg_customers | 935 / 935 | exact match | none |
| stg_order_items | 90,900 / 90,900 | exact match | none (the generated `not_null` test on `order_id` passes) |
| stg_orders | 61,948 / 61,948 | ids, customer, location, day equal (`ordered_at_day` = reference `ordered_at`) | cents and dollar columns swapped by the XML connectors; `tax_paid_cents` holds dollars cast to NUMBER(15,0), so 0.42 → 0 (61,296 rows lose cents) |
| stg_products | 10 / 10 | id, name, type, description equal | price columns swapped (`product_price` holds cents); flags are 1/0 instead of booleans |
| products (core) | 10 / 10 | as stg_products | as stg_products (both models are a copy of stg_products) |
| stg_supplies | 65 / 65 | supply name and cost equal on key (supply_id, product_id) | reference has no join (ours: Normal Join to products, drops nothing on this data); `supply_cost_cents` has no reference column (= cost × 100); `is_perishable` always 0 vs a boolean; reference `supply_uuid` has no counterpart |
| supplies (core) | 65 / 65 | as stg_supplies | as stg_supplies (both marts are a copy of stg_supplies) |
| customers (core) | 935 / 935 | id, name, lifetime orders, first and last order date, customer type equal | lifetime spend, pretax spend and tax are the reference × 100 (they sum stg_orders columns that hold cents after the swap) |
| order_items (core) | 90,900 / 90,900 | ids, day, product name, supply cost per product equal | product price × 100 (swap); flags 1/0; `has_perishable_supply` always 0; `product_type` has no reference column |
| 7 failed models | — | converter error | each raises `converter: model <name>: ...` when compiled on its own; in `dbt build` 2 report it directly (stg_locations, orders), 5 are skipped because an upstream failed |

Updated after the Joiner and the Aggregator (Tier 2, below). The generated group-key
`not_null` tests for the two Aggregators pass.

- Every known difference is checked twice: the reference expression that reproduces our
  column must give 0 rows either way, and a naive same-name comparison must differ (so
  the difference is real, not vacuous).
- dbt skips a model whose upstream failed, so it never compiles it. To show that every
  failed model raises the converter error, the test compiles each one on its own with
  dbt's in-process runner and one parsed manifest, in a child process (dbt's thread
  pools printed a harmless `WinError 6` traceback at interpreter exit on Windows).

## Tier 2: Joiner (2026-11-30)

Sources (checked by the user against the documentation; my plan was written from
memory because docs.informatica.com refused automated fetches with HTTP 403):
- Informatica Developer Transformation Guide, "Join Types": master outer "keeps all
  rows of data from the detail source and the matching rows from the master source";
  detail outer the reverse; full outer keeps both.
- PowerCenter 10.5 Transformation Guide, "Defining a Join Condition": "The Joiner
  transformation does not match null values." Both ports in a condition must have the
  same datatype.

Decisions:
- Master side = ports with `MASTER` in `PORTTYPE`; every other port is detail. Neither
  instance order nor condition operand order decides it.
- SQL, detail aliased `d`, master `m` (also covers a self-join):
  Normal `d inner join m`; Master Outer `d left join m`; Detail Outer `m left join d`;
  Full Outer `d full outer join m`. SQL equality never matches NULL, as in Informatica.
- The condition is parsed with the expression parser: only `=` between one master and
  one detail port, as plain port names, combined with AND. Ports are found
  case-insensitively and followed through their connector to the upstream column
  (`CUSTOMER_ID1` → `m.customer_id`). Different datatypes on the two ports fail the
  model explicitly instead of letting DuckDB cast (user's request).
- Unsupported (fail the model): other join types, `Case Sensitive String Comparison =
  NO`, a `Transformation Scope` other than `All Input`, a side that reads from more
  than one upstream instance, an input default on a Joiner port (it would make NULL
  keys join). `Sorted Input` is ignored (a performance hint).
- Only demanded output ports are selected; key ports are always read. The join itself
  does not depend on the selected columns, so pruning cannot change the row count.
- Joiner ports are not "pass-through" for the not_null trace: an outer join can produce
  NULLs that do not come from the source.
- Tests: the user's fixture (master 1, 2, 2; detail 2, 3, NULL) for all four join types
  in DuckDB, NULL keys on both sides, swapped `PORTTYPE`, multi-key AND, every
  unsupported case. The anti-hard-coding test now also covers `STG_SUPPLIES`, through
  the Joiner.
- Result on the sample: `stg_supplies` converts and core `supplies` builds; every other
  failing model still needs an Aggregator (Tier 2) or Tier 3 constructs.

## Final review (2026-11-30)

Reviewed the repository as a reviewer would. Fixed (trivial):
- The reference build needed an absolute `JAFFLE_DUCKDB` and Git Bash's `pwd -W`
  (Windows only). The profile now defaults to `reference/jaffle_shop.duckdb`, relative to
  the current directory (checked: dbt-duckdb resolves it against the current directory).
- No documented way to build the generated project by hand: `reference/profiles.yml` now
  also has the `flowline_demo_jaffleshop` profile (schema `converted`), and the README
  gives the command.
- CLAUDE.md commands used Windows-only venv paths.
- SPEC section 8 said "all generated models compile and run", which contradicts the
  deliberate loud failures.
- README notes the Windows long-path limit (below).

Reproduction check: a clean clone of `tier1` in a temporary directory, following the
README. `pip install -r requirements.txt` **failed** with "No such file or directory":
a dbt-core dependency (`metricflow_semantics`) installs files with very long names and
the temporary path exceeded Windows' 260-character limit. Everything after the install
was verified from the clean clone with this project's venv (same pinned
requirements): reference build PASS=43, `reference/jaffle_shop.duckdb` created at the
documented place, 235 tests passed including end-to-end.

Not fixed (listed for the author):
- `docs/agent_prompts.md` and `docs/agent_conversation.md` are linked from the README but
  do not exist yet.
- `requirements.txt` pins only the four top-level packages; transitive dependencies
  (dbt-adapters, dbt-common, …) are not locked.
- The Filter transformation is tested only on synthetic fixtures: the sample's only
  Filter is in the enriched mapping, behind unsupported constructs.
- The full install from a clean clone was not verified end to end on this machine
  because of the path limit above.
- `tests/test_emitter.py` reuses builders from `tests/test_transforms.py`
  (test-to-test import).

## Tier 2: Aggregator (2026-11-30)

Sources (checked by the user against the documentation; my plan marked these as
unverified because docs.informatica.com refused automated fetches):
- PowerCenter 10.5.1 Transformation Language Reference, "Aggregate Functions and
  Nulls": by default nulls are treated as NULL; an all-null group gives COUNT 0 and NULL
  for the other aggregate functions; the Integration Service can be configured to treat
  nulls as 0 (a server setting, not in the export: listed risk).
- PowerCenter 10.5 Transformation Guide, "Group By Ports": "The Integration Service
  typically returns the last row of each group (or the last row received)" and "If you
  do not group values, the Integration Service returns one row for all input rows."
- Developer Transformation Guide, "Group By Ports": the service "does not create a group
  when a group by port contains null values". The PowerCenter page has a matching
  "Default Values" subsection the user could not read in full.

Decisions:
- One CTE per Aggregator: `select … from <upstream> group by <group-by input columns>`.
  Group-by ports are always read (they shape the groups), even when not demanded.
- Port classes: group-by (`EXPRESSIONTYPE="GROUPBY"`, now parsed); aggregate (the
  expression contains SUM, COUNT, MIN or MAX, including `SUM(A * B)`,
  `SUM(A) / COUNT(A)`, `COUNT(*)`, `SUM(IIF(…))`); neither. Inside an aggregate call any
  input port may be used; outside one only group-by ports, otherwise the model fails.
- "Neither" ports: an expression over group-by ports only is emitted as is; anything
  else becomes `any_value(…)` with a warning and a generated singular dbt test that
  returns the groups with more than one value (NULL counts as a value). It proves
  equivalence on the data it runs on, not in general. No such port in the sample.
- NULL group keys: SQL makes one group, Informatica none. Not emulated silently: SQL
  grouping is kept, a warning is reported per group-by port and a singular test returns
  the input rows whose group-by value is NULL (it fails on the fixture's NULL keys and
  passes on the sample).
- Fails the model: no group-by port (one row for all input; empty-input behaviour
  unknown), conditional aggregates `SUM(x, cond)`, nested aggregates, other aggregate
  functions (AVG, MEDIAN, FIRST, LAST, …), variable ports in an Aggregator, a
  `Transformation Scope` other than `All Input`, an Aggregator reading from several
  instances. `Sorted Input` is ignored, as for the Joiner. Session setting
  `Incremental Aggregation` is `NO` in all three sessions.
- Singular tests are written to `tests/` of the generated project
  (`<model>__<aggregator>__<port>__<check>.sql`): the model's CTEs up to the
  Aggregator's input, then the query returning failing rows.
- All 9 Aggregators in the sample have group-by ports and only single SUM/COUNT/MIN/MAX
  outputs.
- Result on the sample: core `customers` and `order_items` convert (9 of 16 models);
  core `orders` still fails on the stateful variable port only.

Findings in the XML (no effect on this data, so not visible in the comparison):
- `JNR_CUSTOMERS_ORDERS` (core `customers`) is a Master Outer Join with the customers as
  master: customers without orders would be dropped. The reference left-joins the
  customers. Every customer has orders here.
- `JNR_ADD_SUPPLY_COST` (core `order_items`) is a Master Outer Join with the order items
  as master: items whose product has no supplies would be dropped, and a product with
  supplies but no items would produce a row with NULL item columns. Every product has
  supplies and is ordered here.

## Fixes after an independent code review (2026-12-01)

An independent AI code review of the submitted snapshot (commit `5e00fa0`) found the
defects below. Each was fixed with tests written first and seen failing. No new
transformations were added. `examples/output` did not change when regenerated (checked
with `git diff`), and the full suite including end-to-end passed: 286 tests.

- **Unary minus/plus** printed a non-atomic operand without parentheses (see Mistakes).
  `_Translator.unary` now uses `_wrap(operand)`. Regression tests evaluated in DuckDB
  (A = 2, B = 3): `-(A+B)` = -5, `-(A-B)*2` = 2, `-(A*B)` = -6, `+(A+B)` = 5,
  `- -A` = 2, `-(-(A+B))` = 5.
- **Missing `OWNERNAME`**: the SQL used `source('', …)` while `sources.yml` named the
  source `default`. A source definition without an owner is now an explicit error for
  the models that read it, and `sources.yml` leaves it out.
- **Exit code**: the CLI exited 1 only for failed models; folder-level errors (such as
  an ambiguous `ref()`) now also give exit code 1 (0 with `--allow-unsupported`).
- **Output paths**: mapping, model and test names become paths. Names containing `/`,
  `\`, `:` (a Windows drive prefix) or `..`, and names that collide after lower-casing
  (as on a case-insensitive file system), are refused with exit code 2 before anything
  in the output directory is deleted or written.

## Risks (for the README)

- Master/detail direction in outer joins; NULL keys in joins.
- Router groups that overlap, NULL in router conditions.
- Aggregator "last row" ports.
- Port-level precision/scale not applied (high precision off; unverified semantics).
- Two-digit year century in `TO_DATE(..., 'YY')`.
- Division by zero: `inf` in DuckDB; Informatica's behaviour unverified.
- `||` with NULL operands (unverified Informatica semantics).
- Input `ERROR(...)` defaults reject NULL rows in Informatica; we keep them and test.
- Aggregator: the Integration Service option to treat nulls as 0 in aggregates is not in
  the export; NULL group keys (no group in Informatica, one in SQL; a test checks);
  "neither" ports via `any_value()` (a test checks one value per group).
- Reference project mismatch, in structure and in logic.

## Mistakes

- (Claude, analysis) A first check of "supply SKUs missing from products" reported all
  of them missing. Cause: CRLF line endings in `raw_products.csv`. Found because the
  result contradicted the join row counts; fixed by stripping `\r`.
- (Claude, analysis) Tried to check DuckDB semantics with an existing venv that had no
  `duckdb`; the checks were deferred instead of assumed.
- (Claude, step 0) duckdb 2.0 removed `fetchone()` on relations; use `fetchall()`.
- (Claude, step 3) The "red" check before implementing used `git stash`, which ignores
  untracked files, so it ran against the new module. Redone by moving the module aside.
- (Claude, step 3) Two test bugs found on the first run: `pytest.raises(match="expected ')'")`
  is an invalid regex (fixed with `re.escape`), and the sample has exactly 200
  expressions, not more than 200.
- (Claude, steps 3–4; found by the user checking the documentation) Wrong operator
  precedence. I put `||` on the level of `+ -` and NOT below comparisons (as in SQL)
  without checking the reference, and wrote "our reading" instead of citing it. The
  PowerCenter 10.5 Transformation Language Reference, "Operator Precedence", has `||`
  below `+ -` and NOT as a unary operator above `* / %`. Consequence: `NOT A = B` was
  translated as SQL `not (A = B)`, which differs from Informatica's `(NOT A) = B`
  (A = 2, B = 1 gives TRUE instead of FALSE). Fixed in the parser; the printer now
  parenthesises every non-atomic operand; a DuckDB test evaluates the printed SQL for
  this case. `^=` was already supported and tested. The sample's only NOT
  (`NOT ISNULL(...)`) was not affected.
- (Claude, step 4) Stated "Informatica raises a row error" on division by zero without
  a source. Now marked unverified.
- (Claude, Joiner) Two new Joiner tests passed before the Joiner existed, so they could
  not fail. The operand-order test compared two models that both failed with the same
  error SQL; an error-message check matched the substring "port" inside "supported".
  Found by listing which tests passed before implementing; both tightened (the first now
  asserts the models did not fail, the second matches "plain port names").
- (Claude, smaller test slips, all caught before commit) A garbled assertion in
  `test_translate.py` (fixed before the first run); a filler test in `test_emitter.py`
  that tested nothing (removed); the anti-hard-coding test asserted that `raw_customers`
  is absent from the variant SQL although the unrenamed Source Qualifier instance
  `SQ_RAW_CUSTOMERS` legitimately produces that CTE name (now checks the `source()`
  call); the Joiner fixture helper sorted rows containing NULLs with `sorted()`, which
  raises in Python (now sorts by `repr`).
- (User, Aggregator fixture; found by the user checking the documentation) The fixture
  expectation "two rows with a NULL group key form one group" was the user's, and my
  plan had accepted it as supported. The Developer Transformation Guide, "Group By
  Ports", says the service does not create a group for NULL group-by values. Changed to:
  keep SQL grouping, generate a test that the group-by inputs are never NULL, and make
  the fixture's NULL keys fail that test.
- (Claude, step 8) In the chat I first read core `supplies` as a failed model; it had
  converted and was only skipped by dbt because its upstream `stg_supplies` failed.
  Found by compiling it on its own, which succeeded.
- (Claude, steps 4 and the precedence fix; found by an independent AI code review of the
  submitted snapshot, commit `5e00fa0`, not by the agent or the user) Unary minus/plus
  did not parenthesise a non-atomic operand: `_Translator.unary` used `operand.text`
  instead of `_wrap(operand)`, so `-(A+B)` printed as `(-a + b)`. Reproduced in DuckDB:
  with A = 2, B = 3, `-(A+B)` gave 1 instead of -5 and `-(A-B)*2` gave -10 instead of 2.
  The precedence fix had made every binary operand parenthesised but left this case, and
  its note only checked that `- -x` cannot become a `--` comment. The sample has no unary
  minus, so no generated model was affected.
