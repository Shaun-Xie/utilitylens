import os
import time
from pathlib import Path

import pymssql
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATA = ROOT / "data" / "processed"


def connect(database="UtilityLens"):
    if not os.getenv("MSSQL_SA_PASSWORD"):
        raise pymssql.OperationalError("Set MSSQL_SA_PASSWORD in .env")
    return pymssql.connect(
        server=os.getenv("SQL_HOST", "127.0.0.1"),
        port=os.getenv("SQL_PORT", "1433"),
        user="sa",
        password=os.environ["MSSQL_SA_PASSWORD"],
        database=database,
        login_timeout=4,
        autocommit=True,
    )


def initialize():
    for attempt in range(30):
        try:
            db = connect("master")
            break
        except pymssql.OperationalError:
            if attempt == 29:
                raise
            time.sleep(2)
    with db:
        db.cursor().execute(
            "IF DB_ID('UtilityLens') IS NULL CREATE DATABASE UtilityLens"
        )
