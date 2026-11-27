from dataclasses import dataclass


@dataclass(frozen=True)
class TimingSample:
    bout_code: str
    touch: int
    seat_code: str
    measured_ms: int
    reference_ms: int

    @property
    def delta(self):
        return self.measured_ms - self.reference_ms
