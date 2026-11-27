"""批量分派独立复核席。

规则（见复判交接需求）：

* 只有 ``queued`` 的复核单参与批量分派；同场参与原判的席位必须回避；
  席位若已有未结案（``queued``/``assigned``）的复核单，也视为占席不可再派。
* 用最新校准快照中各原判席的偏移修正该剑的观测毫秒。某剑任一原判席
  没有偏移估计时，该剑留给人工，不进入自动分派。
* 优化目标按字典序：先让成功分派的剑数最多，再让各剑校正后最早与最晚
  读数之差（极差）之和最大。
"""
import json

from .bouts import find_bout
from .calibration import latest as latest_calibration
from .enums import ReviewStatus

OPEN_CASE_STATES = (ReviewStatus.QUEUED.value, ReviewStatus.ASSIGNED.value)


def seat_effects(snapshot):
    if not snapshot:
        return {}
    return {item["seat_code"]: float(item["effect_ms"]) for item in snapshot.get("seats", [])}


def corrected_readings(calls, effects):
    """用席位偏移修正观测毫秒；返回 (读数列表, 是否存在缺席位偏移)。"""
    readings = []
    missing = False
    for call in calls:
        effect = effects.get(call["seat_code"])
        if effect is None:
            missing = True
            continue
        readings.append(round(call["measured_ms"] - effect, 2))
    return readings, missing


def reading_span(readings):
    return max(readings) - min(readings) if len(readings) >= 2 else 0


def _hungarian_min(cost):
    """O(n^3) 匈牙利最小权匹配（方阵），返回每行匹配的列下标。

    经典 Kuhn–Munkres 实现；行列顺序固定时结果确定、可复现。
    """
    n = len(cost)
    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (n + 1)
        used = [False] * (n + 1)
        while p[j0] != 0:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    column_for_row = [0] * n
    for j in range(1, n + 1):
        column_for_row[p[j] - 1] = j - 1
    return column_for_row


def plan_assignment(cases, eligible_seats):
    """在可行席位约束下求最优一一分派（最大权最大基数二分图匹配）。

    ``cases`` 为 ``{"key", "span"}`` 列表（顺序即剑的规范顺序），
    ``eligible_seats`` 为每个 case 可用席位代码列表（席位按代码升序）。
    目标按字典序：分派数量最大 → 极差之和最大；平局由固定输入顺序下的
    匈牙利求解顺序确定，保证同输入同结果。

    返回 ``[(case_key, seat_code), ...]``（按 cases 原顺序，仅含成功分派）。
    """
    ordered = list(cases)
    if not ordered:
        return []
    seat_codes = sorted({seat for seats in eligible_seats.values() for seat in seats})
    seat_index = {code: j for j, code in enumerate(seat_codes)}
    n_cases = len(ordered)
    n_seats = len(seat_codes)
    size = max(n_cases, n_seats)
    # W 大于任何可能的极差总和，使匹配数量成为第一优化目标。
    # 单剑极差受 measured_ms（-250..250）与偏移量级约束，1e6 远在上界之上。
    weight_base = 1_000_000.0
    span_max = max((case["span"] for case in ordered), default=0.0)
    zero_cost = weight_base + span_max       # 权重 0（虚拟行/列）对应的代价
    forbidden = zero_cost * 10               # 不兼容的真实剑-席配对
    cost = [[zero_cost] * size for _ in range(size)]
    for i, case in enumerate(ordered):
        for j in range(size):
            if j < n_seats and seat_codes[j] in eligible_seats[case["key"]]:
                # 最大权 weight_base+span -> 最小权 zero_cost-(weight_base+span)
                cost[i][j] = span_max - case["span"]
            elif j < n_seats:
                cost[i][j] = forbidden
    column_for_row = _hungarian_min(cost)
    pairs = []
    for i, case in enumerate(ordered):
        j = column_for_row[i]
        if j < n_seats and seat_codes[j] in eligible_seats[case["key"]]:
            pairs.append((case["key"], seat_codes[j]))
    return pairs


