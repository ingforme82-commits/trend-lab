"""지정된 하락 구간의 두 기준점을 유지하고 추가 접촉만 센다. 선을 임의로 재맞추지 않는다."""
from __future__ import annotations

import math


def anchored_side(values: list[float], dates: list[str], start: int, second_start: str, last: int,
                  upper: bool, *, tolerance_pct: float = 0.75, min_spacing: int = 3,
                  second_end: str | None = None, exclude: frozenset | set = frozenset()) -> dict | None:
    """exclude = 비정상 봉 인덱스(11/30 티켓 dev-20261130-2300 2차: 대만 일괄 상한가 고정봉 등) — 둘째 기준점·접촉·관통 계산에서 뺀다."""
    if len(values) != len(dates) or not (0 <= start < last < len(values)):
        return None
    if not all(math.isfinite(v) and v > 0 for v in values[:last + 1]):
        return None
    tolerance, spacing = float(tolerance_pct), int(min_spacing)
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 2 or spacing < 1:
        raise ValueError("Invalid contact settings")
    candidates = [i for i in range(start + 1, last + 1)
                  if dates[i] >= second_start and (second_end is None or dates[i] <= second_end)
                  and i - start >= spacing and i not in exclude]
    if not candidates:
        return None
    # 과거 방식의 외곽선: 기존 첫 기준점을 유지하고 이후 가장 바깥 고점/저점을 연결.
    # second_end 가 있으면 둘째 기준점은 그 구간 안에서만 고른다. 구간이 지난 뒤의 새 고점·저점은
    # 선을 다시 기울이지 않고 돌파·이탈로 남는다(운영자 11/30 "채널은 고정돼야 돌파가 보인다").
    fixed_end = max(candidates) if second_end is not None else last
    second = (max if upper else min)(candidates, key=lambda i: (values[i] - values[start]) / (i - start))
    slope = (values[second] - values[start]) / (second - start)
    intercept = values[start] - slope * start
    hits = sorted([start, second])
    for i in range(start + 1, last):
        if i in hits or i in exclude or any(abs(i - j) < spacing for j in hits):
            continue
        before, value, after = values[i - 1:i + 2]
        if value == before:
            continue  # 같은 평평한 구간을 여러 접촉으로 세지 않는다.
        pivot = value >= before and value >= after if upper else value <= before and value <= after
        line = slope * i + intercept
        if pivot and line > 0 and abs(value / line - 1) * 100 <= tolerance + 1e-9:
            hits.append(i)
            hits.sort()
    overlap = 0.0
    active_overlap = 0.0
    for i in range(start, last + 1):
        if i in exclude:
            continue
        line = slope * i + intercept
        if line <= 0:
            overlap = float("inf")
            active_overlap = float("inf")
            break
        penetration = (values[i] / line - 1) * 100 if upper else (1 - values[i] / line) * 100
        overlap = max(overlap, penetration)
        if start <= i <= fixed_end:  # 두 기준점 사이도 형성 구간이다. 이후 돌파는 별도 판정.
            active_overlap = max(active_overlap, penetration)
    return {"slope": slope, "intercept": intercept, "touches": hits, "anchors": [start, second],
            "start": start, "verified": active_overlap <= tolerance + 1e-9,
            "max_overlap_pct": overlap if math.isfinite(overlap) else None,
            "active_overlap_pct": active_overlap if math.isfinite(active_overlap) else None}
