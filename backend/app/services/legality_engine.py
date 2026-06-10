"""Deterministic parking legality engine.

This module is the *only* place legality decisions are made. The AI layer
never decides legality — it just emits rule-DSL objects that this engine
interprets with explicit, testable priority and temporal logic.

The engine is a pure function: (rules, datetime, vehicle context) -> verdict.
"""
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from ..config import get_settings
from ..schemas.legality import (
    ActiveRule,
    LegalityResponse,
    LegalityStatus,
    NextRuleChange,
    VehicleContext,
)
from ..schemas.rules import ParkingRuleDSL, RuleType
from .holidays import HolidayProvider, is_city_holiday
from . import temporal

LOW_CONFIDENCE_THRESHOLD = 0.6


@dataclass
class RuleRecord:
    """A rule plus its persistence metadata (engine itself never touches the DB)."""

    rule: ParkingRuleDSL
    rule_id: str | None = None
    sign_id: str | None = None


@dataclass
class _Verdict:
    status: LegalityStatus
    reason: str
    requires_payment: bool = False
    max_duration_minutes: int | None = None
    steps: list[str] = field(default_factory=list)


def _fmt_dt(dt: datetime) -> str:
    # Windows-safe strftime (no %-d / %-I)
    return dt.strftime("%A %I:%M %p").replace(" 0", " ")


def _prohibitive_for(vehicle: VehicleContext, rule: ParkingRuleDSL) -> bool:
    """Would this rule, while active, make parking illegal for this vehicle?"""
    if rule.type in (RuleType.NO_PARKING, RuleType.STREET_CLEANING):
        return True
    if rule.type == RuleType.LOADING_ZONE and not vehicle.is_loading:
        return True
    if rule.type == RuleType.PERMIT_ONLY and not vehicle.has_permit:
        # Permit blocks with a posted visitor limit are CAUTION, not outright illegal
        return rule.max_duration_minutes is None
    return False


def _resolve_active(
    active: list[RuleRecord], vehicle: VehicleContext, steps: list[str]
) -> _Verdict:
    """Priority/conflict resolution across the currently active rules."""
    by_priority = sorted(active, key=lambda r: r.rule.priority or 0, reverse=True)
    types_active = {r.rule.type for r in by_priority}

    # 1. NO_PARKING / STREET_CLEANING override everything.
    for rec in by_priority:
        if rec.rule.type in (RuleType.NO_PARKING, RuleType.STREET_CLEANING):
            label = (
                "Street cleaning"
                if rec.rule.type == RuleType.STREET_CLEANING
                else "No parking"
            )
            if len(types_active) > 1:
                steps.append(
                    f"{rec.rule.type.value} (priority {rec.rule.priority}) overrides "
                    f"lower-priority rules: "
                    + ", ".join(
                        t.value for t in types_active if t != rec.rule.type
                    )
                )
            return _Verdict(
                LegalityStatus.ILLEGAL,
                f"{label} restriction is active ({rec.rule.human_window()}).",
            )

    # 2. Loading zone.
    for rec in by_priority:
        if rec.rule.type == RuleType.LOADING_ZONE:
            if vehicle.is_loading:
                steps.append("Loading context selected: loading zone permits this stop.")
                return _Verdict(
                    LegalityStatus.LEGAL,
                    f"Loading zone is active and you are loading ({rec.rule.human_window()}).",
                    max_duration_minutes=rec.rule.max_duration_minutes,
                )
            return _Verdict(
                LegalityStatus.ILLEGAL,
                f"Active loading zone ({rec.rule.human_window()}); "
                "regular parking is not allowed.",
            )

    # 3. Permit-only.
    for rec in by_priority:
        if rec.rule.type == RuleType.PERMIT_ONLY:
            zone = rec.rule.permit_zone or "residential"
            if vehicle.has_permit:
                if (
                    rec.rule.permit_zone
                    and vehicle.permit_zone
                    and vehicle.permit_zone.upper() != rec.rule.permit_zone.upper()
                ):
                    return _Verdict(
                        LegalityStatus.ILLEGAL,
                        f"Permit zone mismatch: your permit ({vehicle.permit_zone}) "
                        f"is not valid for zone {rec.rule.permit_zone}.",
                    )
                steps.append(f"Vehicle holds a valid zone {zone} permit.")
                return _Verdict(
                    LegalityStatus.LEGAL,
                    f"Permit-only block (zone {zone}) and your permit applies.",
                )
            if rec.rule.max_duration_minutes:
                limit = rec.rule.max_duration_minutes
                if (
                    vehicle.intended_duration_minutes
                    and vehicle.intended_duration_minutes > limit
                ):
                    return _Verdict(
                        LegalityStatus.ILLEGAL,
                        f"Permit-only zone {zone}: without a permit you are limited "
                        f"to {limit} minutes, but you intend to stay "
                        f"{vehicle.intended_duration_minutes}.",
                        max_duration_minutes=limit,
                    )
                return _Verdict(
                    LegalityStatus.CAUTION,
                    f"Permit-only zone {zone}: without a permit, parking is limited "
                    f"to {limit} minutes.",
                    max_duration_minutes=limit,
                )
            return _Verdict(
                LegalityStatus.ILLEGAL,
                f"Permit-only block (zone {zone}) and vehicle has no permit.",
            )

    # 4. Metered / max-duration / free parking.
    meter = next((r for r in by_priority if r.rule.type == RuleType.METERED), None)
    cap = next(
        (
            r
            for r in by_priority
            if r.rule.max_duration_minutes is not None
        ),
        None,
    )
    limit = cap.rule.max_duration_minutes if cap else None
    if (
        limit is not None
        and vehicle.intended_duration_minutes
        and vehicle.intended_duration_minutes > limit
    ):
        return _Verdict(
            LegalityStatus.ILLEGAL,
            f"Posted time limit is {limit} minutes; you intend to stay "
            f"{vehicle.intended_duration_minutes} minutes.",
            requires_payment=meter is not None,
            max_duration_minutes=limit,
        )
    if meter:
        msg = f"Metered parking is in effect ({meter.rule.human_window()}); pay the meter."
        if limit:
            msg += f" Time limit: {limit} minutes."
        return _Verdict(
            LegalityStatus.LEGAL, msg, requires_payment=True, max_duration_minutes=limit
        )
    if cap:
        return _Verdict(
            LegalityStatus.LEGAL,
            f"Parking allowed with a {limit}-minute limit.",
            max_duration_minutes=limit,
        )
    free = next((r for r in by_priority if r.rule.type == RuleType.FREE_PARKING), None)
    if free:
        return _Verdict(LegalityStatus.LEGAL, "Free parking is in effect.")

    return _Verdict(LegalityStatus.LEGAL, "No restriction is currently active.")


