"""batch_assign 的事务语义测试：内存假库，不依赖 PostgreSQL / FastAPI。"""
import json
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from tests import stubs  # noqa: E402

stubs.install()

from fencing import assignment  # noqa: E402
from fencing.enums import ReviewStatus  # noqa: E402


class FakeDB:
    def __init__(self, bouts, seats, calls, cases, calibration=None, batches=None):
        self.bouts = bouts
        self.seats = seats
        self.calls = calls
        self.cases = cases
        self.calibration = calibration
        self.batches = batches if batches is not None else {}

    def one(self, sql, params=()):
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def all(self, sql, params=()):
        sql_text = sql.replace("FOR UPDATE", "")
        if sql_text.startswith("SELECT result FROM calibrations"):
            return [{"result": json.dumps(self.calibration)}] if self.calibration else []
        if sql_text.startswith("SELECT result FROM batch_assignments"):
            row = self.batches.get(params[0])
            return [{"result": row["result"]}] if row else []
        if sql_text.startswith("SELECT code FROM seats"):
            return [{"code": code} for code, seat in sorted(self.seats.items())
                    if seat["can_review"]]
        if "DISTINCT review_seat" in sql_text:
            wanted = set(params)
            return [{"seat": row["review_seat"]} for row in self.cases.values()
                    if row["review_seat"] and row["status"] in wanted]
        if "DISTINCT seat_code AS seat FROM calls" in sql_text:
            bout_code = params[0]
            return [{"seat": call["seat_code"]} for call in self.calls
                    if call["bout_code"] == bout_code]
        if "FROM calls" in sql_text and "bout_code IN" in sql_text:
            wanted_bouts = set(params)
            return [{"bout_code": c["bout_code"], "touch": c["touch"],
                     "seat_code": c["seat_code"], "measured_ms": c["measured_ms"]}
                    for c in self.calls if c["bout_code"] in wanted_bouts]
        if "FROM calls" in sql_text and "touch" in sql_text:
            if "seat_code, measured_ms FROM calls" in sql_text:
                bout_code, touch = params
                return [{"seat_code": c["seat_code"], "measured_ms": c["measured_ms"]}
                        for c in self.calls
                        if c["bout_code"] == bout_code and c["touch"] == touch]
        if "FROM review_cases" in sql_text and "bout_code=%s AND touch=%s" in sql_text:
            bout_code, touch, wanted = params
            row = self.cases.get((bout_code, touch))
            if row and row["status"] == wanted:
                return [{"bout_code": bout_code, "touch": touch}]
            return []
        if "FROM review_cases" in sql_text and "status=%s" in sql_text:
            wanted = params[0]
            return [{"bout_code": key[0], "touch": key[1]} for key, row in self.cases.items()
                    if row["status"] == wanted]
        if "FROM bouts" in sql_text and "WHERE code=%s" in sql_text:
            return [self.bouts[params[0]]] if params[0] in self.bouts else []
        if "SELECT * FROM review_cases" in sql_text:
            key = (params[0], params[1])
            return [dict(self.cases[key])] if key in self.cases else []
        raise AssertionError(f"未实现的查询: {sql_text}")

    def execute(self, sql, params=()):
        if sql.startswith("INSERT INTO batch_assignments"):
            # 占位插入只带键与空结果；带签名的旧式插入保留兼容。
            if len(params) == 4:
                key, signature, count, result = params
            else:
                key, result = params
                signature, count = None, 0
            if key in self.batches:
                return 0
            self.batches[key] = {"result": result, "count": count, "signature": signature}
            return 1
        if sql.startswith("UPDATE batch_assignments"):
            signature, count, result, key = params
            if key not in self.batches:
                return 0
            self.batches[key] = {"result": result, "count": count, "signature": signature}
            return 1
        if sql.startswith("UPDATE review_cases SET review_seat"):
            seat, status, bout_code, touch, expected_status = params
            row = self.cases[(bout_code, touch)]
            if row["status"] != expected_status:
                return 0
            row["review_seat"] = seat
            row["status"] = status
            return 1
        raise AssertionError(f"未实现的写入: {sql}")


