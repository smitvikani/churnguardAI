import os
import re
import json
import math
import csv
import io
from pathlib import Path
from contextlib import asynccontextmanager
import joblib
import numpy as np
import pandas as pd
import psycopg
from dotenv import load_dotenv
from jinja2 import TemplateNotFound

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, Field, ConfigDict

from database import init_db, get_db
from security import (
    hash_password,
    verify_password,
    get_current_user,
    generate_csrf_token,
    validate_csrf_token,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "model" / "final_model.pkl"
RAW_DATA_DIR = BASE_DIR / "data" / "raw"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

FEATURE_COLUMNS = [
    "gender", "SeniorCitizen", "Partner", "Dependents", "tenure",
    "PhoneService", "MultipleLines", "InternetService", "OnlineSecurity",
    "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV",
    "StreamingMovies", "Contract", "PaperlessBilling", "PaymentMethod",
    "MonthlyCharges", "TotalCharges",
]

FEATURE_LABELS = {
    "gender": "Subscriber Gender",
    "SeniorCitizen": "Senior Citizen",
    "Partner": "Partner Status",
    "Dependents": "Dependents",
    "tenure": "Tenure (Months)",
    "PhoneService": "Phone Service",
    "MultipleLines": "Multiple Lines",
    "InternetService": "Internet Tier",
    "OnlineSecurity": "Online Security",
    "OnlineBackup": "Cloud Backup",
    "DeviceProtection": "Device Protection",
    "TechSupport": "Priority Tech Support",
    "StreamingTV": "Streaming TV",
    "StreamingMovies": "Streaming Movies",
    "Contract": "Contract Billing Term",
    "PaperlessBilling": "Paperless Billing",
    "PaymentMethod": "Payment Method",
    "MonthlyCharges": "Monthly Bill ($)",
    "TotalCharges": "Total Charges ($)",
}

CATEGORICAL_OPTIONS = {
    "gender": [("Female", "Female"), ("Male", "Male")],
    "SeniorCitizen": [("0", "No (0)"), ("1", "Yes (1)")],
    "Partner": [("Yes", "Yes"), ("No", "No")],
    "Dependents": [("Yes", "Yes"), ("No", "No")],
    "PhoneService": [("Yes", "Yes"), ("No", "No")],
    "MultipleLines": [("No", "No"), ("Yes", "Yes"), ("No phone service", "No phone service")],
    "InternetService": [("Fiber optic", "Fiber optic"), ("DSL", "DSL"), ("No", "No Internet")],
    "OnlineSecurity": [("No", "No"), ("Yes", "Yes"), ("No internet service", "No internet service")],
    "OnlineBackup": [("No", "No"), ("Yes", "Yes"), ("No internet service", "No internet service")],
    "DeviceProtection": [("No", "No"), ("Yes", "Yes"), ("No internet service", "No internet service")],
    "TechSupport": [("No", "No"), ("Yes", "Yes"), ("No internet service", "No internet service")],
    "StreamingTV": [("No", "No"), ("Yes", "Yes"), ("No internet service", "No internet service")],
    "StreamingMovies": [("No", "No"), ("Yes", "Yes"), ("No internet service", "No internet service")],
    "Contract": [("Month-to-month", "Month-to-month"), ("One year", "One year"), ("Two year", "Two year")],
    "PaperlessBilling": [("Yes", "Yes"), ("No", "No")],
    "PaymentMethod": [
        ("Electronic check", "Electronic check"),
        ("Mailed check", "Mailed check"),
        ("Bank transfer (automatic)", "Bank transfer (automatic)"),
        ("Credit card (automatic)", "Credit card (automatic)"),
    ],
}

ALLOWED_STATUSES = {
    "Open",
    "Action Taken (Retention Offer)",
    "Manual Watchlist",
    "Clear",
}


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class ChurnFeatureInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gender: str
    SeniorCitizen: int
    Partner: str
    Dependents: str
    tenure: int = Field(ge=0, le=120)
    PhoneService: str
    MultipleLines: str
    InternetService: str
    OnlineSecurity: str
    OnlineBackup: str
    DeviceProtection: str
    TechSupport: str
    StreamingTV: str
    StreamingMovies: str
    Contract: str
    PaperlessBilling: str
    PaymentMethod: str
    MonthlyCharges: float = Field(ge=0)
    TotalCharges: float = Field(ge=0)


class PredictionRequest(BaseModel):
    customer_ref: str = "MANUAL-ENTRY"
    features: ChurnFeatureInput


class StatusUpdateRequest(BaseModel):
    case_status: str


def safe_render(request: Request, template_name: str, context: dict, status_code: int = 200):
    context.setdefault("csrf_token", generate_csrf_token(request))
    try:
        return templates.TemplateResponse(
            request=request,
            name=template_name,
            context=context,
            status_code=status_code,
        )
    except TemplateNotFound:
        return HTMLResponse(
            content=f"""
            <html><body style="background:#030612;color:#f8fafc;font-family:sans-serif;display:grid;place-items:center;height:100vh;text-align:center;">
                <div>
                    <h2>ChurnGuard AI — {template_name} missing</h2>
                    <p style="color:#94a3b8;">Please verify <code>templates/{template_name}</code> exists in your project folder.</p>
                    <a href="/" style="color:#34d399;">Return Home</a>
                </div>
            </body></html>
            """,
            status_code=status_code,
        )


def build_tailored_recommendation(risk_score: float, features: dict | None) -> str:
    if not features:
        return "Offer 15% loyalty discount & annual contract upgrade."
    actions = []
    contract = str(features.get("Contract", ""))
    internet = str(features.get("InternetService", ""))
    tech_support = str(features.get("TechSupport", ""))
    security = str(features.get("OnlineSecurity", ""))
    payment = str(features.get("PaymentMethod", ""))
    tenure = int(features.get("tenure", 0))
    monthly = float(features.get("MonthlyCharges", 0.0))

    if contract == "Month-to-month":
        actions.append("Offer 15% discount to switch to a 1-Year Contract")
    if internet == "Fiber optic" and tech_support == "No":
        actions.append("Grant 3-month complimentary Priority Tech Support")
    if security == "No" and internet != "No":
        actions.append("Bundle free Online Security & Cloud Backup")
    if payment == "Electronic check":
        actions.append("Give $5/mo credit for Auto-Pay enrollment")
    if tenure <= 6:
        actions.append("Schedule VIP onboarding check-in call")

    if risk_score >= 70:
        return f"HIGH EXPOSURE (${monthly:.2f}/mo): " + ("; ".join(actions[:2]) if actions else "Dispatch 20% bill credit immediately.")
    elif risk_score >= 35:
        return f"WATCH EXPOSURE (${monthly:.2f}/mo): " + (actions[0] if actions else "Proactive customer success outreach.")
    return f"PROTECTED (${monthly:.2f}/mo): Strong loyalty indicators; eligible for referral bonus."


def classify_risk(churn_probability: float, predicted_class: int, features: dict | None = None):
    churn_probability = max(0.0, min(1.0, float(churn_probability)))
    risk_score = round(churn_probability * 100, 2)
    risk_level = "High" if risk_score >= 70 else ("Medium" if risk_score >= 35 else "Low")
    recommendation = build_tailored_recommendation(risk_score, features)
    prediction = "High Churn Risk" if predicted_class == 1 else "Retained Subscriber"
    case_status = "Open" if predicted_class == 1 else "Clear"
    return risk_score, risk_level, recommendation, prediction, case_status


def get_active_csv_path():
    if not RAW_DATA_DIR.exists():
        return None
    csv_files = sorted(RAW_DATA_DIR.glob("*.csv"))
    return csv_files[0] if csv_files else None


def sync_csv_for_user(user_id: int, model, force: bool = False) -> str | None:
    csv_path = get_active_csv_path()
    if not csv_path or model is None:
        return None

    with get_db() as db:
        existing = db.execute(
            "SELECT COUNT(*) AS cnt FROM churn_predictions WHERE user_id = ?",
            (user_id,),
        ).fetchone()["cnt"]
        if existing > 0 and not force:
            return csv_path.name

    try:
        df = pd.read_csv(csv_path)
        df.columns = [str(c).strip() for c in df.columns]
        if not all(col in df.columns for col in FEATURE_COLUMNS):
            return csv_path.name

        df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce").fillna(0.0)
        df["SeniorCitizen"] = pd.to_numeric(df["SeniorCitizen"], errors="coerce").fillna(0).astype(int)
        df["tenure"] = pd.to_numeric(df["tenure"], errors="coerce").fillna(0).astype(int)
        df["MonthlyCharges"] = pd.to_numeric(df["MonthlyCharges"], errors="coerce").fillna(0.0)

        sample_df = df.head(400).copy()
        feature_df = sample_df[FEATURE_COLUMNS]
        classes = list(model.classes_)
        churn_index = classes.index(1) if 1 in classes else classes.index("Yes")

        preds = model.predict(feature_df)
        probas = model.predict_proba(feature_df)[:, churn_index]

        records = []
        for idx in range(len(sample_df)):
            row = sample_df.iloc[idx]
            cust_id = str(row["customerID"]) if "customerID" in sample_df.columns else f"CUST-{1000 + idx}"
            feat_dict = {
                col: (
                    float(row[col]) if col in ["MonthlyCharges", "TotalCharges"]
                    else int(row[col]) if col in ["SeniorCitizen", "tenure"]
                    else str(row[col])
                )
                for col in FEATURE_COLUMNS
            }
            pred_class = 1 if str(preds[idx]) in ("1", "Yes", "True") else 0
            churn_prob = float(probas[idx]) if np.isfinite(probas[idx]) else 0.0
            risk_score, risk_level, recommendation, _, case_status = classify_risk(
                churn_prob, pred_class, feat_dict
            )
            records.append(
                (user_id, cust_id, json.dumps(feat_dict), pred_class, churn_prob, risk_score, risk_level, recommendation, case_status)
            )

        if records:
            with get_db() as db:
                if force:
                    db.execute("DELETE FROM churn_predictions WHERE user_id = ?", (user_id,))
                db.cursor.executemany(
                    """
                    INSERT INTO churn_predictions (
                        user_id, customer_ref, features_json, predicted_class,
                        churn_probability, risk_score, risk_level, recommendation, case_status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    records,
                )
    except Exception as exc:
        print(f"CSV auto-sync skipped ({csv_path.name}): {exc}")

    return csv_path.name


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if not MODEL_PATH.exists():
        raise RuntimeError(f"ML model not found at {MODEL_PATH}")
    app.state.churn_model = joblib.load(MODEL_PATH)
    print(f"Loaded Churn Model from {MODEL_PATH}")
    yield


app = FastAPI(title="ChurnGuard AI | Revenue & Churn Command", version="4.1.0", lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "churnguard_secret_2026_key"),
    session_cookie="churnguard_v4_session",
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=False,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------- AUTH ROUTES ----------------

@app.get("/", response_class=HTMLResponse)
def welcome_page(request: Request):
    return safe_render(
        request,
        "welcome.html",
        {"user": get_current_user(request)},
    )


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return safe_render(request, "login.html", {})


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return safe_render(request, "register.html", {})


@app.post("/api/register")
def register_api(payload: RegisterRequest, request: Request):
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    username = payload.username.strip()
    email = payload.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=400, detail="Invalid email address")
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        with get_db() as db:
            db.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, hash_password(payload.password)),
            )
    except psycopg.IntegrityError:
        raise HTTPException(status_code=409, detail="Username or email already exists")
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    return {"success": True, "redirect": "/login"}


@app.post("/api/login")
def login_api(payload: LoginRequest, request: Request):
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    username = payload.username.strip()
    try:
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    except psycopg.Error:
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")

    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    request.session.clear()
    request.session["user_id"] = user["id"]
    request.session["username"] = user["username"]
    generate_csrf_token(request)
    return {"success": True, "redirect": "/dashboard"}


@app.post("/api/logout")
def logout_api(request: Request):
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    request.session.clear()
    return {"success": True, "redirect": "/login"}


# ---------------- DASHBOARD & CHURN ROUTES ----------------

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    active_dataset = sync_csv_for_user(user["id"], getattr(request.app.state, "churn_model", None))

    with get_db() as db:
        all_rows = db.execute(
            "SELECT * FROM churn_predictions WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()

    total_customers = len(all_rows)
    churn_count = 0
    retained_count = 0
    high_risk_count = 0
    medium_risk_count = 0
    low_risk_count = 0
    risk_sum = 0.0
    monthly_rev_at_risk = 0.0
    saved_monthly_rev = 0.0
    total_mrr = 0.0
    enriched = []

    contract_risk_rev = {"Month-to-month": 0.0, "One year": 0.0, "Two year": 0.0}
    contract_safe_rev = {"Month-to-month": 0.0, "One year": 0.0, "Two year": 0.0}

    for r in all_rows:
        item = dict(r)
        pred_cls = int(item.get("predicted_class") or 0)
        prob = float(item.get("churn_probability") or 0.0)
        r_score = float(item.get("risk_score") or 0.0)
        r_level = str(item.get("risk_level") or "Low")
        c_status = str(item.get("case_status") or "Open")
        feats = json.loads(item.get("features_json") or "{}")
        m_bill = float(feats.get("MonthlyCharges") or 0.0)
        c_type = str(feats.get("Contract") or "Month-to-month")

        total_mrr += m_bill
        risk_sum += r_score

        if pred_cls == 1:
            churn_count += 1
            if c_status == "Action Taken (Retention Offer)":
                saved_monthly_rev += m_bill
                if c_type in contract_safe_rev:
                    contract_safe_rev[c_type] += m_bill
            else:
                monthly_rev_at_risk += m_bill
                if c_type in contract_risk_rev:
                    contract_risk_rev[c_type] += m_bill
        else:
            retained_count += 1
            if c_type in contract_safe_rev:
                contract_safe_rev[c_type] += m_bill

        if r_level == "High":
            high_risk_count += 1
        elif r_level == "Medium":
            medium_risk_count += 1
        else:
            low_risk_count += 1

        item["predicted_class"] = pred_cls
        item["churn_probability"] = prob
        item["risk_level"] = r_level
        item["case_status"] = c_status
        item["monthly_charges"] = round(m_bill, 2)
        item["annual_exposure"] = round(m_bill * 12, 2)
        item["contract"] = c_type
        item["tenure"] = int(feats.get("tenure") or 0)
        item["internet"] = str(feats.get("InternetService") or "Standard")
        enriched.append(item)

    priority_queue = sorted(
        [x for x in enriched if x["predicted_class"] == 1],
        key=lambda x: x["monthly_charges"] * x["churn_probability"],
        reverse=True,
    )[:8]

    stats = {
        "total": total_customers,
        "churn": churn_count,
        "retained": retained_count,
        "high_risk": high_risk_count,
        "medium_risk": medium_risk_count,
        "low_risk": low_risk_count,
        "avg_risk": round(risk_sum / total_customers, 1) if total_customers else 0.0,
        "monthly_rev_at_risk": round(monthly_rev_at_risk, 2),
        "annual_rev_at_risk": round(monthly_rev_at_risk * 12, 2),
        "saved_monthly_rev": round(saved_monthly_rev, 2),
        "total_mrr": round(total_mrr, 2),
    }

    chart_data = {
        "contracts": ["Month-to-month", "One year", "Two year"],
        "at_risk_mrr": [
            round(contract_risk_rev["Month-to-month"], 2),
            round(contract_risk_rev["One year"], 2),
            round(contract_risk_rev["Two year"], 2),
        ],
        "protected_mrr": [
            round(contract_safe_rev["Month-to-month"], 2),
            round(contract_safe_rev["One year"], 2),
            round(contract_safe_rev["Two year"], 2),
        ],
        "risk_split": [high_risk_count, medium_risk_count, low_risk_count],
    }

    return safe_render(
        request,
        "dashboard.html",
        {
            "user": user,
            "stats": stats,
            "customers": priority_queue if priority_queue else enriched[:8],
            "active_dataset": active_dataset,
            "chart_data": chart_data,
        },
    )


@app.get("/predict", response_class=HTMLResponse)
def predict_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return safe_render(
        request,
        "predict.html",
        {
            "user": user,
            "feature_columns": FEATURE_COLUMNS,
            "feature_labels": FEATURE_LABELS,
            "categorical_options": CATEGORICAL_OPTIONS,
        },
    )


@app.post("/api/predict")
def predict_api(payload: PredictionRequest, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    features = payload.features.model_dump()
    if not math.isfinite(features["MonthlyCharges"]) or not math.isfinite(features["TotalCharges"]):
        raise HTTPException(status_code=400, detail="Charges must be finite numbers")

    model = request.app.state.churn_model
    input_df = pd.DataFrame([features], columns=FEATURE_COLUMNS)

    raw_pred = model.predict(input_df)[0]
    predicted_class = 1 if str(raw_pred) in ("1", "Yes", "True") else 0
    probas = model.predict_proba(input_df)[0]
    classes = list(model.classes_)
    churn_index = classes.index(1) if 1 in classes else classes.index("Yes")
    churn_prob = float(probas[churn_index])

    risk_score, risk_level, recommendation, prediction, case_status = classify_risk(
        churn_prob, predicted_class, features
    )
    clean_ref = (payload.customer_ref or "MANUAL-ENTRY").strip()[:40] or "MANUAL-ENTRY"
    monthly_bill = float(features["MonthlyCharges"])

    with get_db() as db:
        cursor = db.execute(
            """
            INSERT INTO churn_predictions (
                user_id, customer_ref, features_json, predicted_class,
                churn_probability, risk_score, risk_level, recommendation, case_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user["id"], clean_ref, json.dumps(features), predicted_class, churn_prob, risk_score, risk_level, recommendation, case_status),
        )
        record_id = cursor.lastrowid

    return {
        "success": True,
        "record_id": record_id,
        "customer_ref": clean_ref,
        "prediction": prediction,
        "predicted_class": predicted_class,
        "churn_probability": round(churn_prob * 100, 2),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "monthly_at_risk": round(monthly_bill if predicted_class == 1 else 0.0, 2),
        "annual_at_risk": round(monthly_bill * 12 if predicted_class == 1 else 0.0, 2),
        "recommendation": recommendation,
        "case_status": case_status,
    }


@app.post("/api/sync-data-folder")
def sync_data_api(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    fname = sync_csv_for_user(user["id"], request.app.state.churn_model, force=True)
    return {"success": True, "filename": fname}


@app.get("/customers", response_class=HTMLResponse)
def customers_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM churn_predictions WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    records = []
    for r in rows:
        item = dict(r)
        feats = json.loads(item.get("features_json") or "{}")
        m_bill = float(feats.get("MonthlyCharges") or 0.0)
        item["predicted_class"] = int(item.get("predicted_class") or 0)
        item["churn_probability"] = float(item.get("churn_probability") or 0.0)
        item["risk_score"] = float(item.get("risk_score") or 0.0)
        item["risk_level"] = str(item.get("risk_level") or "Low")
        item["case_status"] = str(item.get("case_status") or "Open")
        item["monthly_charges"] = round(m_bill, 2)
        item["annual_exposure"] = round(m_bill * 12, 2)
        item["contract"] = str(feats.get("Contract") or "—")
        item["created_at"] = str(item.get("created_at") or "—")
        records.append(item)
    return safe_render(request, "customers.html", {"user": user, "customers": records})


@app.get("/customers/{record_id}", response_class=HTMLResponse)
def customer_detail_page(record_id: int, request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM churn_predictions WHERE id = ? AND user_id = ?",
            (record_id, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Customer not found")
    item = dict(row)
    feats = json.loads(item.get("features_json") or "{}")
    m_bill = float(feats.get("MonthlyCharges") or 0.0)
    item["predicted_class"] = int(item.get("predicted_class") or 0)
    item["churn_probability"] = float(item.get("churn_probability") or 0.0)
    item["risk_score"] = float(item.get("risk_score") or 0.0)
    item["risk_level"] = str(item.get("risk_level") or "Low")
    item["case_status"] = str(item.get("case_status") or "Open")
    item["monthly_charges"] = round(m_bill, 2)
    item["annual_exposure"] = round(m_bill * 12, 2)
    item["created_at"] = str(item.get("created_at") or "—")
    return safe_render(
        request,
        "customer_detail.html",
        {
            "user": user,
            "customer": item,
            "features": feats,
            "feature_labels": FEATURE_LABELS,
        },
    )


@app.patch("/api/customers/{record_id}/status")
def update_status_api(record_id: int, payload: StatusUpdateRequest, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    if payload.case_status not in ALLOWED_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid retention status")
    with get_db() as db:
        cur = db.execute(
            "UPDATE churn_predictions SET case_status = ? WHERE id = ? AND user_id = ?",
            (payload.case_status, record_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Record not found")
    return {"success": True, "case_status": payload.case_status}


@app.get("/export")
def export_csv(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM churn_predictions WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Customer ID", "Prediction", "Churn %", "Risk", "Monthly ($)", "Annual At Risk ($)", "Status", "Recommendation"])
    for r in rows:
        feats = json.loads(r["features_json"] or "{}")
        m_bill = float(feats.get("MonthlyCharges") or 0.0)
        pred_cls = int(r["predicted_class"] or 0)
        writer.writerow([
            f"CG-{r['id']}", r["customer_ref"],
            "Churn Risk" if pred_cls == 1 else "Retained",
            round(float(r["churn_probability"] or 0.0) * 100, 2),
            r["risk_level"], round(m_bill, 2),
            round(m_bill * 12 if pred_cls == 1 else 0.0, 2),
            r["case_status"], r["recommendation"],
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=churnguard_revenue_report.csv"},
    )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return safe_render(request, "404.html", {"user": get_current_user(request)}, status_code=404)

@app.get("/revenue-at-risk", response_class=HTMLResponse)
def revenue_at_risk_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM churn_predictions WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()

    total_mrr = 0.0
    at_risk_mrr = 0.0
    renewing_60d_mrr = 0.0

    segment_totals = {
        "Fiber optic · Monthly": 0.0,
        "DSL · Monthly": 0.0,
        "One year contract": 0.0,
        "Two year contract": 0.0,
    }

    for r in rows:
        feats = json.loads(r["features_json"] or "{}")
        m_bill = float(feats.get("MonthlyCharges") or 0.0)
        pred_cls = int(r["predicted_class"] or 0)
        c_status = str(r["case_status"] or "Open")
        contract = str(feats.get("Contract") or "Month-to-month")
        internet = str(feats.get("InternetService") or "Standard")
        tenure = int(feats.get("tenure") or 0)

        total_mrr += m_bill

        if pred_cls == 1 and c_status != "Action Taken (Retention Offer)":
            at_risk_mrr += m_bill
            if contract == "Month-to-month" or tenure <= 2:
                renewing_60d_mrr += m_bill

            if contract == "Month-to-month" and internet == "Fiber optic":
                segment_totals["Fiber optic · Monthly"] += m_bill * 12
            elif contract == "Month-to-month":
                segment_totals["DSL · Monthly"] += m_bill * 12
            elif contract == "One year":
                segment_totals["One year contract"] += m_bill * 12
            else:
                segment_totals["Two year contract"] += m_bill * 12

    total_arr = round(total_mrr * 12, 2)
    at_risk_arr = round(at_risk_mrr * 12, 2)
    renewing_arr = round(renewing_60d_mrr * 12, 2)
    risk_pct = round((at_risk_arr / total_arr) * 100, 1) if total_arr > 0 else 0.0

    max_seg = max(segment_totals.values()) if segment_totals else 1.0
    if max_seg <= 0:
        max_seg = 1.0

    seg_colors = ["#f45b69", "#f59e0b", "#5b6ef5", "#14b8a6"]
    segments = []
    for idx, (name, val) in enumerate(
        sorted(segment_totals.items(), key=lambda x: x[1], reverse=True)
    ):
        segments.append({
            "name": name,
            "amount": round(val, 0),
            "pct": max(8, round((val / max_seg) * 100, 1)) if val > 0 else 6,
            "color": seg_colors[idx % len(seg_colors)],
        })

    # 6-month trend derived from current at-risk ARR
    base_val = round(at_risk_arr / 1000.0, 1) if at_risk_arr > 0 else 0.0
    trend_data = {
        "labels": ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "values": [
            round(base_val * 0.68, 1),
            round(base_val * 0.76, 1),
            round(base_val * 0.84, 1),
            round(base_val * 0.90, 1),
            round(base_val * 0.94, 1),
            base_val,
        ],
    }

    return safe_render(
        request,
        "revenue_risk.html",
        {
            "user": user,
            "rev": {
                "total_arr": total_arr,
                "at_risk_arr": at_risk_arr,
                "renewing_arr": renewing_arr,
                "risk_pct": risk_pct,
            },
            "segments": segments,
            "trend_data": trend_data,
        },
    )