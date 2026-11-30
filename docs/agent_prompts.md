# Prompts sent to the coding agent

The prompts sent to the coding agent (Claude Code) during the session, in order and
verbatim. The agent's replies are not included; see
[agent_conversation.md](agent_conversation.md) for the full conversation.

## 1. Analysis before any code

````text
Act as a senior data engineer and software engineering collaborator.

We are building a small Informatica PowerCenter XML to dbt SQL converter for a
Product Engineer take-home exercise. The goal is to show generalisable,
deterministic conversion logic, not to reproduce hard-coded SQL for the Jaffle Shop
example.

Read CLAUDE.md and SPEC.md first. I wrote them with help from an AI assistant before
this session; treat them as a draft to check, not as verified fact. So we will work in tiers:
- Tier 1: parser, dependency graph, Source Qualifier, Expression (no stateful
  variables), Filter, connector renames, source()/ref(); the staging models, compared
  with the jaffle-shop reference data.
- Tier 2: Joiner and Aggregator, tested on small synthetic fixtures first; core marts.
- Tier 3: Router, Union, local variables, enriched marts.
Anything unsupported must fail loudly (report entry plus a dbt compiler error in the
model), never build silently wrong data.

Before writing any implementation code:

1. Inspect FLOWLINE_DEMO_JAFFLESHOP.xml programmatically (a throwaway read-only script
   is fine; do not commit it). List the mappings, sources, targets, transformation
   types, instances and connectors per mapping.
2. Check every number and claim in SPEC.md section 2 against the XML. Report each one
   as confirmed or wrong, with the evidence.
3. Reconstruct the lineage of one staging target end to end (suggest the simplest one)
   and explain its logic in plain words.
4. Identify the XML attributes that are essential for correct SQL generation.
5. List ambiguities and semantic differences between Informatica and SQL that affect
   Tier 1 and Tier 2. Do not assume undocumented semantics; mark each uncertainty and
   say how we could verify it.
6. Propose the module layout and the order of implementation for Tier 1 only, with the
   tests you would write first.

Do not hard-code table names, column names or Jaffle Shop business logic.
Prioritise correctness, simplicity and transparent limitations.
Do not write implementation code yet. Present your findings for my review and wait.
````

## 2. Decisions; step 0 (environment) and step 1 (parser)

````text
Excellent analysis. My decisions:

1. Yes: reproduce the XML faithfully, including the swapped cents/dollars connectors,
   IS_PERISHABLE and the double division in EXP_ORDERS_CALC. The converter must not
   "fix" source logic. Record every suspected trap in NOTES.md (mark
   EXP_CUSTOMER_ORDER_NUM as unverified). The end-to-end comparison asserts these as
   known differences.
2. Yes: cast the final select to the target column types, with a report warning when
   a cast can lose data. Conditions:
   - Oracle rounds when storing into NUMBER(p,s); verify DuckDB's cast behaviour with a
     test (positive, negative, .5) before relying on it.
   - Oracle DATE carries a time component: map it to timestamp. This also settles A6.
   - Do not enforce varchar2 lengths.
   - Do not cast intermediate ports (A3, high precision is off); note it as a risk.
3. Yes: cast Source Qualifier outputs to the XML source types.
4. Yes: Sorter pass-through is in Tier 1. STG_SUPPLIES and STG_LOCATIONS are expected
   loud failures until Tiers 2 and 3.
5. Yes: fail a model only when an unsupported construct is on the path of a connected
   column; unused ports become warnings.
6. Yes: fix the doc conflicts in CLAUDE.md and SPEC.md now, as a separate commit,
   before any implementation. In NOTES.md record that SPEC section 2 was accurate but
   incomplete (no Joiner/Router/Union in staging, variable ports per mapping) and that
   section 7.3 could not work, both written with AI help before this session, and how
   you found it.

Other points:
- A5: write a test for the two-digit year century we assume; list it as a risk.
- A7: ERROR() as an input default: do not filter rows silently. Report a warning and
  generate a dbt not_null test on that column.
- A4: add a DuckDB unit check that integer / 100 is not integer division.
- Environment: create a fresh venv inside this project with only dbt-core, dbt-duckdb,
  duckdb and pytest. Do not use the existing dbt 2.0.13 package. Pin the versions in
  requirements.txt.

