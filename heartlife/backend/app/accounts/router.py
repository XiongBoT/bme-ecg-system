from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts.schemas import LoginRequest, RegisterRequest, UpdateProfileRequest
from app.accounts.service import (
    authenticate_and_create_session,
    issue_session,
    register_user,
    revoke_all_user_sessions,
    serialize_me,
    serialize_public_profile,
    update_user_profile,
)
from app.core.clock import Clock
from app.core.config import Settings
from app.core.deps import get_clock, get_current_auth, get_db, get_rate_limiter, get_settings
from app.core.errors import AppError
from app.core.security import LoginRateLimiter
from app.db.models import User, UserSession

router = APIRouter(tags=["accounts"])


def _set_auth_cookies(response: Response, settings: Settings, raw_session: str, csrf_token: str) -> None:
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path=settings.cookie_path,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path=settings.cookie_path,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path=settings.cookie_path)
    response.delete_cookie(key=settings.csrf_cookie_name, path=settings.cookie_path)


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def api_register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> dict:
    user = register_user(db, payload, clock)
    return {"user": serialize_me(user)}


@router.post("/auth/login")
def api_login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
    rate_limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> dict:
    client_ip = request.client.host if request.client else "127.0.0.1"
    user, raw_session, csrf_token = authenticate_and_create_session(
        db,
        payload,
        client_ip=client_ip,
        settings=settings,
        clock=clock,
        rate_limiter=rate_limiter,
    )
    _set_auth_cookies(response, settings, raw_session, csrf_token)
    return {"user": serialize_me(user), "csrf_token": csrf_token}


@router.post("/auth/workbench")
def enter_workbench(payload: dict, request: Request, response: Response,
                    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
                    clock: Clock = Depends(get_clock)) -> dict:
    from app.ecg.client import EcgClient
    from app.ecg.service import bind
    from app.db.models import EcgLink
    from app.core.security import hash_token, hash_password, generate_token

    upstream = EcgClient(settings)
    info = upstream.workbench_session(ticket=payload.get('ticket'))
    if settings.app_env != 'course' and info.get('code'):
        raise AppError(403, 'LOGIN_UNAVAILABLE', '快捷登录不能修改原有关联')
    uid = info['profile']
    # This reserved account namespace cannot be registered with a password.
    name = '@workbench-' + uid
    user = db.get(User, uid)
    if info.get('existing'):
        current = db.get(EcgLink, uid)
        if (not current or current.operation_id != info['operation'] or current.state != 'active'
                or not user or user.status != 'active' or user.roles != 'member'):
            raise AppError(403, 'LOGIN_UNAVAILABLE', '请使用原心伴账号登录')
    elif user is None:
        user = User(id=uid, account=name, password_hash=hash_password(generate_token(32)),
                    nickname=info['nickname'][:32], timezone='Asia/Shanghai', roles='member',
                    status='active', created_at=clock.now(), updated_at=clock.now())
        db.add(user)
        db.commit()
    if (not info.get('existing') and user.account != name) or user.status != 'active':
        raise AppError(403, 'ACCOUNT_DISABLED', '当前账号不可用')
    if info['code']:
        previous = db.get(EcgLink, uid)
        if previous:
            db.delete(previous)
            db.commit()
        bind(db, uid, info['code'], settings, clock, upstream)
    elif not info.get('profile_only') and not db.get(EcgLink, uid):
        raise AppError(409, 'MISSING_LINK', '请先在工作台解除旧授权')
    user, raw, csrf = issue_session(db, user, settings, clock, workbench=True)
    sessions = request.app.state.workbench_leases
    now = clock.now().timestamp()
    for key in [k for k, entry in list(sessions.items()) if entry[0] <= now]:
        sessions.pop(key, None)
    sessions[hash_token(raw)] = (now + settings.session_ttl_hours * 3600, info['lease'])
    _set_auth_cookies(response, settings, raw, csrf)
    return {'user': serialize_me(user), 'csrf_token': csrf}


@router.post("/auth/logout")
def api_logout(
    response: Response,
    auth: tuple[UserSession, User] = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
) -> dict:
    sess, _ = auth
    sess.revoked_at = clock.now()
    db.commit()
    _clear_auth_cookies(response, settings)
    return {"status": "logged_out"}


@router.get("/me")
def api_get_me(auth: tuple[UserSession, User] = Depends(get_current_auth)) -> dict:
    sess, user = auth
    return {**serialize_me(user), "csrf_token": sess.csrf_token}


@router.patch("/me")
def api_patch_me(
    payload: UpdateProfileRequest,
    auth: tuple[UserSession, User] = Depends(get_current_auth),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> dict:
    sess, user = auth
    updated = update_user_profile(db, user, payload, clock)
    return {**serialize_me(updated), "csrf_token": sess.csrf_token}


@router.post("/me/revoke-sessions")
def api_revoke_sessions(
    response: Response,
    auth: tuple[UserSession, User] = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
) -> dict:
    _, user = auth
    revoked = revoke_all_user_sessions(db, user.id, clock)
    _clear_auth_cookies(response, settings)
    return {"revoked": revoked}


@router.get("/users/{user_id}")
def api_public_user_profile(
    user_id: str,
    db: Session = Depends(get_db),
) -> dict:
    user = db.scalar(select(User).where(User.id == user_id, User.status == "active"))
    if user is None:
        raise AppError(404, "NOT_FOUND", "用户不存在")
    return serialize_public_profile(db, user)
