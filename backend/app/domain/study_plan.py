"""Spaced review and the 30-day study plan, as pure scheduling rules.

A completed lesson is reviewed after 1, 3, 7 and 14 days. Passing a review moves
it to the next interval; failing sends it back to the first. After the last
interval it is mastered and needs no more reviews.

A study plan stores only its ordered new lessons. Each day's list is worked out
when it is shown: reviews that are due come first, then the next new lessons,
up to the daily limit. Unfinished lessons from missed days simply come next, so
nothing piles up.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

REVIEW_INTERVALS: tuple[int, ...] = (1, 3, 7, 14)
PLAN_DAYS = 30
DEFAULT_PER_DAY = 5
MIN_PER_DAY, MAX_PER_DAY = 3, 7
# While new lessons remain, at least this many of a day's slots are new lessons, so each
# day mixes kinds; reviews that do not fit wait for the next day.
MIN_NEW_PER_DAY = 2

ItemKind = Literal["new", "review"]
ItemStatus = Literal["pending", "done", "skipped"]


@dataclass(frozen=True)
class ReviewStep:
    stage: int
    due: date | None  # None once mastered


def first_review(completed_on: date) -> ReviewStep:
    return ReviewStep(1, completed_on + timedelta(days=REVIEW_INTERVALS[0]))


def next_review(stage: int, passed: bool, reviewed_on: date) -> ReviewStep:
    """`stage` is the review just taken (1-based)."""
    if not passed:
        return first_review(reviewed_on)
    if stage >= len(REVIEW_INTERVALS):
        return ReviewStep(stage + 1, None)
    return ReviewStep(stage + 1, reviewed_on + timedelta(days=REVIEW_INTERVALS[stage]))


# ---------------------------------------------------------------------------
# Building a plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CatalogEntry:
    id: str
    family: str
    patterns: tuple[str, ...] = ()
    sequence: int = 0
    prerequisites: tuple[str, ...] = ()


@dataclass(frozen=True)
class Need:
    pattern_key: str
    count: int


@dataclass(frozen=True)
class PlannedLesson:
    position: int
    lesson_id: str
    day: int  # 1-based day it is planned for


# The order of the other families: practise widely first, use it in real situations last.
_PHASE_FAMILIES: tuple[tuple[str, ...], ...] = (
    ("grow", "style"),
    ("grow", "style", "roleplay"),
    ("roleplay", "style", "grow"),
)


def lessons_for_needs(needs: list[Need], catalog: list[CatalogEntry]) -> list[str]:
    """Lessons for the learner's mistakes, most frequent first, each lesson once; fix lessons win ties."""
    ranked = sorted(catalog, key=lambda entry: (entry.family != "fix", bool(entry.sequence)))
    ordered: list[str] = []
    for need in sorted(needs, key=lambda item: -item.count):
        for entry in ranked:
            if need.pattern_key in entry.patterns and entry.id not in ordered:
                ordered.append(entry.id)
                break
    return ordered


