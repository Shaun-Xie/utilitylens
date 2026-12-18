from app.database import ROOT, connect, initialize


def load(tables):
    initialize()
    with connect() as db:
        db.autocommit(False)
        cur = db.cursor()
        cur.execute((ROOT / "sql/schema.sql").read_text())
        # Refresh only this project's demo tables, as one transaction.
        for name in reversed(tables):
            cur.execute(f"DELETE FROM [{name}]")
        for name, frame in tables.items():
            cols = ",".join(f"[{key}]" for key in frame.columns)
            params = ",".join(["%s"] * len(frame.columns))
            rows = frame.astype(object).where(frame.notna(), None)
            if "timestamp" in rows:
                rows["timestamp"] = rows["timestamp"].map(
                    lambda value: value.isoformat()
                )
            if not rows.empty:
                cur.executemany(
                    f"INSERT INTO [{name}] ({cols}) VALUES ({params})",
                    list(rows.itertuples(index=False, name=None)),
                    batch_size=500,
                )
        for view in (ROOT / "sql/views.sql").read_text().split("\nGO\n"):
            cur.execute(view)
        db.commit()
        print("UtilityLens refreshed")