Now do step 0 (environment, reference build, raw column types, the `{% if execute %}`
failure guard check) and step 1 (parser), tests first. Keep it small: Tier 1 only, no
abstractions we do not need yet. Stop after step 1, show me the diff and the pytest
output, and wait.
````

## 3. Block A: graph, expression parser, dialect

````text
Step 1 looks good. Commit it as its own commit.

To keep within the time budget, do the next steps in larger blocks and stop only
between blocks:

Block A, now: step 2 (graph), step 3 (expression lexer/parser) and step 4 (dialect and
SQL printing), tests first as before. Include the DuckDB checks in step 4: NUMBER(p,s)
rounding (positive, negative, .5), integer / 100, and the YY century. Also add a test
for matching a STG source definition to the target of the same name in another mapping
(the future ref()); that match must be explicit, and ambiguity must be reported.

Only implement what Tier 1 needs: no Joiner, Aggregator, Router or Union logic yet,
only their unsupported path. Keep the code small.

Commit each step separately. Stop after Block A and show me a short summary: the
commits, anything you decided on your own, anything that surprised you, and the pytest
summary line (not the full list).
````

## 4. Remote and push

````text
Add the remote https://github.com/Givomir/FLOWLINE_DEMO_JAFFLESHOP.git, check that .gitignore excludes the venv, duckdb files and dbt artifacts, check NOTES.md for local paths, and push all branches.
````

## 5. Operator precedence correction; Block B (transforms, emitter, CLI)

````text
Block A looks good. One correction first, then Block B.

Correction: I checked the official PowerCenter 10.5 Transformation Language Reference,
"Operator Precedence" (docs.informatica.com/.../operators/operator-precedence.html).
The order, highest first, is:
  1 ( )   2 unary +, -, NOT   3 *, /, %   4 +, -   5 ||
  6 <, <=, >, >=   7 =, <>, !=, ^=   8 AND   9 OR
Equal precedence is evaluated left to right.
So your `||` level is wrong, `=` below `<` is right, `^=` is missing, and NOT binds
tighter than comparisons, unlike SQL. Fix the parser to match the table, add `^=`, and
make the SQL printer parenthesise so that the SQL meaning equals the Informatica parse
(for example NOT A = B must print as (not A) = B). Write the failing tests first.
Log this in NOTES.md as an agent mistake found by checking the documentation.
Also mark the division-by-zero behaviour as unverified in NOTES.md unless you can cite
the docs.
Commit this fix on its own.

Then Block B: step 5 (transforms: SQ, Expression, Filter, Sorter, and the unsupported
path with column-level failure scope) and step 6 (emitter and CLI), tests first,
one commit per step. At the end run the CLI on the sample, show me the generated
stg_customers.sql and stg_orders.sql in full, the conversion report summary, and the
pytest summary line. Do not run the end-to-end comparison yet. Stop and wait.
````

## 6. Two changes; Block C (anti-hard-coding, end to end)

````text
Block B looks right; I reviewed both models line by line. Two changes to your own
decisions, then Block C.

1. Exit code: by default the CLI exits 1 when any model failed to convert, so CI does
   not treat a partial migration as success. Add --allow-unsupported to exit 0. Keep 2
   for malformed XML or an unsafe output directory.
2. Report every unsupported construct on the path of a connected column, not only the
   nearest one, so the report shows the full migration effort per model
   (stg_locations must list both the Union and the Router).
Commit these together.

Block C:
- Step 7, anti-hard-coding: a test that copies the sample XML, renames a source table,
  a target and several ports consistently, and shuffles instance order; converts both
  and asserts the generated models produce the same data in DuckDB.
- Step 8, end to end: convert the sample, build into schema `converted` against the
  reference DuckDB, then compare with the reference using EXCEPT ALL in both
  directions plus row counts:
  - stg_customers and stg_order_items: exact match.
  - stg_orders and stg_products: through a column map in the test, with the swapped
    cents/dollars columns, lossy casts and 1/0 flags asserted as known differences.
  - core products and supplies: compare where comparable, otherwise state why not.
  - the failed models: assert that dbt reports the converter error for them.
