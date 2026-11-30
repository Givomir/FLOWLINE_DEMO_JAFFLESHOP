"""Anti-hard-coding: rename tables, instances and ports consistently and shuffle the XML.

The converted models of the original and of the variant must produce the same data in
DuckDB (compared by position: the renamed columns keep their order). If the converter
depended on any sample name or on document order, this would break.
"""

import random
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import pytest

from converter.dialect import sql_type
from converter.parser import parse_file
from converter.transforms import convert_folder

SAMPLE = Path(__file__).parent.parent / "FLOWLINE_DEMO_JAFFLESHOP.xml"
STAGING = "m_FL_JS_STAGING_FULL"
WORD = r"(?<![A-Za-z0-9_$]){}(?![A-Za-z0-9_])"


# --- consistent renames on the XML tree ------------------------------------------


def _mappings(folder):
    return folder.findall("MAPPING")


def rename_instance(mapping, old, new):
    for i in mapping.findall("INSTANCE"):
        if i.get("NAME") == old:
            i.set("NAME", new)
        for a in i.findall("ASSOCIATED_SOURCE_INSTANCE"):
            if a.get("NAME") == old:
                a.set("NAME", new)
    for c in mapping.findall("CONNECTOR"):
        for attr in ("FROMINSTANCE", "TOINSTANCE"):
            if c.get(attr) == old:
                c.set(attr, new)
    for t in mapping.findall("TARGETLOADORDER"):
        if t.get("TARGETINSTANCE") == old:
            t.set("TARGETINSTANCE", new)


def rename_port(mapping, transformation, old, new):
    """Rename a port of a transformation, its connectors and references in its expressions."""
    t = next(t for t in mapping.findall("TRANSFORMATION") if t.get("NAME") == transformation)
    for f in t.findall("TRANSFORMFIELD"):
        if f.get("NAME") == old:
            f.set("NAME", new)
        if f.get("EXPRESSION"):
            f.set("EXPRESSION", re.sub(WORD.format(re.escape(old)), new, f.get("EXPRESSION")))
    instances = {i.get("NAME") for i in mapping.findall("INSTANCE") if i.get("TRANSFORMATION_NAME") == transformation}
    for c in mapping.findall("CONNECTOR"):
        if c.get("FROMINSTANCE") in instances and c.get("FROMFIELD") == old:
            c.set("FROMFIELD", new)
        if c.get("TOINSTANCE") in instances and c.get("TOFIELD") == old:
            c.set("TOFIELD", new)


def rename_table(folder, old, new):
    """Rename a table everywhere it is defined (source and/or target) and referenced."""
    for el in folder.findall("SOURCE") + folder.findall("TARGET"):
        if el.get("NAME") == old:
            el.set("NAME", new)
    for m in _mappings(folder):
        for i in m.findall("INSTANCE"):
            if i.get("TYPE") in ("SOURCE", "TARGET") and i.get("TRANSFORMATION_NAME") == old:
                i.set("TRANSFORMATION_NAME", new)


def rename_column(folder, table, old, new):
    """Rename a column of a table definition (source and target) and the connectors that use it."""
    for el in folder.findall("SOURCE") + folder.findall("TARGET"):
        if el.get("NAME") == table:
            for f in el.findall("SOURCEFIELD") + el.findall("TARGETFIELD"):
                if f.get("NAME") == old:
                    f.set("NAME", new)
    for m in _mappings(folder):
        instances = {i.get("NAME") for i in m.findall("INSTANCE")
                     if i.get("TYPE") in ("SOURCE", "TARGET") and i.get("TRANSFORMATION_NAME") == table}
        for c in m.findall("CONNECTOR"):
            if c.get("FROMINSTANCE") in instances and c.get("FROMFIELD") == old:
                c.set("FROMFIELD", new)
            if c.get("TOINSTANCE") in instances and c.get("TOFIELD") == old:
                c.set("TOFIELD", new)


def shuffle_children(parent, tag, rng):
    children = parent.findall(tag)
    for c in children:
        parent.remove(c)
    rng.shuffle(children)
    for c in children:
        parent.append(c)


