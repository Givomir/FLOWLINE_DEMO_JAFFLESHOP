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
- **Never drop logic silently.** Anything the converter cannot translate becomes a
  `-- TODO(converter): <reason>` comment in the SQL and an entry in the report.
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

## Code style

- Python 3.11+. Dependencies: standard library, `pytest`, and `duckdb` plus `dbt-duckdb`
  for the end-to-end test. Ask before adding anything else.
- Small modules: `parser` (XML to objects), `graph`, `expressions`, `transforms`
  (one function per transformation type), `dialect` (DuckDB-specific SQL), `emitter`
  (SQL and YAML), `cli`.
- Type hints and short docstrings. No dead code.
- Generated SQL: lower-case keywords, one CTE per instance, CTE names from the instance
  names, a header comment with the source mapping and target.

## Workflow

- Work in small steps. After each step run `pytest` and show the result.
- For Joiner, Router and Aggregator: before writing the code, show the SQL you plan to
  generate for a small example and wait for confirmation.
- When you are not sure what the XML means, show the relevant XML fragment and ask.
- Keep `NOTES.md` up to date: every decision, and every mistake (yours or mine) with how
  it was found. It feeds the README.

## Commands

- Tests: `pytest`
- Convert: `python -m converter FLOWLINE_DEMO_JAFFLESHOP.xml --out out/`
- End-to-end: build `out/` with dbt against the jaffle-shop DuckDB file in schema
  `converted`, then run the comparison script (see README).
