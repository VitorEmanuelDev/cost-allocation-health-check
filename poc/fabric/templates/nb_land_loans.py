# Fabric notebook — nb_land_loans (landing -> bronze)
# Attach lakehouse: lh_bronze (default lakehouse), runtime: default PySpark.
# Landing is deterministic and idempotent by _batch_id.

from datetime import date, timedelta
import hashlib
import random

WATERMARK = "2026-12-16"
BATCH_ID = hashlib.sha256(f"bc-api|loans|{WATERMARK}|42".encode()).hexdigest()[:16]

TARGET_TABLE = "bronze_loans"
N_LOANS = 120
N_BORROWERS = 40
PRODUCTS = ["FIXED_30", "FIXED_15", "ARM_5_1", "FHA_30", "VA_30"]
STATUSES = ["CURRENT", "CURRENT", "CURRENT", "DELINQUENT", "PAID_OFF", "CHARGED_OFF"]
REGIONS = ["WEST", "EAST", "CENTRAL"]

rnd = random.Random(42)
base = date(2026, 1, 1)
rows = []
for i in range(1, N_LOANS + 1):
    orig = base + timedelta(days=rnd.randint(0, 330))
    rows.append({
        "loan_id": f"L-{i:05d}",
        "borrower_id": f"B-{rnd.randint(1, N_BORROWERS):04d}",
        "branch_code": f"BR-{rnd.randint(1, 12):02d}",
        "product": rnd.choice(PRODUCTS),
        "principal": round(rnd.uniform(50000, 600000), 2),
        "rate": round(rnd.uniform(3.0, 7.5), 3),
        "origination_date": orig.isoformat(),
        "status": rnd.choice(STATUSES),
        "region": rnd.choice(REGIONS),
        "_ingest_ts": f"{WATERMARK}T00:00:00Z",
        "_batch_id": BATCH_ID,
        "_source": "bc-api:/loans",
    })

df = spark.createDataFrame(rows)
(df.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
   .saveAsTable(TARGET_TABLE))

print(f"landed {len(rows)} rows into {TARGET_TABLE} (batch {BATCH_ID})")
display(spark.table(TARGET_TABLE).limit(10))