def quick_status(
    records: list[RuleRecord],
    at: datetime,
    vehicle: VehicleContext | None = None,
    holiday: HolidayProvider = is_city_holiday,
) -> LegalityStatus:
    """Status-only fast path for bulk evaluation (timeline scrubbing).

    Skips explanation building and next-transition search; uses the exact
    same activation and priority-resolution logic as ``evaluate``.
    """
    if not records:
        return LegalityStatus.UNKNOWN
    vehicle = vehicle or VehicleContext()
    active = [r for r in records if temporal.is_active(r.rule, at, holiday)]
    verdict = _resolve_active(active, vehicle, [])
    pool = active or records
    if (
        verdict.status == LegalityStatus.LEGAL
        and min(r.rule.confidence for r in pool) < LOW_CONFIDENCE_THRESHOLD
    ):
        return LegalityStatus.CAUTION
    return verdict.status


def minutes_until_prohibited(
    records: list[RuleRecord],
    at: datetime,
    vehicle: VehicleContext | None = None,
    holiday: HolidayProvider = is_city_holiday,
) -> float | None:
    """Minutes until the next window that would make parking illegal for this
    vehicle. 0 if one is active now; None if none within the search horizon.
    """
    vehicle = vehicle or VehicleContext()
    best: datetime | None = None
    for rec in records:
        if not _prohibitive_for(vehicle, rec.rule):
            continue
        for start, end in temporal.upcoming_windows(rec.rule, at, holiday=holiday):
            if start <= at < end:
                return 0.0
            if start > at and (best is None or start < best):
                best = start
    if best is None:
        return None
    return (best - at).total_seconds() / 60.0


def _annotated_active(active: list[RuleRecord]) -> list[ActiveRule]:
    ordered = sorted(active, key=lambda r: r.rule.priority or 0, reverse=True)
    return [
        ActiveRule(
            rule=rec.rule,
            rule_id=rec.rule_id,
            sign_id=rec.sign_id,
            verdict_contribution="drove verdict" if i == 0 else "overridden by higher priority",
        )
        for i, rec in enumerate(ordered)
    ]


