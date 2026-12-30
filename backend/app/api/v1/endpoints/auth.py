from __future__ import annotations

import html
import logging
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_token_and_user,
    get_current_user,
    get_db,
    get_verified_user,
)
from app.core.config import settings
from app.core.security import (
    ensure_utc,
    generate_access_token,
    generate_email_verification_token,
    hash_password,
    hash_token,
    to_utc_iso,
    utc_now,
    verify_password,
)
from app.models.email_verification import EmailVerificationToken
from app.models.token import PersonalAccessToken
from app.models.user import User
from app.schemas.auth import (
    AuthConfigResponse,
    GoogleLoginRequest,
    LoginRequest,
    LoginResponse,
    LoginUserOut,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    RegisterUserOut,
    ResendVerificationRequest,
    UpdateProfileRequest,
    UserProfileOut,
    VerifyEmailRequest,
)
from app.services.mail_service import send_verification_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])


async def _issue_access_token(db: AsyncSession, user: User, device_name: str) -> str:
    raw_token, token_hash = generate_access_token()
    now = utc_now()
    db.add(
        PersonalAccessToken(
            user_id=user.id,
            device_name=device_name[:255] or "App",
            token_hash=token_hash,
            last_used_at=now,
        )
    )
    user.last_login_at = now
    await db.commit()
    return raw_token


async def _create_and_send_verification(db: AsyncSession, user: User) -> None:
    raw_token, token_hash, expires_at = generate_email_verification_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    await db.commit()
    await send_verification_email(user.email, user.name, raw_token)


async def _verify_token_in_db(db: AsyncSession, raw_token: str) -> User:
    token_hash = hash_token(raw_token.strip())
    stmt = (
        select(EmailVerificationToken, User)
        .join(User, User.id == EmailVerificationToken.user_id)
        .where(EmailVerificationToken.token_hash == token_hash)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Jeton de vérification invalide.",
        )
    verif, user = row
    now = utc_now()
    if verif.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce jeton de vérification a déjà été utilisé.",
        )
    expires_at = ensure_utc(verif.expires_at)
    if expires_at is None or expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ce jeton de vérification a expiré.",
        )
    verif.used_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now
    await db.commit()
    return user


def _build_login_response(token: str, user: User) -> LoginResponse:
    return LoginResponse(
        token=token,
        user=LoginUserOut(
            id=user.id,
            name=user.name,
            email=user.email,
            default_car_capacity=user.default_car_capacity,
            email_verified=user.email_verified_at is not None,
        ),
    )


def _mask_api_key(key: str | None) -> str | None:
    if not key:
        return None
    cleaned = key.strip()
    if not cleaned:
        return None
    if len(cleaned) >= 10:
        return f"{cleaned[:4]}••••{cleaned[-4:]}"
    return "••••"


def _build_profile(user: User) -> UserProfileOut:
    return UserProfileOut(
        id=user.id,
        name=user.name,
        email=user.email,
        default_car_capacity=user.default_car_capacity,
        email_verified=user.email_verified_at is not None,
        google_linked=bool(user.google_id),
        llm_provider=user.llm_provider or "ollama",
        llm_model=user.llm_model,
        llm_base_url=user.llm_base_url,
        has_llm_api_key=bool(user.llm_api_key),
        llm_api_key_hint=_mask_api_key(user.llm_api_key),
        created_at=to_utc_iso(user.created_at) or "",
    )


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> RegisterResponse:
    email = payload.email.strip().lower()
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un compte existe déjà avec cette adresse e-mail.",
        )

    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        default_car_capacity=payload.default_car_capacity,
        email_verified_at=None,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    await _create_and_send_verification(db, user)

    return RegisterResponse(
        message="Compte créé. Veuillez valider votre adresse e-mail grâce au courriel envoyé.",
        user=RegisterUserOut(
            id=user.id,
            name=user.name,
            email=user.email,
            email_verified=False,
        ),
    )


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email_post(payload: VerifyEmailRequest, db: AsyncSession = Depends(get_db)) -> MessageResponse:
    await _verify_token_in_db(db, payload.token)
    return MessageResponse(message="Adresse e-mail validée avec succès.")


