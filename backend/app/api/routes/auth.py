"""Registration, login, logout, CSRF token and password reset.

Typical browser flow::

    GET  /api/auth/csrf            -> sets lms_csrf, returns its value
    POST /api/auth/login           (X-CSRF-Token header) -> sets lms_session
    ...  authenticated requests    (cookie sent automatically)
    POST /api/auth/logout          -> session deleted, cookies cleared
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Request, Response, status

from app.api.cookies import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    clear_session_cookie,
    set_csrf_cookie,
    set_session_cookie,
)
from app.api.deps import DbSession, LimitersDep, MailerDep, SettingsDep, client_ip
from app.api.responses import error_responses
from app.core import messages
from app.core.config import Settings
from app.core.email import deliver
from app.core.errors import AuthenticationError, TooManyRequestsError
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import generate_token
from app.models.user import User
from app.schemas.auth import (
    CsrfTokenResponse,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
)
from app.schemas.user import UserPrivate
from app.services import auth, notifications, sessions, users

router = APIRouter(prefix="/auth", tags=["auth"])


async def _start_session(
    request: Request, response: Response, db: DbSession, user: User, settings: Settings
) -> None:
    """Log ``user`` in on this browser and rotate the CSRF token."""
    new = await sessions.create(
        db,
        user,
        settings,
        user_agent=request.headers.get("user-agent"),
        ip_address=client_ip(request),
    )
    set_session_cookie(response, new.token, new.session.expires_at, settings)
    # A fresh CSRF token per login defeats "login CSRF" token fixation.
    set_csrf_cookie(response, generate_token(), settings)


def _check_rate(limiter: SlidingWindowLimiter, keys: tuple[str, ...], message: str) -> None:
    if (wait := limiter.retry_after(*keys)) is not None:
        raise TooManyRequestsError(message, headers={"Retry-After": str(wait)})


@router.get("/csrf", summary="Obtain the CSRF token")
async def csrf_token(
    request: Request, response: Response, settings: SettingsDep
) -> CsrfTokenResponse:
    """Return the current CSRF token, creating the cookie if needed.

    The front end calls this once at start-up, then sends the value in the
    ``X-CSRF-Token`` header of every POST, PUT, PATCH and DELETE.
    """
    token = request.cookies.get(CSRF_COOKIE) or generate_token()
    set_csrf_cookie(response, token, settings)
    return CsrfTokenResponse(csrf_token=token)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Create an account and log in",
    responses=error_responses(403, 409, 422),
)
async def register(
    data: RegisterRequest,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: DbSession,
    settings: SettingsDep,
    mailer: MailerDep,
) -> UserPrivate:
    user = await users.create_user(
        db, email=data.email, password=data.password, display_name=data.display_name
    )
    await _start_session(request, response, db, user, settings)
    background.add_task(deliver, mailer, notifications.welcome_email(user, settings))
    return UserPrivate.model_validate(user)


@router.post("/login", summary="Log in", responses=error_responses(401, 403, 422, 429))
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> UserPrivate:
    email = data.email.strip().lower()
    keys = (f"email:{email}", f"ip:{client_ip(request)}")
    _check_rate(limiters.login, keys, messages.TOO_MANY_LOGIN_ATTEMPTS)

    user = await auth.authenticate(db, email, data.password)
    if user is None:
        limiters.login.record(*keys)
        raise AuthenticationError(messages.INVALID_CREDENTIALS, code="invalid_credentials")

    limiters.login.reset(keys[0])  # the account is fine; the IP counter stays
    await _start_session(request, response, db, user, settings)
    return UserPrivate.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Log out")
async def logout(
    request: Request, response: Response, db: DbSession, settings: SettingsDep
) -> None:
    """Delete the server-side session. Succeeds even if already logged out."""
    if token := request.cookies.get(SESSION_COOKIE):
        await sessions.revoke(db, token)
    clear_session_cookie(response, settings)
    set_csrf_cookie(response, generate_token(), settings)


@router.post(
    "/password-reset",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password-reset e-mail",
    responses=error_responses(403, 422, 429),
)
async def request_password_reset(
    data: PasswordResetRequest,
    request: Request,
    background: BackgroundTasks,
    db: DbSession,
    settings: SettingsDep,
    mailer: MailerDep,
    limiters: LimitersDep,
) -> MessageResponse:
    """Always answers the same message, whether the account exists or not."""
    email = data.email.strip().lower()
    keys = (f"email:{email}", f"ip:{client_ip(request)}")
    _check_rate(limiters.password_reset, keys, messages.TOO_MANY_REQUESTS)
    limiters.password_reset.record(*keys)

    if reset := await auth.request_password_reset(db, email, settings):
        email_message = notifications.password_reset_email(reset.user, reset.token, settings)
        background.add_task(deliver, mailer, email_message)
    return MessageResponse(detail=messages.PASSWORD_RESET_REQUESTED)


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Choose a new password with a reset token",
    responses=error_responses(400, 403, 422),
)
async def confirm_password_reset(data: PasswordResetConfirm, db: DbSession) -> None:
    await auth.complete_password_reset(db, data.token, data.new_password)
