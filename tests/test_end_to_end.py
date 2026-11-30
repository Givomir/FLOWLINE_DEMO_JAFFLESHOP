"""End to end: convert the sample, build it with dbt into schema `converted` of the
reference DuckDB, and compare with the dbt-labs/jaffle-shop models in schema `main`.

Needs the reference database (see NOTES.md, "Environment and reference build");
skipped when it is missing. Comparisons are row counts plus EXCEPT ALL in both
directions. Column maps and known differences live here, in the test, never in the
converter.
"""

import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from converter.cli import main

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "FLOWLINE_DEMO_JAFFLESHOP.xml"
REFERENCE = ROOT / "reference" / "jaffle_shop.duckdb"
DBT = Path(sys.executable).with_name("dbt.exe" if sys.platform == "win32" else "dbt")

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not REFERENCE.exists(), reason="reference DuckDB not built (see NOTES.md)"),
]

CONVERTED = ["stg_customers", "stg_order_items", "stg_orders", "stg_products", "stg_supplies", "products", "supplies",
             "customers", "order_items"]
FAILED = [
    "stg_locations", "orders",
    "customer_360", "order_financials", "order_item_enriched", "product_daily_performance", "store_daily_kpis",
]

# Compiles each failed model on its own (dbt stops at the first compile error, and skips a
# model whose upstream failed). In-process dbt with one parsed manifest, in a child
# process so that dbt's thread pools do not outlive the test session.
COMPILE_EACH = """
import json, sys
from dbt.cli.main import dbtRunner
project, profiles, names = sys.argv[1], sys.argv[2], sys.argv[3:]
common = ["--project-dir", project, "--profiles-dir", profiles, "--quiet"]
runner = dbtRunner(manifest=dbtRunner().invoke(["parse", *common]).result)
out = {}
for name in names:
    res = runner.invoke(["compile", "--select", name, *common])
    out[name] = str(res.exception) if res.exception else "compiled"
print("RESULT" + json.dumps(out))
"""


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    out = tmp / "out"
    assert main([str(SAMPLE), "--out", str(out), "--allow-unsupported"]) == 0
    (tmp / "profiles.yml").write_text(
        "flowline_demo_jaffleshop:\n"
        "  target: dev\n"
        "  outputs:\n"
        f"    dev: {{type: duckdb, path: '{REFERENCE.as_posix()}', schema: converted}}\n"
    )
    dbt = subprocess.run(
        [str(DBT), "build", "--project-dir", str(out), "--profiles-dir", str(tmp)],
        capture_output=True, text=True,
    )
    assert dbt.returncode == 1, dbt.stdout[-2000:]  # failed models make the build fail, loudly
    results = json.loads((out / "target" / "run_results.json").read_text())
    statuses = {r["unique_id"].split(".")[2]: (r["status"], r["message"] or "") for r in results["results"]}
    compiled = subprocess.run(
        [sys.executable, "-c", COMPILE_EACH, str(out), str(tmp), *FAILED], capture_output=True, text=True,
    )
    line = next(x for x in compiled.stdout.splitlines() if x.startswith("RESULT"))
    return statuses, json.loads(line[len("RESULT"):])


@pytest.fixture(scope="module")
def db(build):
    con = duckdb.connect(str(REFERENCE), read_only=True)
    yield con
    con.close()


def count(db, sql):
    return db.sql(f"select count(*) from ({sql})").fetchall()[0][0]


def except_all(db, ours, ref):
    """Rows only in ours, rows only in the reference (multiset difference)."""
    return count(db, f"{ours} except all {ref}"), count(db, f"{ref} except all {ours}")


# --- dbt statuses ----------------------------------------------------------------


def test_converted_models_build_and_the_not_null_test_passes(build):
    statuses, _ = build
    for name in CONVERTED:
        assert statuses[name][0] == "success", name
    tests = {k: v[0] for k, v in statuses.items() if "not_null" in k}
    assert tests == {
        "not_null_stg_order_items_order_id": "pass",
        # generated for the Aggregators: Informatica forms no group for a NULL group-by value
        "customers__agg_orders_by_customer__customer_id__group_key_not_null": "pass",
        "order_items__agg_supplies_by_product__product_id__group_key_not_null": "pass",
    }


@pytest.mark.parametrize("name", FAILED)
def test_failed_model_raises_the_converter_error(build, name):
    statuses, compiled = build
    assert f"converter: model {name}:" in compiled[name]
    status, message = statuses[name]
    if status == "error":  # built directly: the build itself reports the converter error
        assert "converter: model" in message
    else:  # its upstream failed first, so dbt skipped it
        assert status == "skipped"


# --- data ------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["stg_customers", "stg_order_items"])
def test_exact_match(db, name):
    assert count(db, f"select * from converted.{name}") == count(db, f"select * from main.{name}")
    assert except_all(db, f"select * from converted.{name}", f"select * from main.{name}") == (0, 0)