def evaluate(
    records: list[RuleRecord],
    at: datetime,
    vehicle: VehicleContext | None = None,
    curb_segment_id: str = "",
    holiday: HolidayProvider = is_city_holiday,
) -> LegalityResponse:
    vehicle = vehicle or VehicleContext()
    tz = ZoneInfo(get_settings().local_timezone)
    if at.tzinfo is not None:
        at = at.astimezone(tz).replace(tzinfo=None)

    steps: list[str] = []
    rules = [r.rule for r in records]

    def localize(dt: datetime) -> datetime:
        return dt.replace(tzinfo=tz)

    # --- No data at all -> UNKNOWN ----------------------------------------
    if not records:
        return LegalityResponse(
            status=LegalityStatus.UNKNOWN,
            reason="No parking rules are known for this curb segment.",
            explanation_steps=[
                "Selected curb segment has 0 rules.",
                "Without rule data the engine cannot determine legality.",
            ],
            confidence=0.0,
            evaluated_at=localize(at),
            curb_segment_id=curb_segment_id,
        )

    steps.append(f"Selected curb segment has {len(records)} rule(s).")
    steps.append(f"Evaluation time is {_fmt_dt(at)} ({at.date().isoformat()}).")
    if holiday(at.date()):
        steps.append("This date is a city holiday: holiday-excepted rules are suspended.")

    # --- Which rules are active right now ----------------------------------
    active = [r for r in records if temporal.is_active(r.rule, at, holiday)]
    for rec in active:
        steps.append(
            f"{rec.rule.type.value} rule matches now ({rec.rule.human_window()})."
        )
    if not active:
        steps.append("No rule window matches the selected time.")

    verdict = _resolve_active(active, vehicle, steps)

    # --- Duration look-ahead ------------------------------------------------
    if (
        verdict.status in (LegalityStatus.LEGAL, LegalityStatus.CAUTION)
        and vehicle.intended_duration_minutes
    ):
        prohibitive: list[tuple[datetime, datetime, ParkingRuleDSL]] = []
        for rec in records:
            if not _prohibitive_for(vehicle, rec.rule):
                continue
            for start, end in temporal.upcoming_windows(rec.rule, at, holiday=holiday):
                prohibitive.append((start, end, rec.rule))
        hit = temporal.first_violation_start(
            prohibitive, at, vehicle.intended_duration_minutes
        )
        if hit and hit[0] > at:  # strictly future (already-active handled above)
            when, rule = hit
            steps.append(
                f"Intended stay of {vehicle.intended_duration_minutes} min crosses "
                f"into a {rule.type.value} window starting {_fmt_dt(when)}."
            )
            verdict = _Verdict(
                LegalityStatus.CAUTION,
                f"Legal now, but your intended stay crosses into a "
                f"{rule.type.value.replace('_', ' ').lower()} restriction starting at "
                f"{when.strftime('%I:%M %p').lstrip('0')}. Move your vehicle before then.",
                requires_payment=verdict.requires_payment,
                max_duration_minutes=verdict.max_duration_minutes,
            )

    steps.extend(verdict.steps)

    # --- Confidence ---------------------------------------------------------
    pool = active or records
    confidence = round(min(r.rule.confidence for r in pool), 3)
    if (
        verdict.status == LegalityStatus.LEGAL
        and confidence < LOW_CONFIDENCE_THRESHOLD
    ):
        steps.append(
            f"Rule confidence {confidence:.2f} is below "
            f"{LOW_CONFIDENCE_THRESHOLD}: downgrading LEGAL to CAUTION."
        )
        verdict.status = LegalityStatus.CAUTION
        verdict.reason += " (Low-confidence sign extraction; verify posted signs.)"

    # --- Next rule change -----------------------------------------------------
    next_change = None
    transition = temporal.next_transition(rules, at, holiday=holiday)
    if transition:
        when, rule, kind = transition
        next_change = NextRuleChange(
            at=localize(when),
            description=f"{rule.type.value.replace('_', ' ').title()} "
            f"({rule.human_window()}) {kind}.",
        )
        steps.append(f"Next rule change: {next_change.description} at {_fmt_dt(when)}.")

    return LegalityResponse(
        status=verdict.status,
        reason=verdict.reason,
        active_rules=_annotated_active(active),
        next_rule_change=next_change,
        explanation_steps=steps,
        confidence=confidence,
        requires_payment=verdict.requires_payment,
        max_duration_minutes=verdict.max_duration_minutes,
        source_sign_ids=sorted({rec.sign_id for rec in active if rec.sign_id}),
        evaluated_at=localize(at),
        curb_segment_id=curb_segment_id,
    )
