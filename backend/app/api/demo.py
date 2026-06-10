"""Demo scenarios.

Times are computed relative to "now" (e.g. "next Tuesday 10:35 AM") so every
scenario stays live and demonstrable on any date.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from ..config import get_settings
from ..schemas.curbs import DemoScenario

router = APIRouter(prefix="/demo", tags=["demo"])

MON, TUE, WED, THU, FRI = range(5)


def _next(weekday: int, hour: int, minute: int = 0) -> datetime:
    tz = ZoneInfo(get_settings().local_timezone)
    now = datetime.now(tz).replace(tzinfo=None)
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    days_ahead = (weekday - now.weekday()) % 7
    candidate += timedelta(days=days_ahead)
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


@router.get("/scenarios", response_model=list[DemoScenario])
def demo_scenarios():
    return [
        DemoScenario(
            id="legal-now-cleaning-later",
            title="Legal now, street cleaning later",
            description="Hayes St before metering starts; street cleaning begins at 10 AM.",
            curb_segment_id="seg-hayes-st-franklin-st-gough-st-n",
            at=_next(TUE, 8, 30),
            expected_status="LEGAL",
        ),
        DemoScenario(
            id="illegal-cleaning-active",
            title="Illegal now: street cleaning in progress",
            description="Same Hayes St block during the Tuesday 10-12 sweeping window.",
            curb_segment_id="seg-hayes-st-franklin-st-gough-st-n",
            at=_next(TUE, 10, 35),
            expected_status="ILLEGAL",
        ),
        DemoScenario(
            id="metered-legal",
            title="Metered parking, currently legal",
            description="Hayes St on a weekday afternoon: pay the meter, 2-hour limit.",
            curb_segment_id="seg-hayes-st-gough-st-octavia-blvd-s",
            at=_next(MON, 14, 0),
            expected_status="LEGAL",
        ),
        DemoScenario(
            id="permit-no-permit",
            title="Permit-only block, no permit",
            description="Oak St strict RPP Area S block without a permit: tow-away.",
            curb_segment_id="seg-oak-st-gough-st-octavia-blvd-n",
            at=_next(WED, 10, 0),
            has_permit=False,
            expected_status="ILLEGAL",
        ),
        DemoScenario(
            id="permit-with-permit",
            title="Permit-only block, with permit",
            description="Same Oak St block, but the vehicle holds an Area S permit.",
            curb_segment_id="seg-oak-st-gough-st-octavia-blvd-n",
            at=_next(WED, 10, 0),
            has_permit=True,
            expected_status="LEGAL",
        ),
        DemoScenario(
            id="loading-zone",
            title="Loading zone (not loading)",
            description="Hayes St yellow zone during commercial loading hours.",
            curb_segment_id="seg-hayes-st-gough-st-octavia-blvd-n",
            at=_next(THU, 11, 0),
            expected_status="ILLEGAL",
        ),
        DemoScenario(
            id="no-rules-unknown",
            title="No rules known",
            description="A Grove St block face with no sign data yet.",
            curb_segment_id="seg-grove-st-octavia-blvd-laguna-st-s",
            at=_next(MON, 12, 0),
            expected_status="UNKNOWN",
        ),
        DemoScenario(
            id="duration-crosses-cleaning",
            title="Stay crosses into street cleaning",
            description="Park at 8:30 AM for 3 hours; sweeping starts at 10 AM.",
            curb_segment_id="seg-hayes-st-octavia-blvd-laguna-st-n",
            at=_next(TUE, 8, 30),
            intended_duration_minutes=180,
            expected_status="CAUTION",
        ),
        DemoScenario(
            id="overnight-tow",
            title="Overnight tow-away active",
            description="Fell St at 11:30 PM inside the 10 PM-6 AM tow window.",
            curb_segment_id="seg-fell-st-gough-st-octavia-blvd-s",
            at=_next(FRI, 23, 30),
            expected_status="ILLEGAL",
        ),
        DemoScenario(
            id="permit-visitor-limit",
            title="Visitor parking in a permit zone",
            description="Grove St RPP block without a permit: 2-hour visitor cap applies.",
            curb_segment_id="seg-grove-st-gough-st-octavia-blvd-n",
            at=_next(MON, 11, 0),
            has_permit=False,
            intended_duration_minutes=90,
            expected_status="CAUTION",
        ),
    ]