# Per model: the key, columns equal to a reference column, and known differences as
# (our column, reference expression that reproduces it, why).
MAPS = {
    "stg_orders": {
        "key": ("order_id", "order_id"),
        "equal": [("customer_id", "customer_id"), ("location_id", "location_id"), ("ordered_at_day", "ordered_at")],
        "known": [
            ("subtotal_cents", "cast(subtotal as decimal(15,0))", "swapped connector: dollars, cast to NUMBER(15,0)"),
            ("tax_paid_cents", "cast(tax_paid as decimal(15,0))", "swapped connector: dollars, rounded by NUMBER(15,0)"),
            ("order_total_cents", "order_total", "swapped connector: dollars"),
            ("subtotal", "subtotal_cents", "swapped connector: cents"),
            ("tax_paid", "tax_paid_cents", "swapped connector: cents"),
            ("order_total", "order_total_cents", "swapped connector: cents"),
        ],
    },
    "stg_products": {
        "key": ("product_id", "product_id"),
        "equal": [("product_name", "product_name"), ("product_type", "product_type"),
                  ("product_description", "product_description")],
        "known": [
            ("product_price_cents", "cast(product_price as decimal(15,0))", "swapped connector: dollars"),
            ("product_price", "product_price * 100", "swapped connector: cents"),
            ("is_food_item", "case when is_food_item then 1 else 0 end", "1/0 instead of boolean"),
            ("is_drink_item", "case when is_drink_item then 1 else 0 end", "1/0 instead of boolean"),
        ],
    },
}
MAPS["products"] = MAPS["stg_products"]  # the reference mart is select * from stg_products; so is ours
# The reference stg_supplies has no join; ours inner-joins supplies to products (Normal
# Join). Every supply SKU exists in products and product SKUs are unique, so the join
# shows only in the row count. supply_id is not unique: the key is (supply_id, product_id).
# The reference supply_uuid has no counterpart.
MAPS["stg_supplies"] = {
    "key": ("supply_id, product_id", "supply_id, product_id"),
    "equal": [("supply_name", "supply_name"), ("supply_cost", "supply_cost")],
    "known": [
        ("supply_cost_cents", "supply_cost * 100", "no reference column: the raw cost in cents"),
        ("is_perishable", "0", "the XML tests 'Y'/'1', the data holds true/false: always 0; reference is boolean"),
    ],
}
MAPS["supplies"] = MAPS["stg_supplies"]  # both marts are a copy of stg_supplies
# Core customers: Aggregator by customer, then a Master Outer Join with customers as the
# master side (customers without orders would be dropped; none in this data).
MAPS["customers"] = {
    "key": ("customer_id", "customer_id"),
    "equal": [("customer_name", "customer_name"), ("lifetime_orders", "count_lifetime_orders"),
              ("first_order_date", "first_ordered_at"), ("last_order_date", "last_ordered_at"),
              ("customer_type", "customer_type")],
    "known": [
        ("lifetime_spend", "lifetime_spend * 100", "sums stg_orders.order_total, which holds cents (swap)"),
        ("lifetime_spend_pretax", "lifetime_spend_pretax * 100", "sums stg_orders.subtotal: cents (swap)"),
        ("lifetime_tax_paid", "lifetime_tax_paid * 100", "sums stg_orders.tax_paid: cents (swap)"),
    ],
}
# Core order_items: Normal Joins to orders and products, Aggregator of supplies by
# product, Master Outer Join with the items as the master side (items whose product has
# no supplies would be dropped; none in this data). The reference has no product_type
# and no has_perishable_supply.
MAPS["order_items"] = {
    "key": ("order_item_id", "order_item_id"),
    "equal": [("order_id", "order_id"), ("product_id", "product_id"), ("ordered_at_day", "ordered_at"),
              ("product_name", "product_name"), ("supply_cost_per_product", "supply_cost")],
    "known": [
        ("product_price", "product_price * 100", "stg_products.product_price holds cents (swap)"),
        ("is_food_item", "case when is_food_item then 1 else 0 end", "1/0 instead of boolean"),
        ("is_drink_item", "case when is_drink_item then 1 else 0 end", "1/0 instead of boolean"),
        ("has_perishable_supply", "0", "no reference column; always 0 because is_perishable is"),
    ],
}


def select(table, schema, key, columns):
    return f"select {key}, {', '.join(columns)} from {schema}.{table}"


@pytest.mark.parametrize("name", sorted(MAPS))
def test_mapped_model(db, name):
    m = MAPS[name]
    ours_key, ref_key = m["key"]
    assert count(db, f"select * from converted.{name}") == count(db, f"select * from main.{name}")
    equal = except_all(
        db,
        select(name, "converted", ours_key, [o for o, _ in m["equal"]]),
        select(name, "main", ref_key, [r for _, r in m["equal"]]),
    )
    assert equal == (0, 0)
    known = except_all(
        db,
        select(name, "converted", ours_key, [o for o, _, _ in m["known"]]),
        select(name, "main", ref_key, [r for _, r, _ in m["known"]]),
    )
    assert known == (0, 0), "a known difference is not explained by its reference expression"


def test_known_differences_are_real(db):
    """The differences exist: naive same-name comparisons fail."""
    joined = "from converted.stg_orders o join main.stg_orders r using (order_id)"
    assert count(db, f"select 1 {joined} where o.subtotal <> r.subtotal") > 0
    assert count(db, f"select 1 {joined} where o.tax_paid_cents <> r.tax_paid") > 0  # rounding loss
    types = dict(db.sql(
        "select table_schema, data_type from information_schema.columns "
        "where table_name = 'stg_products' and column_name = 'is_food_item'"
    ).fetchall())
    assert (types["converted"], types["main"]) == ("DECIMAL(1,0)", "BOOLEAN")
    assert count(db, "select 1 from main.stg_supplies where is_perishable_supply") > 0  # ours is always 0
