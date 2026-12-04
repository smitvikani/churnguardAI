import re
from pathlib import Path
import psycopg

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from database import get_db
from security import (
    hash_password,
    verify_password,
    generate_csrf_token,
    validate_csrf_token,
    get_current_user,
)

router = APIRouter(tags=["Authentication"])

BASE_DIR = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str


class LoginRequest(BaseModel):
    username: str
    password: str


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if get_current_user(request):
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"csrf_token": generate_csrf_token(request)},
    )


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if get_current_user(request):
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"csrf_token": generate_csrf_token(request)},
    )


@router.post("/api/register")
def register(payload: RegisterRequest, request: Request):
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    username = payload.username.strip()
    email = payload.email.strip().lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=400, detail="Invalid email address")

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    password_hash = hash_password(payload.password)

    try:
        with get_db() as db:
            db.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, password_hash),
            )
    except psycopg.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Username or email is already registered",
        )

    return {
        "success": True,
        "message": "Account created successfully",
        "redirect": "/login",
    }


@router.post("/api/login")
def login(payload: LoginRequest, request: Request):
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    username = payload.username.strip()

    with get_db() as db:
        user = db.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,),
        ).fetchone()

    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid analyst credentials")

    request.session.clear()
    request.session["user_id"] = user["id"]
    request.session["username"] = user["username"]
    generate_csrf_token(request)

    return {
        "success": True,
        "message": "Authentication verified",
        "redirect": "/dashboard",
    }


@router.post("/api/logout")
def logout(request: Request):
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    request.session.clear()
    return {
        "success": True,
        "message": "Session terminated",
        "redirect": "/login",
    }