Commit each step. Then push tier1. Stop and show me the comparison results as a table
(model, rows ours/reference, result, known differences) and the pytest summary line.
````

## 7. Joiner: plan first

````text
Before writing code, show me for my approval:
1. The SQL you plan to generate for each join type (Normal, Master Outer, Detail Outer,
   Full Outer), with which side is master and which is detail, citing the Informatica
   Transformation Guide section you rely on.
2. The synthetic fixture with expected results that I define here:
   master keys 1, 2, 2; detail keys 2, 3, NULL.
   - Normal: detail 2 matched with both master 2 rows -> 2 rows.
   - Master Outer (keep all detail): 2,2 matched, 3 with NULL master, NULL with NULL
     master -> 4 rows.
   - Detail Outer (keep all master): 1 with NULL detail, 2,2 matched -> 3 rows.
   - Full Outer: 1, 2, 2, 3, NULL -> 5 rows.
   NULL keys never match.
3. How you parse the Join Condition (multiple conditions with AND) and how the
   renamed master ports (CUSTOMER_ID1 etc.) are resolved.
4. Which models you expect to unlock, and which will still fail and why.

Wait for my approval. After approval: tests first, implement, commit, run the
end-to-end comparison again (stg_supplies and core supplies should now be compared;
the jaffle-shop stg_supplies has no join, so state what is comparable), push tier1,
and stop with the updated results table and pytest summary.
````

## 8. Joiner: approval with citations

````text
Approved. I checked your points against the documentation:
- Join types: the Informatica Developer Transformation Guide, "Join Types": master
  outer "keeps all rows of data from the detail source and the matching rows from the
  master source"; detail outer the reverse; full outer keeps both.
- PowerCenter 10.5 Transformation Guide, "Defining a Join Condition": "The Joiner
  transformation does not match null values." It also says both ports in a condition
  must have the same datatype.
Record both citations in NOTES.md, replacing "from memory".

One addition: if the two ports of a condition have different datatypes, fail the model
explicitly instead of letting DuckDB cast implicitly; add a test.

Proceed as planned: tests first (including the NULL-on-both-sides and swapped
PORTTYPE cases), implement, commit, re-run the end-to-end comparison, push tier1, and
stop with the updated results table and the pytest summary line.
````

## 9. A short message during the Joiner work

````text
echo
echo
````

## 10. Final tasks: example output, README, repository review

````text
Implementation ends here; Aggregator, Router, Union and variable ports go to "what I
would do next". Final tasks:

1. Regenerate the output from the sample and commit it to examples/output/ (outside
   the ignored out/), so reviewers can read the generated models without running
   anything.
2. Draft README.md from evidence only (NOTES.md, the test results, git log). Sections:
   - Overview (one paragraph) and the latest results table.
   - How to run: exact commands from a clean clone, versions, how to build the
     reference DuckDB, that the end-to-end tests are skipped without it, and that they
     write a `converted` schema into the reference database.
   - Scope and assumptions; what is not handled and why, with the blocking constructs
     per failed model.
   - Where the output is most likely wrong (risks from NOTES.md, ordered by impact).
   - Findings in the XML (swapped columns, lossy casts with the 61,296 rows,
     IS_PERISHABLE, the double division in core, the unverified order-number trap).
   - Agent mistakes and how they were caught: only the ones recorded in NOTES.md, with
     the evidence (including the operator precedence, the git stash red check, and the
     weak tests). Do not add any.
   - Process: a short outline by block, and an empty section
     "Human review and assistance" for me to write.
   - Prompts: link to docs/agent_prompts.md and docs/agent_conversation.md.
   - What I would do next, ordered by risk (Aggregator first, then variable ports,
     Router/Union).
   Concise and factual, no marketing language.
3. Review the repository as a reviewer would: unnecessary code, missing reproduction
   steps, anything that only works on this machine. List the findings; fix only
   trivial ones.
Commit, push tier1, and stop.
````

## 11. Aggregator: plan first

````text
Let's add the Aggregator (the rest of Tier 2), with the same process as the Joiner:
plan first, wait for approval. Timebox about one hour.