@router.get("/verify-email", response_class=HTMLResponse)
async def verify_email_get(token: str = Query(..., min_length=1), db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        user = await _verify_token_in_db(db, token)
        title = "Adresse e-mail validée"
        body = (
            f"<p>Merci {html.escape(user.name)}, votre adresse <strong>{html.escape(user.email)}</strong> "
            f"est maintenant confirmée.</p>"
            f'<p><a href="{html.escape(settings.FRONTEND_URL)}">Ouvrir TripMaker</a></p>'
        )
        code = 200
    except HTTPException as exc:
        title = "Validation impossible"
        body = f"<p>{html.escape(str(exc.detail))}</p>"
        code = exc.status_code

    page = (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
        f"<title>{title} — TripMaker</title>"
        "<style>body{font-family:system-ui,-apple-system,sans-serif;max-width:520px;"
        "margin:80px auto;padding:24px;background:#f8fafc;color:#0f172a;text-align:center}"
        ".card{background:#fff;border-radius:12px;padding:32px;box-shadow:0 4px 20px rgba(0,0,0,.06)}"
        "a{display:inline-block;margin-top:16px;padding:10px 20px;background:#0f766e;"
        "color:#fff;text-decoration:none;border-radius:8px}</style></head>"
        f"<body><div class='card'><h1>{title}</h1>{body}</div></body></html>"
    )
    return HTMLResponse(content=page, status_code=code)


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    payload: ResendVerificationRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    email = payload.email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is not None and user.email_verified_at is None:
        await _create_and_send_verification(db, user)
    return MessageResponse(
        message="Si un compte non vérifié correspond à cette adresse, un nouveau courriel vient d'être envoyé."
    )


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    email = payload.email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants incorrects.",
        )
    raw_token = await _issue_access_token(db, user, payload.device_name)
    return _build_login_response(raw_token, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    pair: tuple[PersonalAccessToken, User] = Depends(get_current_token_and_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    pat, _ = pair
    await db.delete(pat)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserProfileOut)
async def get_me(user: User = Depends(get_current_user)) -> UserProfileOut:
    return _build_profile(user)


@router.patch("/me", response_model=UserProfileOut)
async def update_me(
    payload: UpdateProfileRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.default_car_capacity is not None:
        user.default_car_capacity = payload.default_car_capacity
    if payload.llm_provider is not None:
        user.llm_provider = payload.llm_provider
    if payload.llm_model is not None:
        user.llm_model = payload.llm_model.strip() or None
    if payload.llm_base_url is not None:
        base_url = payload.llm_base_url.strip()
        if base_url and not (base_url.startswith("https://") or base_url.startswith("http://")):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="L'URL de base de l'IA doit commencer par http:// ou https://.",
            )
        user.llm_base_url = base_url.rstrip("/") if base_url else None
    if payload.llm_api_key is not None:
        api_key = payload.llm_api_key.strip()
        user.llm_api_key = api_key or None
    await db.commit()
    await db.refresh(user)
    return _build_profile(user)


@router.get("/config", response_model=AuthConfigResponse)
async def auth_config() -> AuthConfigResponse:
    enabled = bool(settings.GOOGLE_CLIENT_ID)
    return AuthConfigResponse(
        google_enabled=enabled,
        google_client_id=settings.GOOGLE_CLIENT_ID if enabled else None,
    )


async def _find_or_create_google_user(
    db: AsyncSession,
    google_sub: str,
    email: str,
    name: str,
) -> User:
    email = email.strip().lower()
    user = (await db.execute(select(User).where(User.google_id == google_sub))).scalar_one_or_none()
    if user is None:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is not None:
            user.google_id = google_sub
            if user.email_verified_at is None:
                user.email_verified_at = utc_now()
            await db.commit()
            await db.refresh(user)
        else:
            user = User(
                name=(name.strip() or email.split("@")[0])[:100],
                email=email,
                google_id=google_sub,
                password_hash=None,
                email_verified_at=utc_now(),
                default_car_capacity=5,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
    elif user.email_verified_at is None:
        user.email_verified_at = utc_now()
        await db.commit()
        await db.refresh(user)
    return user


@router.post("/google", response_model=LoginResponse)
async def google_login(payload: GoogleLoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La connexion Google n'est pas configurée sur ce serveur.",
        )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": payload.id_token},
            )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Impossible de joindre Google OAuth : {exc}",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton Google invalide.",
        )

    info = resp.json()
    if info.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Audience Google non reconnue.",
        )
    email_verified = str(info.get("email_verified", "")).lower() == "true" or info.get("email_verified") is True
    if not email_verified or not info.get("email") or not info.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Compte Google non vérifié ou incomplet.",
        )

    user = await _find_or_create_google_user(
        db=db,
        google_sub=str(info["sub"]),
        email=str(info["email"]),
        name=str(info.get("name") or info["email"].split("@")[0]),
    )
    raw_token = await _issue_access_token(db, user, payload.device_name)
    return _build_login_response(raw_token, user)


@router.get("/google/start")
async def google_oauth_start(redirect_mode: str = Query(default="web")) -> RedirectResponse:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le flux OAuth Google n'est pas configuré sur ce serveur.",
        )
    callback_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/v1/auth/google/callback"
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": callback_url,
        "response_type": "code",
        "scope": "openid email profile",
        "state": redirect_mode,
        "prompt": "select_account",
    }
    return RedirectResponse(url=f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}")


@router.get("/google/callback")
async def google_oauth_callback(
    code: str = Query(...),
    state: str = Query(default="web"),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Le flux OAuth Google n'est pas configuré sur ce serveur.",
        )
    callback_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/v1/auth/google/callback"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": callback_url,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            tokens = token_resp.json()
            userinfo_resp = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
            userinfo_resp.raise_for_status()
            info = userinfo_resp.json()
    except Exception as exc:
        logger.warning("Google OAuth callback failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Échec de l'échange OAuth Google.",
        ) from exc

    if not info.get("sub") or not info.get("email"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Profil Google incomplet.")

    user = await _find_or_create_google_user(
        db=db,
        google_sub=str(info["sub"]),
        email=str(info["email"]),
        name=str(info.get("name") or info["email"].split("@")[0]),
    )
    raw_token = await _issue_access_token(db, user, "Google OAuth")
    if state == "mobile":
        return RedirectResponse(url=f"tripmaker://auth?token={raw_token}")
    return RedirectResponse(url=f"{settings.FRONTEND_URL.rstrip('/')}/#/auth/callback?token={raw_token}")