def build_plan(
    *,
    needs: list[Need],
    catalog: list[CatalogEntry],
    extra_fix: list[str] = (),
    days: int = PLAN_DAYS,
    per_day: int = DEFAULT_PER_DAY,
    completed: frozenset[str] = frozenset(),
) -> list[PlannedLesson]:
    """The plan's new lessons in order, each with the day it is planned for.

    Fix lessons for the learner's own mistakes come first, alternating with the
    other families: connectors and expressions and styles early on, more
    role-plays later, where the fixed patterns are used in real situations.
    Reviews are not planned here; they follow from what is actually completed.
    """
    fix_queue = [*lessons_for_needs(needs, catalog), *extra_fix]
    fix_queue += [entry.id for entry in catalog if entry.family == "fix" and entry.id not in fix_queue]
    others: dict[str, list[str]] = {
        family: [entry.id for entry in catalog if entry.family == family and entry.id not in fix_queue]
        for family in ("grow", "style", "roleplay")
    }
    total_others = sum(len(items) for items in others.values())
    order: list[str] = []
    turn = 0
    while fix_queue or any(others.values()):
        if fix_queue and (turn % 2 == 0 or not any(others.values())):
            order.append(fix_queue.pop(0))
        else:
            stage = min(
                len(_PHASE_FAMILIES) - 1, (total_others - sum(map(len, others.values()))) * 3 // total_others
            )
            families = _PHASE_FAMILIES[stage]
            family = next(
                (name for name in families[turn // 2 % len(families) :] + families if others[name]),
                next(name for name, items in others.items() if items),
            )
            order.append(others[family].pop(0))
        turn += 1
    # The biggest needs come back once more in full, after their first reviews.
    order += lessons_for_needs(needs, catalog)[:2]
    if any(entry.sequence for entry in catalog):
        # A curriculum is ordered by learning sequence, with prerequisites inserted
        # before application tasks. Only actual mistake needs pull foundation work forward.
        needed = lessons_for_needs(needs, catalog)
        curriculum = sorted((entry for entry in catalog if entry.sequence), key=lambda entry: entry.sequence)
        order = [*needed, *(entry.id for entry in curriculum), *order]
    by_id = {entry.id: entry for entry in catalog}
    sequenced: list[str] = []
    visited = set(completed)
    visiting: set[str] = set()

    def add(lesson_id: str) -> None:
        if lesson_id in visited:
            return
        if lesson_id in visiting:
            raise ValueError("Cyclic lesson prerequisites")
        entry = by_id[lesson_id]
        visiting.add(lesson_id)
        for required in entry.prerequisites:
            add(required)
        visiting.remove(lesson_id)
        visited.add(lesson_id)
        sequenced.append(lesson_id)

    for lesson_id in order:
        add(lesson_id)
    # A small foundation library can repeat the most important mistake needs.
    if not any(entry.sequence for entry in catalog):
        sequenced += [item for item in lessons_for_needs(needs, catalog)[:2] if item not in completed]
    order = sequenced
    # Each lesson's planned day is where it falls when every day goes as planned.
    projected = plan_days(
        start=date.min,
        days=days,
        per_day=per_day,
        items=[
            PlanItemState(str(index), index, lesson_id, 0, "pending")
            for index, lesson_id in enumerate(order, 1)
        ],
        reviews=[],
        reviews_done={},
        today=date.min,
    )
    planned_day = {slot.item_id: day.day for day in projected for slot in day.slots if slot.kind == "new"}
    return [
        PlannedLesson(index, lesson_id, planned_day[str(index)])
        for index, lesson_id in enumerate(order, start=1)
        if str(index) in planned_day
    ]


# ---------------------------------------------------------------------------
# Showing a plan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanItemState:
    id: str
    position: int
    lesson_id: str
    planned_day: int
    status: ItemStatus
    completed_on: date | None = None


@dataclass(frozen=True)
class DueReview:
    lesson_id: str
    stage: int
    due: date


@dataclass
class DaySlot:
    kind: ItemKind
    lesson_id: str
    item_id: str | None = None
    status: ItemStatus = "pending"
    review_stage: int | None = None
    overdue: bool = False


@dataclass
class PlanDay:
    day: int
    date: date
    slots: list[DaySlot] = field(default_factory=list)

    @property
    def done(self) -> int:
        return sum(slot.status == "done" for slot in self.slots)


def plan_days(
    *,
    start: date,
    days: int,
    per_day: int,
    items: list[PlanItemState],
    reviews: list[DueReview],
    reviews_done: dict[date, list[str]],
    today: date,
) -> list[PlanDay]:
    """Every day of the plan with its slots.

    Past days show what was done on them. Today and later days are projected:
    due reviews first (overdue ones today), then pending new lessons in order,
    never more than `per_day` in one day.
    """
    result = [PlanDay(index + 1, start + timedelta(days=index)) for index in range(days)]
    by_date = {day.date: day for day in result}
    for item in items:
        if item.status == "done" and item.completed_on is not None and item.completed_on in by_date:
            by_date[item.completed_on].slots.append(DaySlot("new", item.lesson_id, item.id, "done"))
    for done_on, lesson_ids in reviews_done.items():
        if done_on in by_date:
            by_date[done_on].slots.extend(
                DaySlot("review", lesson_id, status="done") for lesson_id in lesson_ids
            )

    # Projected days assume each lesson is done on the day shown and each review passes,
    # so later reviews appear where they would fall; real results replace them as they happen.
    pending_reviews = sorted(reviews, key=lambda review: review.due)
    pending_new = [item for item in sorted(items, key=lambda item: item.position) if item.status == "pending"]
    for day in result:
        if day.date < today:
            continue
        room = per_day - len(day.slots)
        keep_for_new = min(MIN_NEW_PER_DAY, len(pending_new))
        due = [review for review in pending_reviews if review.due <= day.date]
        for review in due[: max(0, room - keep_for_new)]:
            day.slots.append(
                DaySlot("review", review.lesson_id, review_stage=review.stage, overdue=review.due < day.date)
            )
            pending_reviews.remove(review)
            following = next_review(review.stage, True, day.date)
            if following.due is not None:
                pending_reviews.append(DueReview(review.lesson_id, following.stage, following.due))
            room -= 1
        while room > 0 and pending_new:
            item = pending_new.pop(0)
            day.slots.append(
                DaySlot("new", item.lesson_id, item.id, item.status, overdue=item.planned_day < day.day)
            )
            step = first_review(day.date)
            pending_reviews.append(DueReview(item.lesson_id, step.stage, step.due))
            room -= 1
        pending_reviews.sort(key=lambda review: review.due)
    return result
