from fastapi import HTTPException
import json

from infra.db import tx
from .ridge import fit

REFERENCE = """SELECT bout_code,touch,seat_code,measured_ms,reference_ms
FROM calls WHERE reference_ms IS NOT NULL ORDER BY bout_code,touch,seat_code LIMIT 1200"""


def compute(_payload):
    with tx() as db:
        result = fit(db.all(REFERENCE))
        db.execute(
            """INSERT INTO calibrations(signature,sample_count,rmse,result) VALUES (%s,%s,%s,%s)
            ON CONFLICT DO NOTHING""",
            (result["signature"], result["sample_count"], result["rmse"], json.dumps(result)),
        )
        return result


def latest(db):
    row = db.one("SELECT result FROM calibrations ORDER BY saved_at DESC, signature DESC LIMIT 1")
    return json.loads(row["result"]) if row else None


def validate_ready(db):
    try:
        # Fit in the worker. The synchronous check only ensures that paired reference data exists.
        rows = db.all(REFERENCE)
        groups = {}
        for sample in rows:
            groups.setdefault((sample["bout_code"], sample["touch"]), []).append(sample["seat_code"])
        paired = {key: values for key, values in groups.items() if len(values) >= 2}
        if (len({key[0] for key in paired}) < 2 or len({seat for values in paired.values() for seat in values}) < 2
                or sum(map(len, paired.values())) < 6):
            raise ValueError("至少需要 2 场对阵、2 个裁判席和 6 条双方均有基准值的判读。")
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