Show me before writing code:
1. The SQL you plan to generate, and how you classify each port: GROUPBY ports,
   ports whose expression is an aggregate (including aggregates over expressions such
   as SUM(A * B) and expressions over aggregates such as SUM(A) / COUNT(A)), and
   ports that are neither.
2. For ports that are neither group-by nor aggregate: Informatica returns the value
   of the last row of the group. My proposal: any_value() plus a report warning plus a
   generated dbt test that the value is unique per group, so equivalence is proven on
   the data rather than assumed. Say if you see a better option.
3. Behaviour you rely on, with a documentation citation or marked unverified:
   NULL handling in SUM/COUNT/MIN/MAX, COUNT(*) vs COUNT(col), NULL as a group key,
   no GROUPBY port at all, and empty input with and without GROUPBY. Anything
   unverified that differs between Informatica and SQL must fail loudly or be listed
   as a risk; tell me which.
4. Anything in the sample's 9 Aggregators that you would not support (conditional
   aggregates, nested aggregates, variable ports, Sorted Input) and how it fails.
5. The fixture with expected results that I define here:
   group A: values 10, NULL, 20 -> SUM 30, COUNT(col) 2, COUNT(*) 3, MIN 10, MAX 20
   group B: only NULL -> SUM NULL, COUNT(col) 0, COUNT(*) 1
   two rows with a NULL group key -> one group
   a non-group port that is constant within the group, and one that is not (the
   generated uniqueness test must fail on the second)
   empty input with GROUPBY -> 0 rows
6. Which models you expect to unlock, which still fail and why, and what in core
   customers and order_items is comparable with the reference.

Wait for my approval.
````

## 12. Aggregator: approval with citations and a correction

````text
Approved, with one correction from the documentation. I checked item 3:

- PowerCenter 10.5.1 Transformation Language Reference, "Aggregate Functions and
  Nulls": by default nulls are treated as NULL; an all-null group gives COUNT 0 and
  NULL for the other aggregate functions; the Integration Service can be configured to
  treat nulls as 0. Keep that server option as a listed risk.
- PowerCenter 10.5 Transformation Guide, "Group By Ports": "The Integration Service
  typically returns the last row of each group (or the last row received)" and "If you
  do not group values, the Integration Service returns one row for all input rows."
  Keep "no group-by port" as a loud failure.
- NULL group keys: the Developer Transformation Guide, "Group By Ports", says the
  service "does not create a group when a group by port contains null values"; the
  PowerCenter page has a matching "Default Values" subsection I could not read in full.
  So my fixture expectation "NULL keys form one group" was wrong for Informatica.
  Do not emulate it silently: keep SQL grouping, generate a not_null test on each
  group-by input column, list it as a risk, and change the fixture so the NULL-key
  rows make that generated test fail. Record in NOTES.md that the wrong expectation
  was mine and how it was found.

Decisions:
1. The singular-test form for "neither" ports: approved.
2. Conditional aggregates stay unsupported; update SPEC §4.
3. Replace "from memory" with these citations in NOTES.md.

Proceed: tests first, implement, commit, re-run the end-to-end comparison including
core customers and order_items with the comparisons you listed, add the two join
findings to NOTES.md, update README (results table, scope, risks, "what next"), push
tier1, and stop with the updated results table and the pytest summary line.
````

## 13. Final clean-up of the README

````text
Implementation is finished. Final clean-up only, no new features:

1. README voice: the README is mine, so "I" means me. In "Agent mistakes" and
   elsewhere, change the agent's first person to "the agent". Change "Operator
   precedence (found by the user)" to "(found in review)", and record the NULL-key
   fixture expectation as a mistake found in review against the documentation.
2. Remove "git checkout tier1" from How to run; I will merge tier1 into main.
3. Replace the "Human review and assistance" placeholder with the text I paste below,
   unchanged.
4. Check that every link in the README resolves to a file in the repository, except
   docs/agent_conversation.md, which I add myself.
Commit, push tier1, and stop.
````

## 14. The "Human review and assistance" text

````text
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
````

## 15. This file

````text
Please create for me  docs/agent_prompts.md with the our conversations
````