def _blocked_seats(db):
    """已有未结复核单的席位（占席）。兼容 PostgreSQL / MySQL 占位符。"""
    placeholders = ",".join(["%s"] * len(OPEN_CASE_STATES))
    rows = db.all(
        f"""SELECT DISTINCT review_seat AS seat FROM review_cases
        WHERE review_seat IS NOT NULL AND status IN ({placeholders})""",
        list(OPEN_CASE_STATES),
    )
    return {row["seat"] for row in rows}


def _originating_seats(db, bout_code):
    rows = db.all(
        "SELECT DISTINCT seat_code AS seat FROM calls WHERE bout_code=%s",
        (bout_code,),
    )
    return {row["seat"] for row in rows}


def _case_call_map(db, targets):
    """批量取所有候选剑的原判读数，避免逐剑查询。"""
    if not targets:
        return {}
    bout_codes = sorted({case["bout_code"] for case in targets})
    placeholders = ",".join(["%s"] * len(bout_codes))
    rows = db.all(
        f"""SELECT bout_code, touch, seat_code, measured_ms FROM calls
        WHERE bout_code IN ({placeholders}) ORDER BY bout_code, touch, seat_code""",
        bout_codes,
    )
    grouped = {}
    for row in rows:
        grouped.setdefault((row["bout_code"], row["touch"]), []).append(
            {"seat_code": row["seat_code"], "measured_ms": row["measured_ms"]}
        )
    return grouped


def build_candidates(db, targets, snapshot, reviewer_seats, blocked):
    """收集候选复核单并计算每剑的校正极差与跳过原因。"""
    effects = seat_effects(snapshot)
    call_map = _case_call_map(db, targets)
    origin_cache = {}
    candidates = []
    skipped = []
    for case in targets:
        bout_code, touch = case["bout_code"], case["touch"]
        calls = call_map.get((bout_code, touch), [])
        readings, missing = corrected_readings(calls, effects)
        if bout_code not in origin_cache:
            origin_cache[bout_code] = _originating_seats(db, bout_code)
        origin = origin_cache[bout_code]
        eligible = [seat for seat in reviewer_seats if seat not in origin and seat not in blocked]
        if missing:
            skipped.append({"bout_code": bout_code, "touch": touch,
                            "reason": "校准缺少该剑原判席的偏移估计，留给人工分派。"})
            continue
        if not readings:
            skipped.append({"bout_code": bout_code, "touch": touch,
                            "reason": "该剑没有可用于校正的原判读数，留给人工分派。"})
            continue
        if not eligible:
            skipped.append({"bout_code": bout_code, "touch": touch,
                            "reason": "没有满足回避与占席约束的复核席。"})
            continue
        candidates.append({
            "key": (bout_code, touch),
            "bout_code": bout_code,
            "touch": touch,
            "span": reading_span(readings),
            "readings": readings,
            "eligible": eligible,
        })
    return candidates, skipped


def _stored_idempotency(db, key):
    return db.one(
        "SELECT result FROM batch_assignments WHERE idempotency_key=%s FOR UPDATE",
        (key,),
    )


def _claim_idempotency(db, key):
    """先占位再处理：同键并发请求只有一个能进入实际分派。"""
    return db.execute(
        """INSERT INTO batch_assignments(idempotency_key, result)
        VALUES (%s, %s) ON CONFLICT (idempotency_key) DO NOTHING""",
        (key, ""),
    )