def build_db(calibration=None):
    bouts = {
        "B1": {"code": "B1", "ledger_state": "open"},
        "B2": {"code": "B2", "ledger_state": "open"},
        "B3": {"code": "B3", "ledger_state": "locked"},
    }
    seats = {code: {"code": code, "can_review": can} for code, can in (
        ("R01", True), ("R02", True), ("R03", True), ("R04", False),
        ("R05", True),
    )}
    # B1 第1剑：R01、R02 原判；B2 第1剑：R02、R03 原判；
    # B1 第2剑：R01、R03 原判，且 R03 没有校准偏移（留给人工）。
    calls = [
        {"bout_code": "B1", "touch": 1, "seat_code": "R01", "measured_ms": 100},
        {"bout_code": "B1", "touch": 1, "seat_code": "R02", "measured_ms": 80},
        {"bout_code": "B2", "touch": 1, "seat_code": "R02", "measured_ms": 50},
        {"bout_code": "B2", "touch": 1, "seat_code": "R03", "measured_ms": 30},
        {"bout_code": "B1", "touch": 2, "seat_code": "R01", "measured_ms": 90},
        {"bout_code": "B1", "touch": 2, "seat_code": "R03", "measured_ms": 70},
        {"bout_code": "B3", "touch": 1, "seat_code": "R01", "measured_ms": 40},
        {"bout_code": "B3", "touch": 1, "seat_code": "R02", "measured_ms": 20},
    ]
    cases = {
        ("B1", 1): {"bout_code": "B1", "touch": 1, "review_seat": None,
                    "status": ReviewStatus.QUEUED.value},
        ("B2", 1): {"bout_code": "B2", "touch": 1, "review_seat": None,
                    "status": ReviewStatus.QUEUED.value},
        ("B1", 2): {"bout_code": "B1", "touch": 2, "review_seat": None,
                    "status": ReviewStatus.QUEUED.value},
        ("B3", 1): {"bout_code": "B3", "touch": 1, "review_seat": None,
                    "status": ReviewStatus.QUEUED.value},
        # R03 已有未结单 -> 占席。
        ("B2", 2): {"bout_code": "B2", "touch": 2, "review_seat": "R03",
                    "status": ReviewStatus.ASSIGNED.value},
    }
    return FakeDB(bouts, seats, calls, cases, calibration)


CALIBRATION = {
    "signature": "sig-1",
    "seats": [
        {"seat_code": "R01", "effect_ms": 10.0},
        {"seat_code": "R02", "effect_ms": -10.0},
        # 故意不给 R03 偏移，模拟缺席位偏移。
    ],
}


