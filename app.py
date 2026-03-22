import json
import re
import time
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs
from uuid import UUID, uuid4

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from itsdangerous import BadSignature, Signer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError, field_validator


app = FastAPI(title="KR-2 FastAPI App")

SECRET_KEY = "kr2-super-secret-key"
SESSION_COOKIE_NAME = "session_token"
SESSION_TTL_SECONDS = 300
SESSION_RENEW_THRESHOLD_SECONDS = 180
LANGUAGE_PATTERN = re.compile(
    r"^[A-Za-z]{1,8}(?:-[A-Za-z0-9]{1,8})?"
    r"(?:\s*,\s*[A-Za-z]{1,8}(?:-[A-Za-z0-9]{1,8})?"
    r"(?:;q=(?:0(?:\.\d{1,3})?|1(?:\.0{1,3})?))?)*$"
)

signer = Signer(SECRET_KEY)


class SessionError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class UserCreate(BaseModel):
    name: str = Field(min_length=1)
    email: EmailStr
    age: int | None = Field(default=None, gt=0)
    is_subscribed: bool | None = None


class Product(BaseModel):
    product_id: int
    name: str
    category: str
    price: float


class LoginCredentials(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class ProfileResponse(BaseModel):
    user_id: str
    username: str
    email: EmailStr
    full_name: str


class CommonHeaders(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    user_agent: str = Field(alias="User-Agent", min_length=1)
    accept_language: str = Field(alias="Accept-Language", min_length=1)

    @field_validator("accept_language")
    @classmethod
    def validate_accept_language(cls, value: str) -> str:
        if not LANGUAGE_PATTERN.fullmatch(value):
            raise ValueError("Invalid Accept-Language header format")
        return value

    def as_response(self) -> dict[str, str]:
        return {
            "User-Agent": self.user_agent,
            "Accept-Language": self.accept_language,
        }


PRODUCTS = [
    Product(product_id=123, name="Smartphone", category="Electronics", price=599.99),
    Product(product_id=456, name="Phone Case", category="Accessories", price=19.99),
    Product(product_id=789, name="Iphone", category="Electronics", price=1299.99),
    Product(product_id=101, name="Headphones", category="Accessories", price=99.99),
    Product(product_id=202, name="Smartwatch", category="Electronics", price=299.99),
]

DEMO_USER = {
    "username": "user123",
    "password": "password123",
    "email": "user123@example.com",
    "full_name": "User 123",
}

ACTIVE_SESSIONS: dict[str, dict[str, str]] = {}


@app.exception_handler(SessionError)
async def handle_session_error(_: Request, exc: SessionError) -> JSONResponse:
    return JSONResponse(status_code=401, content={"message": exc.message})


def build_session_token(user_id: str, last_activity: int) -> str:
    payload = f"{user_id}.{last_activity}"
    return signer.sign(payload.encode("utf-8")).decode("utf-8")


def parse_session_token(session_token: str) -> tuple[str, int]:
    try:
        unsigned = signer.unsign(session_token).decode("utf-8")
    except BadSignature as exc:
        raise SessionError("Invalid session") from exc

    try:
        user_id, timestamp_raw = unsigned.rsplit(".", 1)
        UUID(user_id)
        last_activity = int(timestamp_raw)
    except (ValueError, TypeError) as exc:
        raise SessionError("Invalid session") from exc

    return user_id, last_activity


def set_session_cookie(response: Response, user_id: str, last_activity: int) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=build_session_token(user_id, last_activity),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=False,
        samesite="lax",
    )


def get_headers(request: Request) -> CommonHeaders:
    raw_headers = {
        "User-Agent": request.headers.get("user-agent"),
        "Accept-Language": request.headers.get("accept-language"),
    }

    missing_headers = [name for name, value in raw_headers.items() if value is None]
    if missing_headers:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required header(s): {', '.join(missing_headers)}",
        )

    try:
        return CommonHeaders.model_validate(raw_headers)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=exc.errors()[0]["msg"]) from exc


