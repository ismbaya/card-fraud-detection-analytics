"""
sql_runner.py - load clean CSV files into SQLite and run the project's SQL files.

Schema and view files run as scripts. Files named *_queries.sql hold named
queries ("-- name: some_query" on the line before each query); each result is
saved to outputs/sql_results/<name>.csv so the numbers behind the dashboards
can be checked. The SQL is written in standard SQL that also runs on
PostgreSQL apart from the few date functions noted in each file.
"""
import re
import sqlite3
from pathlib import Path
import pandas as pd


def run(root, db_name, tables):
    root = Path(root)
    out = root / "outputs" / "sql_results"
    out.mkdir(parents=True, exist_ok=True)
    db = root / "outputs" / db_name
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    sql_dir = root / "sql"
    schema = sql_dir / "01_schema.sql"
    con.executescript(schema.read_text(encoding="utf-8"))
    for table, csv in tables.items():
        df = pd.read_csv(root / "data" / "clean" / csv, low_memory=False)
        df.to_sql(table, con, if_exists="append", index=False)
        print(f"loaded {table}: {len(df):,} rows")
    for f in sorted(sql_dir.glob("*.sql")):
        if f.name == "01_schema.sql":
            continue
        text = f.read_text(encoding="utf-8")
        if not f.stem.endswith("_queries") and "-- name:" not in text:
            con.executescript(text)
            print(f"ran {f.name}")
            continue
        for name, query in re.findall(r"--\s*name:\s*(\w+)\s*\n(.*?)(?=--\s*name:|\Z)", text, re.S):
            query = query.strip().rstrip(";")
            res = pd.read_sql_query(query, con)
            res.to_csv(out / f"{name}.csv", index=False)
            print(f"{f.name} :: {name} -> {len(res)} rows")
    con.close()
    return db
