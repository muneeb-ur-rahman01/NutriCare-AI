"""Export the SQLAlchemy schema to docs/diagram/er-data.js for the ER diagram (er.html).

Run from the project root:  python docs/diagram/make_er.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sqlalchemy import UniqueConstraint  # noqa: E402

from nutricare import models  # noqa: E402,F401  (registers the tables)
from nutricare.db import Base  # noqa: E402


def short_type(col) -> str:
    t = str(col.type).lower()
    return t.replace("varchar", "str").replace("integer", "int").replace("boolean", "bool")


tables = {}
for t in Base.metadata.sorted_tables:
    mapper_cls = next((m.class_.__name__ for m in Base.registry.mappers if m.local_table is t), t.name)
    cols = []
    for c in t.columns:
        cols.append({
            "name": c.name, "type": short_type(c), "pk": c.primary_key, "nullable": bool(c.nullable) and not c.primary_key,
            "unique": bool(c.unique), "index": bool(c.index),
            "fk": [{"table": fk.column.table.name, "column": fk.column.name, "ondelete": fk.ondelete} for fk in c.foreign_keys],
        })
    uniques = [[col.name for col in con.columns] for con in t.constraints if isinstance(con, UniqueConstraint) and len(con.columns) > 1]
    tables[t.name] = {"class": mapper_cls, "columns": cols, "unique": uniques}

out = Path(__file__).with_name("er-data.js")
out.write_text("window.ER = " + json.dumps(tables, indent=1) + ";\n", encoding="utf-8")
print(f"wrote {out} ({len(tables)} tables, {sum(len(t['columns']) for t in tables.values())} columns)")