async def parse_login_payload(request: Request) -> LoginCredentials:
    content_type = request.headers.get("content-type", "")
    payload: dict[str, Any] = {}

    try:
        if "application/json" in content_type:
            payload = await request.json()
        elif "application/x-www-form-urlencoded" in content_type:
            raw_body = (await request.body()).decode("utf-8")
            payload = {key: values[-1] for key, values in parse_qs(raw_body).items()}
        else:
            raw_body = (await request.body()).decode("utf-8").strip()
            if raw_body:
                try:
                    payload = json.loads(raw_body)
                except json.JSONDecodeError:
                    payload = {key: values[-1] for key, values in parse_qs(raw_body).items()}
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Request body must be valid JSON") from exc

    try:
        return LoginCredentials.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=exc.errors()[0]["msg"]) from exc


def authenticate_session(
    session_token: str | None,
    *,
    missing_message: str,
    invalid_message: str,
    expired_message: str,
) -> tuple[dict[str, str], int | None]:
    if not session_token:
        raise SessionError(missing_message)

    user_id, last_activity = parse_session_token(session_token)
    profile = ACTIVE_SESSIONS.get(user_id)
    if profile is None:
        raise SessionError(invalid_message)

    now = int(time.time())
    if last_activity > now:
        raise SessionError(invalid_message)

    elapsed = now - last_activity
    if elapsed >= SESSION_TTL_SECONDS:
        ACTIVE_SESSIONS.pop(user_id, None)
        raise SessionError(expired_message)

    if elapsed >= SESSION_RENEW_THRESHOLD_SECONDS:
        return profile, now

    return profile, None


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "FastAPI app for KR-2 is running"}


@app.post("/create_user", response_model=UserCreate)
def create_user(user: UserCreate) -> UserCreate:
    return user


@app.get("/products/search", response_model=list[Product])
def search_products(
    keyword: str,
    category: str | None = None,
    limit: int = 10,
) -> list[Product]:
    if limit <= 0:
        raise HTTPException(status_code=400, detail="limit must be greater than 0")

    normalized_keyword = keyword.casefold()
    normalized_category = category.casefold() if category else None

    matched_products = [
        product
        for product in PRODUCTS
        if normalized_keyword in product.name.casefold()
        and (normalized_category is None or product.category.casefold() == normalized_category)
    ]
    return matched_products[:limit]


@app.get("/product/{product_id}", response_model=Product)
def get_product(product_id: int) -> Product:
    for product in PRODUCTS:
        if product.product_id == product_id:
            return product
    raise HTTPException(status_code=404, detail="Product not found")


@app.post("/login")
async def login(request: Request, response: Response) -> dict[str, str]:
    credentials = await parse_login_payload(request)

    if (
        credentials.username != DEMO_USER["username"]
        or credentials.password != DEMO_USER["password"]
    ):
        raise SessionError("Unauthorized")

    user_id = str(uuid4())
    ACTIVE_SESSIONS[user_id] = {
        "user_id": user_id,
        "username": DEMO_USER["username"],
        "email": DEMO_USER["email"],
        "full_name": DEMO_USER["full_name"],
    }

    set_session_cookie(response, user_id, int(time.time()))
    return {"message": "Login successful"}


@app.get("/user", response_model=ProfileResponse)
def get_user(
    response: Response,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> ProfileResponse:
    profile, renewed_at = authenticate_session(
        session_token,
        missing_message="Unauthorized",
        invalid_message="Unauthorized",
        expired_message="Unauthorized",
    )
    if renewed_at is not None:
        set_session_cookie(response, profile["user_id"], renewed_at)
    return ProfileResponse(**profile)


@app.get("/profile", response_model=ProfileResponse)
def get_profile(
    response: Response,
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> ProfileResponse:
    profile, renewed_at = authenticate_session(
        session_token,
        missing_message="Session expired",
        invalid_message="Invalid session",
        expired_message="Session expired",
    )
    if renewed_at is not None:
        set_session_cookie(response, profile["user_id"], renewed_at)
    return ProfileResponse(**profile)


@app.get("/headers")
def read_headers(headers: CommonHeaders = Depends(get_headers)) -> dict[str, str]:
    return headers.as_response()


@app.get("/info")
def read_info(response: Response, headers: CommonHeaders = Depends(get_headers)) -> dict[str, Any]:
    response.headers["X-Server-Time"] = datetime.now().isoformat(timespec="seconds")
    return {
        "message": "Добро пожаловать! Ваши заголовки успешно обработаны.",
        "headers": headers.as_response(),
    }
