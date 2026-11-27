"""单剑手动分派规则测试：回避、占席、资格与状态约束。"""
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from tests import stubs  # noqa: E402

stubs.install()

from fastapi import HTTPException  # noqa: E402
from fencing import reviews  # noqa: E402
from fencing.enums import ReviewStatus  # noqa: E402


class ManualFakeDB:
    def __init__(self):
        self.bouts = {"B1": {"code": "B1", "ledger_state": "open"},
                      "B3": {"code": "B3", "ledger_state": "locked"}}
        self.seats = {code: {"code": code, "can_review": can} for code, can in (
            ("R01", True), ("R02", True), ("R03", True), ("R04", False),
            ("R05", True),
        )}
        self.calls = [
            {"bout_code": "B1", "touch": 1, "seat_code": "R01"},
            {"bout_code": "B1", "touch": 1, "seat_code": "R02"},
        ]
        self.cases = {
            ("B1", 1): {"bout_code": "B1", "touch": 1, "review_seat": None,
                        "resolution": None, "memo": "",
                        "status": ReviewStatus.QUEUED.value},
            ("B1", 2): {"bout_code": "B1", "touch": 2, "review_seat": None,
                        "resolution": None, "memo": "",
                        "status": ReviewStatus.ASSIGNED.value},
            ("B2", 1): {"bout_code": "B2", "touch": 1, "review_seat": "R03",
                        "resolution": None, "memo": "",
                        "status": ReviewStatus.ASSIGNED.value},
        }

    def one(self, sql, params=()):
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def all(self, sql, params=()):
        text = sql.replace("FOR UPDATE", "")
        if "FROM bouts" in text:
            return [dict(self.bouts[params[0]])] if params[0] in self.bouts else []
        if "FROM seats" in text:
            seat = self.seats.get(params[0])
            return [dict(seat)] if seat else []
        if "FROM calls" in text and "seat_code=%s" in text:
            bout_code, seat_code = params
            return [{"touch": c["touch"]} for c in self.calls
                    if c["bout_code"] == bout_code and c["seat_code"] == seat_code][:1]
        if "FROM review_cases" in text and "review_seat=%s" in text:
            seat = params[0]
            states = set(params[1:])
            return [{"bout_code": k[0], "touch": k[1]} for k, row in self.cases.items()
                    if row["review_seat"] == seat and row["status"] in states][:1]
        if "SELECT * FROM review_cases" in text:
            key = (params[0], params[1])
            return [dict(self.cases[key])] if key in self.cases else []
        raise AssertionError(f"未实现的查询: {text}")

    def execute(self, sql, params=()):
        if sql.startswith("UPDATE review_cases SET review_seat"):
            seat, status, bout_code, touch = params
            self.cases[(bout_code, touch)]["review_seat"] = seat
            self.cases[(bout_code, touch)]["status"] = status
            return 1
        raise AssertionError(f"未实现的写入: {sql}")


class ManualAssignTests(unittest.TestCase):
    def setUp(self):
        self.db = ManualFakeDB()

    def assert_409(self, message, fn):
        with self.assertRaises(HTTPException) as caught:
            fn()
        self.assertEqual(caught.exception.status_code, 409)
        self.assertIn(message, caught.exception.detail)

    def test_assign_independent_seat_succeeds(self):
        result = reviews.assign_case(self.db, "B1", 1, "R05")
        self.assertEqual(result["review_seat"], "R05")
        self.assertEqual(result["status"], ReviewStatus.ASSIGNED.value)

    def test_originating_seat_must_recuse(self):
        self.assert_409("回避", lambda: reviews.assign_case(self.db, "B1", 1, "R01"))

    def test_seat_with_open_case_is_blocked(self):
        # R03 在 B2/T1 上有未结单。
        self.assert_409("未结复核单", lambda: reviews.assign_case(self.db, "B1", 1, "R03"))

    def test_unqualified_seat_rejected(self):
        self.assert_409("复核资格", lambda: reviews.assign_case(self.db, "B1", 1, "R04"))

    def test_only_queued_case_can_be_assigned(self):
        # B1/T2 已分派给 R05（无未结冲突），但状态不是待分派。
        self.db.cases[("B1", 2)]["review_seat"] = "R05"
        self.assert_409("待分配", lambda: reviews.assign_case(self.db, "B1", 2, "R05"))

    def test_locked_bout_rejects_assignment(self):
        self.db.cases[("B3", 1)] = {"bout_code": "B3", "touch": 1, "review_seat": None,
                                    "resolution": None, "memo": "",
                                    "status": ReviewStatus.QUEUED.value}
        self.assert_409("封存", lambda: reviews.assign_case(self.db, "B3", 1, "R05"))


if __name__ == "__main__":
    unittest.main()