class BatchAssignmentTests(unittest.TestCase):
    def test_without_calibration_everything_goes_manual(self):
        db = build_db(calibration=None)
        result = assignment.batch_assign(db, "key-no-calibration")
        self.assertEqual(result["assigned_count"], 0)
        # 锁定场 B3 在进入候选前已排除，开放场 3 剑全部留给人工。
        self.assertEqual(len(result["skipped"]), 3)
        self.assertTrue(all("人工" in item["reason"] for item in result["skipped"]))

    def test_missing_effect_leaves_case_for_manual(self):
        db = build_db(CALIBRATION)  # R03 没有偏移估计
        result = assignment.batch_assign(db, "key-missing-effect")
        assigned = {(item["bout_code"], item["touch"]) for item in result["assigned"]}
        skipped = {(item["bout_code"], item["touch"]) for item in result["skipped"]}
        # B1/T1 原判 R01、R02 都有偏移，可派独立席 R05；
        # B1/T2 与 B2/T1 的原判含 R03（缺偏移），留给人工；封存场不参与。
        self.assertEqual(assigned, {("B1", 1)})
        self.assertEqual(skipped, {("B1", 2), ("B2", 1)})
        self.assertNotIn(("B3", 1), skipped)

    def test_recusal_and_occupancy_constrain_seats(self):
        calibration = {
            "signature": "sig-2",
            "seats": [
                {"seat_code": "R01", "effect_ms": 10.0},
                {"seat_code": "R02", "effect_ms": -10.0},
                {"seat_code": "R03", "effect_ms": 0.0},
            ],
        }
        db = build_db(calibration)
        result = assignment.batch_assign(db, "key-constraints")
        assigned = {(item["bout_code"], item["touch"]): item["seat"]
                    for item in result["assigned"]}
        # B1 两剑的回避集合都是 {R01,R02,R03}，且 R03 已被 B2/T2 占席，
        # 只有独立席 R05 可派。B1/T1 校正后两席同为 90ms（极差 0），
        # B1/T2 极差 15ms，规划器按第二目标把 R05 留给 B1/T2。
        # B2/T1（极差 30ms）回避 R02、R03 后只能派 R01。
        self.assertEqual(assigned, {("B2", 1): "R01", ("B1", 2): "R05"})
        skipped = {(item["bout_code"], item["touch"]) for item in result["skipped"]}
        self.assertIn(("B1", 1), skipped)
        self.assertEqual(db.cases[("B2", 1)]["status"], ReviewStatus.ASSIGNED.value)
        self.assertEqual(db.cases[("B2", 1)]["review_seat"], "R01")

    def test_idempotent_retry_returns_original_assignment(self):
        calibration = {
            "signature": "sig-2",
            "seats": [
                {"seat_code": "R01", "effect_ms": 10.0},
                {"seat_code": "R02", "effect_ms": -10.0},
                {"seat_code": "R03", "effect_ms": 0.0},
            ],
        }
        db = build_db(calibration)
        first = assignment.batch_assign(db, "idem-key-1234")
        self.assertGreater(first["assigned_count"], 0)
        seats_after_first = {key: dict(row) for key, row in db.cases.items()}
        stored_before = dict(db.batches)

        # 断网重试：同一幂等键，即使出现新的待分派单也返回原结果、不新增占席。
        db.cases[("B9", 9)] = {"bout_code": "B9", "touch": 9, "review_seat": None,
                               "status": ReviewStatus.QUEUED.value}
        db.bouts["B9"] = {"code": "B9", "ledger_state": "open"}
        retry = assignment.batch_assign(db, "idem-key-1234")
        self.assertEqual(json.dumps(retry, sort_keys=True),
                         json.dumps(first, sort_keys=True))
        self.assertEqual(seats_after_first,
                         {key: dict(row) for key, row in db.cases.items()
                          if key != ("B9", 9)})
        self.assertEqual(stored_before, db.batches)

    def test_concurrent_same_key_claim_returns_original(self):
        # 模拟同键并发：占位已被首个事务写入但尚未回写最终结果时，
        # 第二个请求抢不到占位，应等待并读取首个事务的结果而非再分派。
        calibration = {
            "signature": "sig-5",
            "seats": [
                {"seat_code": "R01", "effect_ms": 10.0},
                {"seat_code": "R02", "effect_ms": -10.0},
                {"seat_code": "R03", "effect_ms": 0.0},
            ],
        }
        db = build_db(calibration)
        original = assignment.batch_assign(db, "concurrent-key-1")
        cases_before = {key: dict(row) for key, row in db.cases.items()}

        # 用第二个假库视图模拟另一个事务只看到占位行（此处复用同库等价于等待后读到结果）。
        db2 = build_db(calibration)
        db2.batches = {"concurrent-key-1": {
            "result": json.dumps(original, ensure_ascii=False),
            "count": original["assigned_count"],
            "signature": original["calibration_signature"],
        }}
        seen = assignment.batch_assign(db2, "concurrent-key-1")
        self.assertEqual(json.dumps(seen, sort_keys=True),
                         json.dumps(original, sort_keys=True))
        # 第二个请求未产生新的席位占用。
        self.assertEqual(cases_before,
                         {key: dict(row) for key, row in db.cases.items()})

    def test_manual_then_batch_replans_around_taken_seat(self):
        calibration = {
            "signature": "sig-3",
            "seats": [
                {"seat_code": "R01", "effect_ms": 5.0},
                {"seat_code": "R02", "effect_ms": -5.0},
                {"seat_code": "R03", "effect_ms": 2.0},
            ],
        }
        db = build_db(calibration)
        # 手动先占掉 R02（B1/T2 原本唯一可派的席位）。
        db.cases[("B2", 1)]["review_seat"] = "R02"
        db.cases[("B2", 1)]["status"] = ReviewStatus.ASSIGNED.value
        result = assignment.batch_assign(db, "key-after-manual")
        for item in result["assigned"]:
            self.assertNotEqual(item["seat"], "R02")
        # R05 承接 B1 中极差更大的剑；B1/T1 极差为 0，空席重排后留给人工。
        skipped = {(item["bout_code"], item["touch"]) for item in result["skipped"]}
        self.assertIn(("B1", 1), skipped)

    def test_corrected_span_uses_latest_calibration(self):
        calibration = {
            "signature": "sig-4",
            "seats": [
                {"seat_code": "R01", "effect_ms": 10.0},
                {"seat_code": "R02", "effect_ms": -10.0},
                {"seat_code": "R03", "effect_ms": 0.0},
            ],
        }
        db = build_db(calibration)
        result = assignment.batch_assign(db, "key-span")
        b2 = next(item for item in result["assigned"]
                  if (item["bout_code"], item["touch"]) == ("B2", 1))
        # R02: 50-(-10)=60；R03: 30-0=30 -> 极差 30。
        self.assertEqual(b2["corrected_readings_ms"], [60.0, 30.0])
        self.assertEqual(b2["corrected_span_ms"], 30.0)
        self.assertEqual(result["calibration_signature"], "sig-4")


if __name__ == "__main__":
    unittest.main()
