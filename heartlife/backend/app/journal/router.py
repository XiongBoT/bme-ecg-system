from __future__ import annotations

from datetime import date
from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.deps import get_clock, get_current_user, get_db
from app.db.models import RecycledJournal, User
from app.journal.schemas import JournalUpsertRequest
from app.journal.service import (
    delete_user_journal,
    guard_journal,
    get_user_journal_by_date,
    list_user_journals,
    restore_journal,
    upsert_user_journal,
)

router = APIRouter(tags=["journal"])


@router.get("/me/journal-bin")
def journal_bin(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    days = db.scalars(select(RecycledJournal.local_date).where(RecycledJournal.user_id == current_user.id)
                      .order_by(RecycledJournal.local_date.desc())).all()
    return {"days": days}


@router.post("/me/journals/{local_date}/restore")
def restore(local_date: date, current_user: User = Depends(get_current_user),
            db: Session = Depends(get_db), clock: Clock = Depends(get_clock)):
    return restore_journal(db, current_user, local_date, clock)


@router.get("/me/journals")
def api_list_my_journals(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    items = list_user_journals(db, current_user, from_date=from_date, to_date=to_date)
    return {"items": items}


@router.get("/me/journals/{local_date}")
def api_get_my_journal(
    local_date: date,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return get_user_journal_by_date(db, current_user, local_date)


@router.put("/me/journals/{local_date}")
def api_put_my_journal(
    local_date: date,
    payload: JournalUpsertRequest,
    if_match: str | None = Header(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> dict:
    guard_journal(db, current_user, local_date, if_match)
    return upsert_user_journal(db, current_user, local_date, payload, clock)


@router.delete("/me/journals/{local_date}")
def api_delete_my_journal(
    local_date: date,
    if_match: str | None = Header(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    guard_journal(db, current_user, local_date, if_match)
    delete_user_journal(db, current_user, local_date)
    return {"status": "deleted", "local_date": local_date.isoformat()}
