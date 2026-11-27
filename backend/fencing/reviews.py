from fastapi import HTTPException

from .bouts import find_bout, require_open_bout
from .calls import DISPUTES
from .enums import ReviewStatus

CASE = "SELECT * FROM review_cases WHERE bout_code=%s AND touch=%s"


def all_cases(db):
    return db.all(
        """SELECT rc.*, b.piste, b.slot, s.display_name
        FROM review_cases rc JOIN bouts b ON b.code=rc.bout_code
        LEFT JOIN seats s ON s.code=rc.review_seat ORDER BY b.slot,rc.touch"""
    )


def get_case(db, code, touch):
    case = db.one(CASE, (code, touch))
    if case is None:
        raise HTTPException(404, "该剑还没有复核单。")
    return case


def queue_case(db, code, touch):
    require_open_bout(db, code)
    disputes = {row["touch"] for row in db.all(DISPUTES, (code,))}
    if touch not in disputes:
        raise HTTPException(409, "双席原判不同才允许提交独立复核。")
    changed = db.execute(
        """INSERT INTO review_cases(bout_code,touch,status)
        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
        (code, touch, ReviewStatus.QUEUED.value),
    )
    if not changed:
        raise HTTPException(409, "该剑已有复核单。")
    return get_case(db, code, touch)


def assign_case(db, code, touch, seat):
    require_open_bout(db, code)
    case = get_case(db, code, touch)
    if case["status"] != ReviewStatus.QUEUED:
        raise HTTPException(409, "只有待分配的复核单可安排席位。")
    reviewer = db.one("SELECT can_review FROM seats WHERE code=%s", (seat,))
    if not reviewer or not reviewer["can_review"]:
        raise HTTPException(409, "该席位不具备复核资格。")
    if db.one("SELECT touch FROM calls WHERE bout_code=%s AND seat_code=%s LIMIT 1", (code, seat)):
        raise HTTPException(409, "参与原判的席位必须回避本场的独立复核。")
    db.execute(
        "UPDATE review_cases SET review_seat=%s,status=%s WHERE bout_code=%s AND touch=%s",
        (seat, ReviewStatus.ASSIGNED.value, code, touch),
    )
    return get_case(db, code, touch)


def resolve_case(db, code, touch, resolution):
    require_open_bout(db, code)
    case = get_case(db, code, touch)
    if case["status"] != ReviewStatus.ASSIGNED:
        raise HTTPException(409, "需要先确定独立复核席，才可记入复判。")
    db.execute(
        "UPDATE review_cases SET resolution=%s,memo=%s,status=%s WHERE bout_code=%s AND touch=%s",
        (resolution.verdict.value, resolution.memo, ReviewStatus.RESOLVED.value, code, touch),
    )
    return get_case(db, code, touch)


def lock_ledger(db, code):
    require_open_bout(db, code)
    enough_calls = db.one(
        "SELECT COUNT(DISTINCT seat_code) AS seats FROM calls WHERE bout_code=%s", (code,)
    )
    if enough_calls["seats"] < 2:
        raise HTTPException(409, "至少两位独立原判席提交判读后才能封存。")
    pending = next(
        (
            dispute["touch"] for dispute in db.all(DISPUTES, (code,))
            if (db.one(CASE, (code, dispute["touch"])) or {}).get("status") != ReviewStatus.RESOLVED
        ),
        None,
    )
    if pending is not None:
        raise HTTPException(409, f"第 {pending} 剑还有争议，先完成独立复核。")
    db.execute("UPDATE bouts SET ledger_state='locked' WHERE code=%s", (code,))
    return find_bout(db, code)