def make_variant(path: Path) -> Path:
    tree = ET.parse(SAMPLE)
    folder = tree.getroot().find("./REPOSITORY/FOLDER")
    staging = next(m for m in _mappings(folder) if m.get("NAME") == STAGING)
    rng = random.Random(20261130)

    rename_table(folder, "RAW_CUSTOMERS", "SRC_CLIENTS")           # a source table
    rename_instance(staging, "RAW_CUSTOMERS", "SRC_CLIENTS_A")      # ... and its instance
    rename_table(folder, "STG_CUSTOMERS", "TGT_CLIENTS")           # a target (also read by the marts)
    rename_instance(staging, "STG_CUSTOMERS", "TGT_CLIENTS_I")
    rename_column(folder, "RAW_ORDERS", "STORE_ID", "SHOP_KEY")    # a source column
    rename_column(folder, "STG_ORDERS", "ORDER_ID", "ORDER_KEY")   # a target column
    rename_port(staging, "SQ_RAW_ORDERS", "CUSTOMER", "BUYER")     # Source Qualifier port
    rename_port(staging, "EXP_ORDERS", "SUBTOTAL_IN", "GROSS_IN")  # input port used in an expression
    rename_port(staging, "EXP_ORDERS", "ORDERED_AT", "PLACED_TS")  # input port inside a nested call
    rename_port(staging, "EXP_PRODUCTS", "TYPE", "KIND")           # used in IIF(UPPER(LTRIM(RTRIM(..))))
    rename_port(staging, "SRT_ORDERS", "TAX_PAID", "TAX_X")        # pass-through port
    rename_instance(staging, "EXP_PRODUCTS", "CALC_PRODUCTS")      # instance name != transformation name
    for m in _mappings(folder):
        for tag in ("INSTANCE", "CONNECTOR", "TRANSFORMATION"):
            shuffle_children(m, tag, rng)
    tree.write(path, encoding="Windows-1252", xml_declaration=True)
    return path


# --- data and execution ----------------------------------------------------------


def create_sources(con, folder, rows=25):
    """Same synthetic values by column position, whatever the names are."""
    base = datetime(2024, 9, 1, 7, 30)
    for source in folder.sources.values():
        if not source.owner or source.owner.upper() != "RAW":
            continue
        schema = source.owner.lower()
        con.sql(f"create schema if not exists {schema}")
        columns = ", ".join(f"{f.name.lower()} {sql_type(f.datatype, f.precision, f.scale)}" for f in source.fields)
        con.sql(f"create table {schema}.{source.name.lower()} ({columns})")
        for i in range(rows):
            values = []
            for j, f in enumerate(source.fields):
                if j > 0 and (i + j) % 7 == 0:
                    values.append("null")
                elif f.datatype.lower() in ("date", "timestamp"):
                    values.append(f"timestamp '{base + timedelta(hours=29 * i + j)}'")
                elif f.datatype.lower().startswith("number"):
                    values.append(str(((i * 37 + j * 11) % 1000) / (100 if f.scale else 1)))
                else:
                    # Plain values so that conditions such as IIF(UPPER(TRIM(x)) = ...) are sometimes true.
                    # k<n> values sometimes equal another table's key, so joins match some rows.
                    values.append(f"'{['jaffle', ' Beverage ', 'Y', '1', f'k{i % 7}'][(i + j) % 5]}'" if j else f"'k{i}'")
            con.sql(f"insert into {schema}.{source.name.lower()} values ({', '.join(values)})")


def runnable(sql):
    return re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", sql)


def staging_models(folder):
    models, _ = convert_folder(folder)
    return {m.instance: m for m in models if m.mapping == STAGING}


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    original = parse_file(SAMPLE)
    variant = parse_file(make_variant(tmp_path_factory.mktemp("variant") / "variant.xml"))
    return original, variant


# Original target instance -> variant target instance.
TARGETS = {
    "STG_CUSTOMERS": "TGT_CLIENTS_I",
    "STG_ORDERS": "STG_ORDERS",
    "STG_ORDER_ITEMS": "STG_ORDER_ITEMS",
    "STG_PRODUCTS": "STG_PRODUCTS",
    "STG_SUPPLIES": "STG_SUPPLIES",  # through the Joiner
}


def test_variant_really_differs(pair):
    original, variant = pair
    a, b = staging_models(original), staging_models(variant)
    assert "{{ source('raw', 'src_clients') }}" in b["TGT_CLIENTS_I"].sql
    assert "'raw_customers'" not in b["TGT_CLIENTS_I"].sql
    assert "order_key" in b["STG_ORDERS"].sql and "shop_key" in b["STG_ORDERS"].sql
    assert "calc_products" in b["STG_PRODUCTS"].sql
    assert a["STG_ORDERS"].sql != b["STG_ORDERS"].sql
    assert list(original.mappings[STAGING].instances) != list(variant.mappings[STAGING].instances)


def test_same_models_fail_and_convert(pair):
    original, variant = pair
    a, b = staging_models(original), staging_models(variant)
    status = lambda models: sorted((m.failed, m.name) for m in models.values())  # noqa: E731
    assert [f for f, _ in status(a)] == [f for f, _ in status(b)]
    assert {k for k, m in a.items() if not m.failed} == set(TARGETS)


@pytest.mark.parametrize("original_target", sorted(TARGETS))
def test_variant_produces_the_same_data(pair, original_target):
    original, variant = pair
    a = staging_models(original)[original_target]
    b = staging_models(variant)[TARGETS[original_target]]
    con_a, con_b = duckdb.connect(), duckdb.connect()
    create_sources(con_a, original)
    create_sources(con_b, variant)
    rows_a = con_a.sql(runnable(a.sql)).fetchall()
    rows_b = con_b.sql(runnable(b.sql)).fetchall()
    assert rows_a  # not vacuous
    assert sorted(rows_a, key=repr) == sorted(rows_b, key=repr)
