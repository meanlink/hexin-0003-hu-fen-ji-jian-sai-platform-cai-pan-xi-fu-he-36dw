from fastapi import HTTPException

BOUT = "SELECT * FROM bouts WHERE code=%s"
SCHEDULE = "SELECT * FROM bouts ORDER BY slot, code"


def find_bout(db, code, lock=False):
    row = db.one(BOUT + (" FOR UPDATE" if lock else ""), (code,))
    if row is None:
        raise HTTPException(404, "没有这个对阵。")
    return row


def require_open_bout(db, code):
    bout = find_bout(db, code, lock=True)
    if bout["ledger_state"] == "locked":
        raise HTTPException(409, "计分簿已经封存，只读。")
    return bout


def add_bout(db, values):
    changed = db.execute(
        """INSERT INTO bouts(code,division,piste,left_name,right_name,slot,left_score,right_score)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (values.code, values.division, values.piste, values.left_name, values.right_name,
         values.slot, values.left_score, values.right_score),
    )
    if not changed:
        raise HTTPException(409, "对阵编号已登记。")
    return find_bout(db, values.code)
