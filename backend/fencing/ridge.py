from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
import math

from .models import TimingSample


def solve_positive_system(matrix, values):
    """Solve the ridge normal equations with Cholesky decomposition."""
    n = len(values)
    factor = [[0.0] * n for _ in range(n)]
    for row in range(n):
        for col in range(row + 1):
            residual = matrix[row][col] - sum(factor[row][k] * factor[col][k] for k in range(col))
            factor[row][col] = math.sqrt(residual) if row == col else residual / factor[col][col]
    forward = []
    for row in range(n):
        forward.append((values[row] - sum(factor[row][col] * forward[col] for col in range(row))) / factor[row][row])
    solution = [0.0] * n
    for row in reversed(range(n)):
        solution[row] = (forward[row] - sum(factor[col][row] * solution[col] for col in range(row + 1, n))) / factor[row][row]
    return solution


def fit(rows):
    samples = sorted(
        (TimingSample(row["bout_code"], row["touch"], row["seat_code"], row["measured_ms"], row["reference_ms"])
         for row in rows),
        key=lambda item: (item.bout_code, item.touch, item.seat_code),
    )
    paired = defaultdict(list)
    for sample in samples:
        paired[sample.bout_code, sample.touch].append(sample)
    samples = [sample for sample in samples if len(paired[sample.bout_code, sample.touch]) >= 2]
    seats = sorted({s.seat_code for s in samples})
    bouts = sorted({s.bout_code for s in samples})
    if len(samples) < 6 or len(seats) < 2 or len(bouts) < 2:
        raise ValueError("至少需要 2 场对阵、2 个裁判席和 6 条双方均有基准值的判读。")

    seat_index = {seat: j + 1 for j, seat in enumerate(seats)}
    bout_index = {bout: j + 1 + len(seats) for j, bout in enumerate(bouts)}
    n = 1 + len(seats) + len(bouts)
    gram = [[0.0] * n for _ in range(n)]
    target = [0.0] * n
    seat_penalty, bout_penalty = 2.0, 4.0
    for j in range(1, n):
        gram[j][j] = seat_penalty if j <= len(seats) else bout_penalty
    for sample in samples:
        columns = (0, seat_index[sample.seat_code], bout_index[sample.bout_code])
        for row in columns:
            target[row] += sample.delta
            for col in columns:
                gram[row][col] += 1
    weights = solve_positive_system(gram, target)
    residuals = [
        s.delta - weights[0] - weights[seat_index[s.seat_code]] - weights[bout_index[s.bout_code]]
        for s in samples
    ]
    counts = Counter(s.seat_code for s in samples)
    signature = sha256(json.dumps([asdict(s) for s in samples], sort_keys=True).encode()).hexdigest()
    return {
        "signature": signature,
        "sample_count": len(samples),
        "bout_count": len(bouts),
        "rmse": round(math.sqrt(sum(e * e for e in residuals) / len(samples)), 3),
        "intercept_ms": round(weights[0], 2),
        "seats": [
            {"seat_code": seat, "effect_ms": round(weights[j], 2), "samples": counts[seat]}
            for seat, j in seat_index.items()
        ],
        "bouts": [{"bout_code": bout, "effect_ms": round(weights[j], 2)} for bout, j in bout_index.items()],
    }
