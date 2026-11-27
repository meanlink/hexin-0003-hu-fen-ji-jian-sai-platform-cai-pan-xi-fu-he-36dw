"""批量分派核心算法测试（仅依赖标准库）。"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import stubs  # noqa: E402

stubs.install()

from fencing.assignment import (  # noqa: E402
    corrected_readings,
    plan_assignment,
    reading_span,
    seat_effects,
)


class CalibrationMathTests(unittest.TestCase):
    def test_seat_effects_from_snapshot(self):
        snapshot = {"seats": [{"seat_code": "R01", "effect_ms": 3.5},
                              {"seat_code": "R02", "effect_ms": -2.0}]}
        self.assertEqual(seat_effects(snapshot), {"R01": 3.5, "R02": -2.0})
        self.assertEqual(seat_effects(None), {})

    def test_corrected_readings_subtract_effect_and_flag_missing(self):
        calls = [{"seat_code": "R01", "measured_ms": 100},
                 {"seat_code": "R02", "measured_ms": 80},
                 {"seat_code": "R03", "measured_ms": 60}]
        readings, missing = corrected_readings(calls, {"R01": 4.0, "R02": -6.0})
        self.assertEqual(readings, [96.0, 86.0])
        self.assertTrue(missing)

        full, missing_full = corrected_readings(calls, {"R01": 4.0, "R02": -6.0, "R03": 0.0})
        self.assertEqual(full, [96.0, 86.0, 60.0])
        self.assertFalse(missing_full)

    def test_reading_span(self):
        self.assertEqual(reading_span([10, -5, 20]), 25)
        self.assertEqual(reading_span([7]), 0)
        self.assertEqual(reading_span([]), 0)


class PlanAssignmentTests(unittest.TestCase):
    def _cases(self, spans):
        return [{"key": f"T{i}", "span": span} for i, span in enumerate(spans)]

    def test_max_count_before_span(self):
        # T1 只能用唯一席位；若先追求极差把该席给 T2，T1 将无法分派。
        cases = self._cases([10, 100])
        eligible = {"T0": ["S1"], "T1": ["S1", "S2"]}
        pairs = dict(plan_assignment(cases, eligible))
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs["T0"], "S1")
        self.assertEqual(pairs["T1"], "S2")

    def test_max_span_sum_when_count_tied(self):
        # 两种方案都能分 2 剑，选择极差之和更大的搭配。
        cases = self._cases([10, 20])
        eligible = {"T0": ["S1", "S2"], "T1": ["S1", "S2"]}
        pairs = dict(plan_assignment(cases, eligible))
        # T0->S1, T1->S2 与 T0->S2, T1->S1 数量和极差和相同；
        # 字典序平局：T0 取较小席位 S1。
        self.assertEqual(pairs, {"T0": "S1", "T1": "S2"})

    def test_skip_when_seats_shorter_than_cases(self):
        cases = self._cases([5, 9, 2])
        eligible = {f"T{i}": ["S1", "S2"] for i in range(3)}
        pairs = dict(plan_assignment(cases, eligible))
        self.assertEqual(len(pairs), 2)
        # 极差最大的两剑 T1(9)、T0(5) 应被保留。
        self.assertIn("T1", pairs)
        self.assertIn("T0", pairs)

    def test_conflicting_unique_seat_prefers_larger_span(self):
        # T0、T1 都只能用 S1；保留极差更大的 T1。
        cases = self._cases([3, 8])
        eligible = {"T0": ["S1"], "T1": ["S1"]}
        pairs = dict(plan_assignment(cases, eligible))
        self.assertEqual(pairs, {"T1": "S1"})

    def test_deterministic_tie_break_by_seat_code(self):
        cases = self._cases([4, 4])
        eligible = {"T0": ["S1", "S2"], "T1": ["S1", "S2"]}
        first = plan_assignment(cases, eligible)
        second = plan_assignment(cases, eligible)
        self.assertEqual(first, second)
        self.assertEqual(dict(first), {"T0": "S1", "T1": "S2"})

    def test_empty_input(self):
        self.assertEqual(plan_assignment([], {}), [])

    def test_pruning_keeps_higher_span_when_seat_contended(self):
        # S1 被三把剑争用，必须把 S1 留给极差更大的 T1，同时 T2 用 S2。
        cases = self._cases([0, 10, 30])
        eligible = {"T0": ["S1"], "T1": ["S1"], "T2": ["S1", "S2"]}
        pairs = dict(plan_assignment(cases, eligible))
        self.assertEqual(pairs, {"T1": "S1", "T2": "S2"})

    def test_matches_brute_force_optimum_on_random_cases(self):
        def brute(case_list, eligible_map):
            span = {c["key"]: c["span"] for c in case_list}
            best = None

            def rec(index, used, picked):
                nonlocal best
                if index == len(case_list):
                    score = (len(picked), sum(span[k] for k, _ in picked))
                    if best is None or score > best:
                        best = score
                    return
                key = case_list[index]["key"]
                rec(index + 1, used, picked)
                for seat in eligible_map[key]:
                    if seat not in used:
                        rec(index + 1, used | {seat}, picked + [(key, seat)])

            rec(0, set(), [])
            return best

        rng = random.Random(2026)
        for _ in range(200):
            n = rng.randint(1, 6)
            seat_pool = [f"S{j}" for j in range(rng.randint(1, 4))]
            case_list = self._cases([rng.randint(0, 50) for _ in range(n)])
            eligible_map = {
                c["key"]: [s for s in seat_pool if rng.random() > 0.35]
                for c in case_list
            }
            pairs = plan_assignment(case_list, eligible_map)
            seats_used = [seat for _, seat in pairs]
            self.assertEqual(len(seats_used), len(set(seats_used)))
            self.assertTrue(all(seat in eligible_map[key] for key, seat in pairs))
            span = {c["key"]: c["span"] for c in case_list}
            got = (len(pairs), sum(span[key] for key, _ in pairs))
            self.assertEqual(got, brute(case_list, eligible_map))

    def test_large_input_stays_polynomial(self):
        # 回归：回溯实现会在此类共享席位形态下组合爆炸；匈牙利应秒级完成。
        cases = self._cases([(i * 7) % 97 for i in range(120)])
        seats = [f"S{j:02d}" for j in range(10)]
        eligible = {c["key"]: seats for c in cases}
        pairs = plan_assignment(cases, eligible)
        self.assertEqual(len(pairs), 10)
        self.assertEqual(len({seat for _, seat in pairs}), 10)


if __name__ == "__main__":
    unittest.main()
