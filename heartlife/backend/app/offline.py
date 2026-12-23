"""Authenticated phone uploads. No new identity, no implicit overwrite or remote delete."""
from datetime import date, timedelta
from hashlib import sha256
import json
from typing import Literal
from uuid import UUID, NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.clock import Clock, user_local_date
from app.core.deps import get_clock, get_current_user, get_db
from app.core.errors import AppError
from app.db.models import Checkin, JournalEntry, Plan, PlanVersion, RecycledJournal, User
from app.journal.schemas import JournalUpsertRequest
from app.journal.service import upsert_user_journal
from app.plans.schemas import CreatePlanRequest
from app.plans.service import weekdays_to_mask

router = APIRouter(tags=["offline"])


class Journal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["journal"]
    day: date
    entry: JournalUpsertRequest


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    since: date
    mask: int = Field(ge=0, le=127)


class Routine(CreatePlanRequest):
    type: Literal["plan"]
    id: UUID
    history: list[Schedule] = Field(min_length=1, max_length=3660)
    checks: list[date] = Field(max_length=3660)
    active: bool


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: str
    base: str | None = None
    item: Journal | Routine = Field(discriminator="type")


def revision(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def needs_write(current, desired, base):
    if current == desired:
        return False
    if current != base:
        raise AppError(409, "PHONE_CONFLICT", "云端资料有变化，已保留两端内容")
    return True


PLAN_FIELDS = ("title", "template_key", "active", "reminder_enabled", "reminder_time")


def plan_revision(plan, versions, done):
    return revision([{field: getattr(plan, field) for field in PLAN_FIELDS},
                     [(v.effective_from, v.effective_to, v.weekday_mask, v.active,
                       v.start_date, v.end_date, v.reminder_time) for v in versions],
                     sorted(c.local_date for c in done if c.completed)])


def save_plan(db, user, item, base, clock, *, replica=False):
    today = user_local_date(clock, user.timezone)
    dates = [v.since for v in item.history]
    # PATCH stages schedule changes for tomorrow. Only an existing schedule
    # can carry that revision. New plans and check-ins cannot start in the future.
    if (dates != sorted(set(dates)) or not date(2000, 1, 1) <= dates[0] <= today
            or dates[-1] > today + timedelta(days=1)
            or item.history[-1].mask != (weekdays_to_mask(item.weekdays) if item.active else 0)
            or any(d < dates[0] or d > today for d in item.checks)
            or (not replica and (item.start_date or item.end_date))):
        raise AppError(422, "INVALID_HISTORY", "请核对计划日期与执行日")
    uid = item.id.hex if replica else uuid5(NAMESPACE_URL, f"heartlife:phone:{user.id}:{item.id}").hex
    plan = db.get(Plan, uid)
    fields = PLAN_FIELDS
    values = {field: getattr(item, field) for field in fields}
    history = [(v.since, dates[i+1]-timedelta(days=1) if i+1 < len(dates) else None,
                v.mask or weekdays_to_mask(item.weekdays), bool(v.mask), item.start_date or dates[0],
                item.end_date, item.reminder_time)
               for i, v in enumerate(item.history)]
    checks = sorted(set(item.checks))
    desired = revision([values, history, checks])
    current = None
    if plan:
        if plan.owner_id != user.id:
            raise AppError(403, "WRONG_PROFILE", "请核对账号")
        versions = db.scalars(select(PlanVersion).where(PlanVersion.plan_id == uid)
                              .order_by(PlanVersion.effective_from)).all()
        done = db.scalars(select(Checkin).where(Checkin.plan_id == uid)).all()
        current = plan_revision(plan, versions, done)
        if replica:
            # Retain details not editable on the phone, including previous reminder times.
            old = {v.effective_from: v for v in versions}
            for i, (start, end, mask, active, first, last, reminder) in enumerate(history):
                previous = old.get(start)
                if previous and start <= today:
                    history[i] = (start, end, mask, active, previous.start_date, previous.end_date,
                                  previous.reminder_time)
            desired = revision([values, history, checks])
    if needs_write(current, desired, base):
        if plan:
            for row in [*versions, *done]:
                db.delete(row)
            for field, value in values.items():
                setattr(plan, field, value)
            plan.updated_at = clock.now()
        else:
            db.add(Plan(id=uid, owner_id=user.id, **values))
        db.flush()
        for i, (start, end, mask, active, first, last, reminder) in enumerate(history):
            db.add(PlanVersion(plan_id=uid, version_num=i+1, effective_from=start, effective_to=end,
                               weekday_mask=mask, active=active, start_date=first, end_date=last, reminder_time=reminder))
        for day in checks:
            db.add(Checkin(plan_id=uid, local_date=day))
        db.commit()
    return desired


@router.post("/me/offline")
def upload(payload: Upload, user: User = Depends(get_current_user),
           db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    if user.id != payload.profile:
        raise AppError(403, "WRONG_PROFILE", "生活档案已切换，请重新确认")
    # Serialize compare-and-write with ordinary web edits, including first inserts.
    db.execute(update(User).where(User.id == user.id).values(id=User.id))
    item = payload.item
    if isinstance(item, Routine):
        return {"revision": save_plan(db, user, item, payload.base, clock)}
    if db.get(RecycledJournal, (user.id, item.day)):
        raise AppError(409, "PHONE_CONFLICT", "日记已移入回收站，请先核对")
    entry = db.scalar(select(JournalEntry).where(JournalEntry.user_id == user.id,
                                                JournalEntry.local_date == item.day))
    current = None
    if entry:
        current = revision(dict(sleep_minutes=entry.sleep_minutes, activity_minutes=entry.activity_minutes,
                                mood=entry.mood, symptom_tags=json.loads(entry.symptom_tags_json), note=entry.note))
    desired = revision(item.entry.model_dump())
    if needs_write(current, desired, payload.base):
        upsert_user_journal(db, user, item.day, item.entry, clock)
    return {"revision": desired}


@router.get("/me/desktop-items")
def desktop_items(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Only this profile's saved lifestyle data. No credentials, drafts or social data."""
    items = []
    for row in db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id)
                          .order_by(JournalEntry.local_date)):
        items.append(dict(type="journal", day=row.local_date, entry=dict(
            sleep_minutes=row.sleep_minutes, activity_minutes=row.activity_minutes,
            mood=row.mood, symptom_tags=json.loads(row.symptom_tags_json), note=row.note)))
    for plan in db.scalars(select(Plan).where(Plan.owner_id == user.id, Plan.is_demo.is_(False))
                           .order_by(Plan.id)):
        versions = db.scalars(select(PlanVersion).where(PlanVersion.plan_id == plan.id)
                              .order_by(PlanVersion.effective_from)).all()
        if not versions:
            continue
        latest = versions[-1]
        checks = db.scalars(select(Checkin.local_date).where(
            Checkin.plan_id == plan.id, Checkin.completed.is_(True)).order_by(Checkin.local_date)).all()
        items.append(dict(type="plan", id=plan.id, title=plan.title, template_key=plan.template_key,
                          reminder_enabled=plan.reminder_enabled, reminder_time=plan.reminder_time,
                          active=plan.active, weekdays=[d+1 for d in range(7) if latest.weekday_mask & (1<<d)],
                          history=[dict(since=v.effective_from, mask=v.weekday_mask if v.active else 0)
                                   for v in versions], checks=checks))
    return {"profile": user.id, "items": items}


class SyncJournal(Journal):
    trash: bool = False


class Replica(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: str
    known: list[UUID] = Field(default_factory=list, max_length=10000)
    after: str = Field(default="", max_length=64)
    item: SyncJournal | Routine | None = None
    base: str | None = None


def journal_row(day, entry, discarded):
    if entry:
        data = dict(sleep_minutes=entry.sleep_minutes, activity_minutes=entry.activity_minutes,
                    mood=entry.mood, symptom_tags=json.loads(entry.symptom_tags_json), note=entry.note)
    elif discarded:
        data = json.loads(discarded.content)
    else:
        return None
    item = dict(type="journal", day=day.isoformat(), entry=data, trash=not bool(entry))
    return dict(item=item, revision=revision(item))


def page(db, user, payload):
    # Keyset pagination. A missing row is never interpreted as a deletion.
    ids = {}
    for model in (JournalEntry, RecycledJournal):
        for day in db.scalars(select(model.local_date).where(model.user_id == user.id)):
            ids["journal:" + day.isoformat()] = day
    plans = db.scalars(select(Plan).where(Plan.owner_id == user.id, Plan.is_demo.is_(False))).all()
    for plan in plans:
        ids["plan:" + plan.id] = plan
    aliases = {}
    for local in payload.known:
        legacy = uuid5(NAMESPACE_URL, f"heartlife:phone:{user.id}:{local}").hex
        if "plan:" + legacy in ids and "plan:" + local.hex not in ids:
            aliases[local.hex] = legacy
    keys = sorted(k for k in ids if k > payload.after)
    rows = []
    for key in keys[:24]:
        obj = ids[key]
        if isinstance(obj, date):
            entry = db.scalar(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.local_date == obj))
            row = journal_row(obj, entry, db.get(RecycledJournal, (user.id, obj)))
            if row:
                rows.append(row)
            continue
        versions = db.scalars(select(PlanVersion).where(PlanVersion.plan_id == obj.id)
                              .order_by(PlanVersion.effective_from)).all()
        if not versions:
            continue
        done = db.scalars(select(Checkin).where(Checkin.plan_id == obj.id)).all()
        last = versions[-1]
        item = dict(type="plan", id=obj.id, **{k: getattr(obj, k) for k in PLAN_FIELDS},
                    weekdays=[d+1 for d in range(7) if last.weekday_mask & (1 << d)],
                    history=[dict(since=v.effective_from, mask=v.weekday_mask if v.active else 0) for v in versions],
                    checks=sorted(c.local_date for c in done if c.completed))
        if last.start_date != versions[0].effective_from:
            item["start_date"] = last.start_date
        if last.end_date:
            item["end_date"] = last.end_date
        rows.append(dict(item=item, revision=plan_revision(obj, versions, done)))
    return dict(profile=user.id, items=rows, aliases=aliases, next=keys[23] if len(keys)>24 else None)


@router.post("/me/replica")
def replica(payload: Replica, user: User = Depends(get_current_user),
            db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    if user.id != payload.profile:
        raise AppError(403, "WRONG_PROFILE", "生活档案已切换，请重新确认")
    item = payload.item
    if item is None:
        return page(db, user, payload)
    db.execute(update(User).where(User.id == user.id).values(id=User.id))
    if isinstance(item, Routine):
        return dict(revision=save_plan(db, user, item, payload.base, clock, replica=True))
    entry = db.scalar(select(JournalEntry).where(JournalEntry.user_id == user.id, JournalEntry.local_date == item.day))
    discarded = db.get(RecycledJournal, (user.id, item.day))
    current = journal_row(item.day, entry, discarded)
    desired = revision(item.model_dump(mode="json"))
    if needs_write(current and current["revision"], desired, payload.base):
        if item.trash:
            if item.day > user_local_date(clock, user.timezone):
                raise AppError(422, "INVALID_DATE", "请核对日期")
            if entry:
                db.delete(entry)
            db.merge(RecycledJournal(user_id=user.id, local_date=item.day, content=item.entry.model_dump_json()))
            db.commit()
        else:
            upsert_user_journal(db, user, item.day, item.entry, clock)
    return dict(revision=desired)