def batch_assign(db, idempotency_key, requested_codes=None):
    """在单个事务内完成批量分派，返回可序列化结果。"""
    if idempotency_key is not None:
        existing = _stored_idempotency(db, idempotency_key)
        if existing is not None and existing["result"]:
            # 断网重试或同键并发：行锁会等待占位事务提交，这里拿到的是最终结果。
            return json.loads(existing["result"])
        if not _claim_idempotency(db, idempotency_key):
            # 占位被并发请求抢先，等待其提交后返回原分派，不新增占席。
            stored = _stored_idempotency(db, idempotency_key)["result"]
            return json.loads(stored)

    # 先读待分派剑，再按固定顺序（对阵 → 复核单）加锁，与单剑分派保持
    # 同一加锁顺序，避免手动/批量并发时出现循环等待。
    queued = db.all(
        "SELECT bout_code, touch FROM review_cases WHERE status=%s ORDER BY bout_code, touch",
        (ReviewStatus.QUEUED.value,),
    )
    if requested_codes:
        wanted = {(item["bout_code"], item["touch"]) for item in requested_codes}
        queued = [row for row in queued if (row["bout_code"], row["touch"]) in wanted]

    bout_codes = sorted({row["bout_code"] for row in queued})
    open_bouts = set()
    for code in bout_codes:
        bout = find_bout(db, code, lock=True)
        if bout["ledger_state"] == "open":
            open_bouts.add(code)

    # 封存的对阵不允许分派（与单剑分派保持一致）。
    open_pending = [row for row in queued if row["bout_code"] in open_bouts]
    if open_pending:
        # 逐剑锁定以兼容 PostgreSQL / MySQL，调用方通常已先锁对阵行，冲突极少。
        locked_keys = set()
        for row in open_pending:
            locked = db.one(
                """SELECT bout_code, touch FROM review_cases
                WHERE bout_code=%s AND touch=%s AND status=%s FOR UPDATE""",
                (row["bout_code"], row["touch"], ReviewStatus.QUEUED.value),
            )
            if locked is not None:
                locked_keys.add((locked["bout_code"], locked["touch"]))
        open_pending = [row for row in open_pending
                        if (row["bout_code"], row["touch"]) in locked_keys]

    snapshot = latest_calibration(db)
    reviewer_seats = [
        row["code"] for row in db.all(
            "SELECT code FROM seats WHERE can_review=TRUE ORDER BY code"
        )
    ]
    blocked = _blocked_seats(db)
    candidates, skipped = build_candidates(db, open_pending, snapshot, reviewer_seats, blocked)
    eligible_map = {item["key"]: item["eligible"] for item in candidates}
    pairs = plan_assignment(
        [{"key": item["key"], "span": item["span"]} for item in candidates],
        eligible_map,
    )
    pair_map = dict(pairs)
    assigned = []
    for item in candidates:
        seat = pair_map.get(item["key"])
        if seat is None:
            skipped.append({"bout_code": item["bout_code"], "touch": item["touch"],
                            "reason": "空席不足，批量重排后仍无法占席，留给人工分派。"})
            continue
        changed = db.execute(
            """UPDATE review_cases SET review_seat=%s, status=%s
            WHERE bout_code=%s AND touch=%s AND status=%s""",
            (seat, ReviewStatus.ASSIGNED.value, item["bout_code"], item["touch"],
             ReviewStatus.QUEUED.value),
        )
        if not changed:
            # 行锁内仍被并发改动（理论上不会发生），保守地留给人工。
            skipped.append({"bout_code": item["bout_code"], "touch": item["touch"],
                            "reason": "分派期间复核单状态变化，留给人工分派。"})
            continue
        assigned.append({
            "bout_code": item["bout_code"],
            "touch": item["touch"],
            "seat": seat,
            "corrected_span_ms": item["span"],
            "corrected_readings_ms": item["readings"],
        })

    result = {
        "idempotency_key": idempotency_key,
        "calibration_signature": snapshot["signature"] if snapshot else None,
        "assigned_count": len(assigned),
        "span_total_ms": round(sum(item["corrected_span_ms"] for item in assigned), 2),
        "assigned": assigned,
        "skipped": skipped,
    }
    if idempotency_key is not None:
        db.execute(
            """UPDATE batch_assignments
            SET calibration_signature=%s, assigned_count=%s, result=%s
            WHERE idempotency_key=%s""",
            (result["calibration_signature"], len(assigned),
             json.dumps(result, ensure_ascii=False), idempotency_key),
        )
    return result


def enrich_cases(db, cases):
    """给复核单列表补充校正后读数与极差（供复判交接页展示）。"""
    snapshot = latest_calibration(db)
    effects = seat_effects(snapshot)
    call_map = _case_call_map(db, [{"bout_code": case["bout_code"], "touch": case["touch"]}
                                   for case in cases])
    enriched = []
    for case in cases:
        calls = call_map.get((case["bout_code"], case["touch"]), [])
        readings, missing = corrected_readings(calls, effects)
        row = dict(case)
        row["calibration_signature"] = snapshot["signature"] if snapshot else None
        row["corrected_readings_ms"] = readings
        row["corrected_span_ms"] = reading_span(readings) if readings else None
        row["calibration_missing"] = missing
        enriched.append(row)
    return enriched
