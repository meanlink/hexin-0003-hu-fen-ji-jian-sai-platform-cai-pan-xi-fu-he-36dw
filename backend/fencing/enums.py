from enum import StrEnum


class Verdict(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    DOUBLE = "double"
    NONE = "none"


class ReviewStatus(StrEnum):
    QUEUED = "queued"
    ASSIGNED = "assigned"
    RESOLVED = "resolved"


class LedgerState(StrEnum):
    OPEN = "open"
    LOCKED = "locked"
