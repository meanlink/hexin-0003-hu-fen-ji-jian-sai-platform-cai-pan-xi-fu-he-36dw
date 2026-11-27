from fastapi import HTTPException

from .bouts import find_bout, require_open_bout

SEATS = "SELECT * FROM seats ORDER BY code"
FOR_BOUT = """SELECT c.*, s.display_name FROM calls c JOIN seats s ON s.code=c.seat_code
WHERE c.bout_code=%s ORDER BY c.touch,c.seat_code"""
DISPUTES = """SELECT c.touch
FROM calls c WHERE c.bout_code=%s GROUP BY c.touch HAVING COUNT(DISTINCT c.verdict)>1
ORDER BY c.touch"""


def for_bout(db, code):
    find_bout(db, code)
    return db.all(FOR_BOUT, (code,))


def add_call(db, code, values):
    require_open_bout(db, code)
    if not db.one("SELECT code FROM seats WHERE code=%s", (values.seat_code,)):
        raise HTTPException(404, "裁判席未登记。")
    if db.one("SELECT touch FROM review_cases WHERE bout_code=%s AND review_seat=%s LIMIT 1", (code, values.seat_code)):
        raise HTTPException(409, "已被指派独立复核的席位不能补录该场原判。")
    if db.one("SELECT touch FROM review_cases WHERE bout_code=%s AND touch=%s", (code, values.touch)):
        raise HTTPException(409, "该剑已进入复核。同一剑的原判依据已经冻结。")
    changed = db.execute(
        """INSERT INTO calls(bout_code,touch,seat_code,bout_second,verdict,measured_ms,reference_ms)
        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (code, values.touch, values.seat_code, values.bout_second, values.verdict.value,
         values.measured_ms, values.reference_ms),
    )
    if not changed:
        raise HTTPException(409, "同一席位已提交该剑的原判。")
    return db.one(
        "SELECT * FROM calls WHERE bout_code=%s AND touch=%s AND seat_code=%s",
        (code, values.touch, values.seat_code),
    )
