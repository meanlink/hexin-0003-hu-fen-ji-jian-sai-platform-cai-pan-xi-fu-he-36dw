from .ridge import fit
import json

DEMO_BOUTS = (
    ("U17-A07", "U17 重剑", "01", "陶翎", "董桑", "09:25", 12, 11, "open"),
    ("U17-A11", "U17 重剑", "02", "邓远", "徐越", "10:10", 15, 13, "open"),
    ("U20-B03", "U20 重剑", "04", "胡沫", "卫逐", "10:45", 9, 15, "locked"),
    ("U20-B08", "U20 重剑", "04", "梁离", "白涧", "11:30", 0, 0, "open"),
)
DEMO_SEATS = (
    ("R01", "周榕 · A 席", True),
    ("R02", "姜鹭 · B 席", True),
    ("R03", "韩霄 · 独立席", True),
    ("R04", "田音 · 观察席", False),
)


def seed(db):
    for row in DEMO_BOUTS:
        db.execute(
            """INSERT INTO bouts(code,division,piste,left_name,right_name,slot,left_score,right_score,ledger_state)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            row,
        )
    for row in DEMO_SEATS:
        db.execute("INSERT INTO seats VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", row)

    for bi, (code, *_) in enumerate(DEMO_BOUTS[:3]):
        for touch in range(1, 5):
            for seat_index, seat in enumerate(("R01", "R02", "R04")):
                ref = 12 * touch - 32
                call = ("left", "right", "double", "left")[touch - 1]
                if code == "U17-A07" and touch == 2 and seat == "R02":
                    call = "none"
                if code == "U17-A11" and touch == 4 and seat == "R01":
                    call = "double"
                if code == "U20-B03" and touch == 3 and seat == "R02":
                    call = "none"
                timing = ref + (17, -4, 5)[seat_index] + (bi * 5 - 4) + (touch % (seat_index + 2))
                db.execute(
                    """INSERT INTO calls(bout_code,touch,seat_code,bout_second,verdict,measured_ms,reference_ms)
                    VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (code, touch, seat, 30 * touch + 8 * bi, call, timing, ref),
                )

    for row in (
        ("U17-A11", 4, None, None, "", "queued"),
        ("U20-B03", 3, "R03", "double", "复判席复看台边回放，双方在同一判读窗口。", "resolved"),
    ):
        db.execute(
            """INSERT INTO review_cases(bout_code,touch,review_seat,resolution,memo,status)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            row,
        )

    snapshot = fit(db.all(
        "SELECT bout_code,touch,seat_code,measured_ms,reference_ms FROM calls WHERE bout_code IN (%s,%s,%s) AND reference_ms IS NOT NULL",
        tuple(v[0] for v in DEMO_BOUTS[:3]),
    ))
    if not db.one("SELECT signature FROM calibrations LIMIT 1"):
        db.execute(
            """INSERT INTO calibrations(signature,sample_count,rmse,result) VALUES (%s,%s,%s,%s)
            ON CONFLICT DO NOTHING""",
            (snapshot["signature"], snapshot["sample_count"], snapshot["rmse"], json.dumps(snapshot)),
        )
    return {
        table: db.one(f"SELECT COUNT(*) AS total FROM {table}")["total"]
        for table in ("bouts", "seats", "calls", "review_cases", "calibrations")
    }
