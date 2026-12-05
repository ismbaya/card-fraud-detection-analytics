"""02_run_sql.py - load all 1,000,000 clean transactions into SQLite and export named query results."""
from pathlib import Path
import sql_runner

ROOT = Path(__file__).resolve().parents[1]
sql_runner.run(ROOT, "fraud.db", {"transactions": "transactions_clean.csv.gz"})
