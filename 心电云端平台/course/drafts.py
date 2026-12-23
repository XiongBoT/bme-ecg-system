"""Private draft and transfer state for the local Windows workbench."""
from base64 import b64decode, b64encode
from contextlib import closing
from datetime import date
import hashlib
import json
import os
import tempfile
from pathlib import Path

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field


class ReceiptUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    owner: str
    version: str | None
    receipts: dict[str, dict] = Field(max_length=20000)


def add_drafts(app, router, owner, connect):
    from . import ai_setup

    # The launcher obtains a new loopback port on each start. Browser storage
    # on the former origin is unreachable. Keep the checkpoint with this user,
    # sealed by Windows because an unconfirmed edit may contain a private note.
    def receipt_slot(request, scope):
        if request.url.scheme != 'http' or request.url.hostname not in ('127.0.0.1', 'localhost'):
            raise HTTPException(403, '仅限本机工作台')
        if len(scope) != 64 or any(c not in '0123456789abcdef' for c in scope):
            raise HTTPException(422, '同步标识无效')
        return 'desktop-sync:' + hashlib.sha256(f'{owner()}:{scope}'.encode()).hexdigest()

    def checkpoint(db, name):
        row = db.execute('SELECT value FROM settings WHERE name=?', (name,)).fetchone()
        if row is None:
            return None, None
        return hashlib.sha256(row[0].encode()).hexdigest(), row[0]

    @router.get('/desktop-receipts/{scope}')
    def read_receipts(scope: str, request: Request):
        name = receipt_slot(request, scope)
        with closing(connect()) as db:
            version, value = checkpoint(db, name)
        if value is None:
            return {'version': None, 'receipts': {}}
        try:
            data = json.loads(ai_setup.protect(b64decode(value, validate=True), decrypt=True))
            if data['slot'] != name or not isinstance(data['receipts'], dict):
                raise ValueError
        except (OSError, AttributeError, KeyError, TypeError, ValueError):
            raise HTTPException(503, '无法读取加密的同步进度')
        return {'version': version, 'receipts': data['receipts']}

    @router.post('/desktop-receipts/{scope}')
    def save_receipts(scope: str, request: Request, payload: ReceiptUpdate):
        name = receipt_slot(request, scope)
        if payload.owner != owner():
            raise HTTPException(403, '账号已切换')
        raw = json.dumps({'slot': name, 'receipts': payload.receipts}, ensure_ascii=False).encode()
        if len(raw) > 8 * 1024 * 1024:
            raise HTTPException(413, '同步进度过大')
        try:
            value = b64encode(ai_setup.protect(raw)).decode('ascii')
        except (OSError, AttributeError):
            raise HTTPException(503, '无法加密保存同步进度')
        with closing(connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            version, _ = checkpoint(db, name)
            if version != payload.version:
                raise HTTPException(409, '另一个窗口已更新同步进度')
            db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)', (name, value))
        return {'version': hashlib.sha256(value.encode()).hexdigest()}

    def slot(channel, day):
        folder = getattr(app.state, 'drafts_dir', None)
        if folder is None:
            raise HTTPException(404)
        try:
            if channel not in ('desktop', 'linked') or date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            raise HTTPException(422, '草稿日期或来源无效')
        # Server identity, never a caller-supplied account or path.
        name = hashlib.sha256(f'{owner()}:{channel}:{day}'.encode()).hexdigest()
        return folder / (name + '.draft')

    @router.get('/journal-draft/{channel}/{day}')
    def read_draft(channel: str, day: str):
        path = slot(channel, day)
        try:
            data = json.loads(ai_setup.protect(path.read_bytes(), decrypt=True))
            if data['slot'] != path.stem:
                raise ValueError
            return {'draft': data['draft']}
        except FileNotFoundError:
            return {'draft': None}
        except (OSError, AttributeError, KeyError, TypeError, ValueError):
            raise HTTPException(503, '无法读取加密草稿')

    @router.post('/journal-draft/{channel}/{day}')
    def save_draft(channel: str, day: str, payload: dict):
        path = slot(channel, day)
        draft = payload.get('draft')
        if set(payload) != {'draft'} or (draft is not None and (
                not isinstance(draft, dict) or set(draft) != {'base','text'} or
                any(not isinstance(v, str) or len(v)>8192 for v in draft.values()))):
            raise HTTPException(422, '草稿无效')
        try:
            if draft is None:
                path.unlink(missing_ok=True)
            else:
                raw = json.dumps({'slot': path.stem, 'draft': draft}, ensure_ascii=False).encode()
                sealed = ai_setup.protect(raw)
                path.parent.mkdir(exist_ok=True, parents=True)
                with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                    tmp = Path(f.name)
                    try:
                        f.write(sealed)
                        f.close()
                        os.replace(tmp, path)
                    finally:
                        tmp.unlink(missing_ok=True)
        except (OSError, AttributeError):
            raise HTTPException(503, '暂时无法加密保存草稿')
        return {'ok': True}
