# CLAUDE.md

Instructions for coding agents working in this repository.

## What this project is

A converter from Informatica PowerCenter mapping XML to dbt models. `SPEC.md` is the
source of truth. Read it before making changes. If a change conflicts with the spec,
stop and say so instead of changing the behaviour.

The converter is deterministic Python code. Do not call an LLM or any external service
at runtime.

## Hard rules

- **Never hard-code the jaffle shop output.** Every line of generated SQL must come from
  the XML. Do not copy SQL from the reference project into the converter or its
  templates.
- **Reproduce the XML faithfully; never "fix" source logic.** If the mapping looks wrong
  (swapped connectors, a condition that can never be true), convert it as it is and
  record the suspected trap in `NOTES.md`.
- **Never drop logic silently; fail loudly.** An unsupported construct on the path of a
  connected target column produces an entry in `conversion_report.md` **and** a model
  that fails to compile:
  `{% if execute %}{{ exceptions.raise_compiler_error("converter: <reason>") }}{% endif %}`.
  The `execute` guard is required: without it dbt fails while parsing the whole
  project, not only the one model (checked on dbt-core 1.12, see `NOTES.md`).
  An unsupported construct that feeds no connected column is a report warning only.
- **Translate expressions with the parser**, not with regex replacements.
- **Every transformation type and every expression function has a unit test.** Add the
  test in the same change as the code.
- Do not invent Informatica semantics. If unsure (join direction, router defaults,
  function arguments), say so and point to the doc that needs checking.

## How the XML works (easy to get wrong)

- An `INSTANCE` is not a table: its table is in `TRANSFORMATION_NAME`. One table can
  appear as several instances (`STG_CUSTOMERS`, `STG_CUSTOMERS1`); each is its own CTE.
- Transformations belong to one mapping; the same name can exist in another mapping.
- `CONNECTOR`s link field to field and can rename (`ID → CUSTOMER_ID`,
  `CUSTOMER_ID → CUSTOMER_ID1`). Track fields per instance, never by name alone.
- A table written by one mapping and read by another becomes `ref()`, not `source()`.
- Ignore session and workflow settings; `Pre SQL TRUNCATE` means materialize as `table`.

## Semantics that are easy to get wrong

- Joiner `Master Outer Join` keeps all **detail** rows: `detail LEFT JOIN master`.
  Master ports have `MASTER` in `PORTTYPE`.
- Router groups are not exclusive. The DEFAULT group gets rows for which no group
  condition is true; treat NULL as false.
- Aggregator output ports that are neither group-by nor aggregates return the last row
  in Informatica: use `any_value()` and log a warning.
- `IIF(c, a)` without a false value returns `0` for numeric, `''` for string and `null`
  for date/time: the translator needs the port datatype.
- Expression local variable ports: inline them in port order; if a variable refers to
  itself or to a later port, it is stateful and unsupported.
- Sorter is dropped unless `Distinct = YES`.

## Types and casts

- Source Qualifier outputs are cast to the XML **source** field types (the raw tables
  may be typed differently, e.g. `BOOLEAN` where the XML says `varchar2`).
- The final select is cast to the XML **target** field types, with a report warning when
  a cast can lose data. Oracle rounds when storing into `NUMBER(p,s)`; DuckDB's cast
  behaviour must be covered by a test. Oracle `DATE` maps to `timestamp`. `varchar2`
  lengths are not enforced.
- Intermediate ports are **not** cast: the sessions run with high precision off, and we
  do not know the exact port-level semantics (a listed risk).
- An input-side port with an `ERROR(...)` default: do not filter rows; report a warning
  and generate a dbt `not_null` test on that column.

## Code style

- Python 3.11+ (the project venv uses 3.13). Dependencies: standard library, `pytest`,
  and `dbt-core`, `dbt-duckdb`, `duckdb` for the end-to-end test, pinned in
  `requirements.txt`. Ask before adding anything else.
- Small modules: `parser` (XML to objects), `graph`, `expressions`, `transforms`
  (one function per transformation type), `dialect` (DuckDB-specific SQL), `emitter`
  (SQL and YAML), `cli`.
- Type hints and short docstrings. No dead code.
- Generated SQL: lower-case keywords, one CTE per instance, CTE names from the instance
  names, a header comment with the source mapping and target.

## Workflow

- Work in tiers (see SPEC section 4) and in small steps. Write the tests first. After
  each step run `pytest` and show the result.
- For Joiner, Router and Aggregator: before writing the code, show the SQL you plan to
  generate for a small example and wait for confirmation.
- When you are not sure what the XML means, show the relevant XML fragment and ask.
- Keep `NOTES.md` up to date: every decision, and every mistake (yours or mine) with how
  it was found. It feeds the README.

## Commands

- Environment: `python -m venv .venv` (Python 3.13 used), activate it
  (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` elsewhere), then
  `pip install -r requirements.txt`. Do not use any other dbt installation on the machine.
- Tests: `python -m pytest`
- Reference build: see `NOTES.md` (jaffle-shop on DuckDB, profile in `reference/`).
- Convert: `python -m converter FLOWLINE_DEMO_JAFFLESHOP.xml --out out/`
- End-to-end: build `out/` with dbt against the jaffle-shop DuckDB file in schema
  `converted`, then run the comparison (see README).
