"""
Rule-based urgency scoring (Member 4: ML). Adapted from CampusFix priority_engine.py).

Each impact answer earns points; the total maps to a level. The numbers are the
CampusFix ones. They're all in the tables below, so retuning means editing numbers here.

    Students affected   1-9 -> 1   10-49 -> 2   50-99 -> 3   100+ -> 4
    Severity            minor 1    moderate 2   severe 3
    Academic impact     low 1      medium 2     high 3
    Duration (hours)    <8 -> 1    8-23 -> 2    24+ -> 3
    Mendly extra        +1 per "this affects me too", max +3

    Total (4-16):  Critical 11+   High 8+   Medium 5+   Low below 5
"""

# (minimum students, points), checked top-down
STUDENT_POINTS = [(100, 4), (50, 3), (10, 2), (1, 1)]
SEVERITY_POINTS = {"minor": 1, "moderate": 2, "severe": 3}
IMPACT_POINTS = {"low": 1, "medium": 2, "high": 3}
# (minimum hours, points), checked top-down
DURATION_POINTS = [(24, 3), (8, 2), (0, 1)]
METOO_MAX_POINTS = 3

LEVEL_THRESHOLDS = [(11, "Critical"), (8, "High"), (5, "Medium"), (0, "Low")]
LEVELS = [level for _, level in LEVEL_THRESHOLDS]          # most urgent first

# The form offers friendly choices; each is stored as a number of hours.
DURATION_CHOICES = {
    2: "Just started (under 8 h)",
    12: "Most of today (8-24 h)",
    48: "1-3 days",
    168: "About a week",
    336: "More than a week",
}
MAX_HOURS = 24 * 365


def _from_table(value, table):
    for minimum, points in table:
        if value >= minimum:
            return points
    return table[-1][1]


def score_parts(students: int, severity: str, impact: str, hours: float, metoo: int = 0):
    """Points for each factor, as (label, points) pairs, which the report page shows."""
    return [
        (f"{students} students affected", _from_table(students, STUDENT_POINTS)),
        (f"Severity: {severity}", SEVERITY_POINTS[severity]),
        (f"Academic impact: {impact}", IMPACT_POINTS[impact]),
        (f"Going on for ~{hours:g} h", _from_table(hours, DURATION_POINTS)),
        (f"{metoo} x 'affects me too'", min(metoo, METOO_MAX_POINTS)),
    ]


def recommend_priority(students: int, severity: str, impact: str, hours: float, metoo: int = 0):
    """Same contract as CampusFix: returns {"total_score", "recommended_priority"}."""
    total = sum(points for _, points in score_parts(students, severity, impact, hours, metoo))
    level = next(level for minimum, level in LEVEL_THRESHOLDS if total >= minimum)
    return {"total_score": total, "recommended_priority": level}
