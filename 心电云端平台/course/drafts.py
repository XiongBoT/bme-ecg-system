"""Local workbench only. No plaintext fallback on platforms without Windows DPAPI."""
from datetime import date
import hashlib
import json
import os
import tempfile
from pathlib import Path

from fastapi import HTTPException


def add_drafts(app, router, owner):
    from . import ai_setup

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
