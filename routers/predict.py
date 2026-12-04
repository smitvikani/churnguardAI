import json
import math
import csv
import io
from pathlib import Path
import numpy as np
import pandas as pd

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict

from database import get_db
from security import (
    get_current_user,
    generate_csrf_token,
    validate_csrf_token,
)

router = APIRouter(tags=["Churn Prediction"])

BASE_DIR = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = BASE_DIR / "data" / "raw"
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

FEATURE_COLUMNS = [
    "gender",
    "SeniorCitizen",
    "Partner",
    "Dependents",
    "tenure",
    "PhoneService",
    "MultipleLines",
    "InternetService",
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
    "Contract",
    "PaperlessBilling",
    "PaymentMethod",
    "MonthlyCharges",
    "TotalCharges",
]

FEATURE_LABELS = {
    "gender": "Subscriber Gender",
    "SeniorCitizen": "Senior Citizen Status",
    "Partner": "Has Partner",
    "Dependents": "Has Dependents",
    "tenure": "Account Tenure (Months)",
    "PhoneService": "Phone Service Active",
    "MultipleLines": "Multiple Phone Lines",
    "InternetService": "Internet Service Tier",
    "OnlineSecurity": "Online Security Add-on",
    "OnlineBackup": "Cloud Backup Add-on",
    "DeviceProtection": "Device Protection Plan",
    "TechSupport": "Priority Tech Support",
    "StreamingTV": "Streaming TV Package",
    "StreamingMovies": "Streaming Movies Package",
    "Contract": "Contract Billing Term",
    "PaperlessBilling": "Paperless E-Billing",
    "PaymentMethod": "Payment Method",
    "MonthlyCharges": "Monthly Bill ($)",
    "TotalCharges": "Lifetime Total Charges ($)",
}

CATEGORICAL_OPTIONS = {
    "gender": [("Female", "Female"), ("Male", "Male")],
    "SeniorCitizen": [("0", "No (0)"), ("1", "Yes (1)")],
    "Partner": [("Yes", "Yes"), ("No", "No")],
    "Dependents": [("Yes", "Yes"), ("No", "No")],
    "PhoneService": [("Yes", "Yes"), ("No", "No")],
    "MultipleLines": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No phone service", "No phone service"),
    ],
    "InternetService": [
        ("Fiber optic", "Fiber optic"),
        ("DSL", "DSL"),
        ("No", "No Internet"),
    ],
    "OnlineSecurity": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No internet service", "No internet service"),
    ],
    "OnlineBackup": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No internet service", "No internet service"),
    ],
    "DeviceProtection": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No internet service", "No internet service"),
    ],
    "TechSupport": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No internet service", "No internet service"),
    ],
    "StreamingTV": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No internet service", "No internet service"),
    ],
    "StreamingMovies": [
        ("No", "No"),
        ("Yes", "Yes"),
        ("No internet service", "No internet service"),
    ],
    "Contract": [
        ("Month-to-month", "Month-to-month"),
        ("One year", "One year"),
        ("Two year", "Two year"),
    ],
    "PaperlessBilling": [("Yes", "Yes"), ("No", "No")],
    "PaymentMethod": [
        ("Electronic check", "Electronic check"),
        ("Mailed check", "Mailed check"),
        ("Bank transfer (automatic)", "Bank transfer (automatic)"),
        ("Credit card (automatic)", "Credit card (automatic)"),
    ],
}


class ChurnFeatureInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gender: str
    SeniorCitizen: int
    Partner: str
    Dependents: str
    tenure: int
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
    MonthlyCharges: float
    TotalCharges: float


class PredictionRequest(BaseModel):
    customer_ref: str = "MANUAL-ENTRY"
    features: ChurnFeatureInput


class StatusUpdateRequest(BaseModel):
    case_status: str


def require_user(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please login first")
    return user


def build_tailored_recommendation(risk_score: float, features: dict | None) -> str:
    if not features:
        if risk_score >= 70:
            return "Offer 20% 6-month loyalty discount and annual contract migration."
        if risk_score >= 35:
            return "Enroll in proactive Customer Success outreach and free Tech Support."
        return "Maintain standard loyalty rewards cadence."

    actions = []
    contract = str(features.get("Contract", ""))
    internet = str(features.get("InternetService", ""))
    tech_support = str(features.get("TechSupport", ""))
    security = str(features.get("OnlineSecurity", ""))
    payment = str(features.get("PaymentMethod", ""))
    tenure = int(features.get("tenure", 0))
    monthly = float(features.get("MonthlyCharges", 0.0))

    if contract == "Month-to-month":
        actions.append("Offer 15% discount to lock into a 1-Year Contract")
    if internet == "Fiber optic" and tech_support == "No":
        actions.append("Include complimentary Priority Tech Support for 3 months")
    if security == "No" and internet != "No":
        actions.append("Bundle free Online Security & Cloud Backup trial")
    if payment == "Electronic check":
        actions.append("Provide $5/mo auto-pay credit to switch to Credit Card/Bank Auto-Pay")
    if tenure <= 6:
        actions.append("Trigger 30-day VIP onboarding concierge check-in")

    if risk_score >= 70:
        lead = f"CRITICAL (${monthly:.2f}/mo at risk): "
        return lead + ("; ".join(actions[:2]) if actions else "Immediate executive retention call with 20% bill credit.")
    elif risk_score >= 35:
        lead = f"MODERATE (${monthly:.2f}/mo exposure): "
        return lead + (actions[0] if actions else "Schedule proactive retention check-in & loyalty bonus.")
    else:
        return f"HEALTHY (${monthly:.2f}/mo protected): Subscriber shows strong retention signals. Eligible for referral rewards."


def classify_risk(churn_probability: float, predicted_class: int, features: dict | None = None):
    churn_probability = max(0.0, min(1.0, float(churn_probability)))
    risk_score = round(churn_probability * 100, 2)

    if risk_score >= 70:
        risk_level = "High"
    elif risk_score >= 35:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    recommendation = build_tailored_recommendation(risk_score, features)

    if predicted_class == 1:
        prediction = "High Churn Risk"
        case_status = "Open"
    else:
        prediction = "Retained Subscriber"
        case_status = "Clear"

    return risk_score, risk_level, recommendation, prediction, case_status


def make_prediction(
    features: dict, customer_ref: str, request: Request, user_id: int
) -> dict:
    model = request.app.state.churn_model
    input_df = pd.DataFrame([features], columns=FEATURE_COLUMNS)

    raw_pred = model.predict(input_df)[0]
    predicted_class = 1 if str(raw_pred) in ("1", "Yes", "True") else 0

    probabilities = model.predict_proba(input_df)[0]
    classes = list(model.classes_)
    churn_index = classes.index(1) if 1 in classes else classes.index("Yes")
    churn_probability = float(probabilities[churn_index])

    risk_score, risk_level, recommendation, prediction, case_status = classify_risk(
        churn_probability, predicted_class, features
    )

    clean_ref = (customer_ref or "MANUAL-ENTRY").strip()[:40] or "MANUAL-ENTRY"
    monthly_bill = float(features.get("MonthlyCharges") or 0.0)

    with get_db() as db:
        cursor = db.execute(
            """
            INSERT INTO churn_predictions (
                user_id,
                customer_ref,
                features_json,
                predicted_class,
                churn_probability,
                risk_score,
                risk_level,
                recommendation,
                case_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                clean_ref,
                json.dumps(features),
                predicted_class,
                churn_probability,
                risk_score,
                risk_level,
                recommendation,
                case_status,
            ),
        )
        record_id = cursor.lastrowid

    return {
        "success": True,
        "record_id": record_id,
        "customer_ref": clean_ref,
        "prediction": prediction,
        "predicted_class": predicted_class,
        "churn_probability": round(churn_probability * 100, 2),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "monthly_at_risk": round(monthly_bill if predicted_class == 1 else 0.0, 2),
        "annual_at_risk": round(monthly_bill * 12 if predicted_class == 1 else 0.0, 2),
        "recommendation": recommendation,
        "case_status": case_status,
    }


@router.get("/predict", response_class=HTMLResponse)
def prediction_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="predict.html",
        context={
            "user": user,
            "feature_columns": FEATURE_COLUMNS,
            "feature_labels": FEATURE_LABELS,
            "categorical_options": CATEGORICAL_OPTIONS,
            "csrf_token": generate_csrf_token(request),
        },
    )


@router.post("/api/predict")
def predict_api(payload: PredictionRequest, request: Request):
    user = require_user(request)
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    features = payload.features.model_dump()
    if not math.isfinite(features["MonthlyCharges"]) or not math.isfinite(
        features["TotalCharges"]
    ):
        raise HTTPException(status_code=400, detail="Charges must be valid numbers")

    return make_prediction(features, payload.customer_ref, request, user["id"])


@router.post("/api/sync-data-folder")
def resync_data_folder(request: Request):
    user = require_user(request)
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    csv_files = sorted(RAW_DATA_DIR.glob("*.csv")) if RAW_DATA_DIR.exists() else []
    if not csv_files:
        raise HTTPException(
            status_code=404,
            detail="No .csv file found inside 'data/raw/' folder.",
        )

    csv_path = csv_files[0]
    df = pd.read_csv(csv_path)
    df.columns = [str(c).strip() for c in df.columns]

    missing = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"CSV missing columns: {', '.join(missing)}",
        )

    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce").fillna(0.0)
    df["SeniorCitizen"] = pd.to_numeric(df["SeniorCitizen"], errors="coerce").fillna(0).astype(int)
    df["tenure"] = pd.to_numeric(df["tenure"], errors="coerce").fillna(0).astype(int)
    df["MonthlyCharges"] = pd.to_numeric(df["MonthlyCharges"], errors="coerce").fillna(0.0)

    sample_df = df.head(500).copy()
    feature_df = sample_df[FEATURE_COLUMNS]

    model = request.app.state.churn_model
    classes = list(model.classes_)
    churn_index = classes.index(1) if 1 in classes else classes.index("Yes")

    preds = model.predict(feature_df)
    probas = model.predict_proba(feature_df)[:, churn_index]

    records = []
    for idx in range(len(sample_df)):
        row = sample_df.iloc[idx]
        cust_id = (
            str(row["customerID"])
            if "customerID" in sample_df.columns
            else f"CUST-{1000 + idx}"
        )
        feat_dict = {
            col: (
                float(row[col])
                if col in ["MonthlyCharges", "TotalCharges"]
                else int(row[col])
                if col in ["SeniorCitizen", "tenure"]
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
            (
                user["id"],
                cust_id,
                json.dumps(feat_dict),
                pred_class,
                churn_prob,
                risk_score,
                risk_level,
                recommendation,
                case_status,
            )
        )

    with get_db() as db:
        db.execute("DELETE FROM churn_predictions WHERE user_id = ?", (user["id"],))
        db.cursor.executemany(
            """
            INSERT INTO churn_predictions (
                user_id,
                customer_ref,
                features_json,
                predicted_class,
                churn_probability,
                risk_score,
                risk_level,
                recommendation,
                case_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            records,
        )

    return {"success": True, "filename": csv_path.name, "count": len(records)}


@router.get("/customers", response_class=HTMLResponse)
def customers_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with get_db() as db:
        raw_records = db.execute(
            """
            SELECT *
            FROM churn_predictions
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user["id"],),
        ).fetchall()

    records = []
    for r in raw_records:
        item = dict(r)
        feats = json.loads(item.get("features_json") or "{}")
        monthly_bill = float(feats.get("MonthlyCharges") or 0.0)
        item["predicted_class"] = int(item.get("predicted_class") or 0)
        item["churn_probability"] = float(item.get("churn_probability") or 0.0)
        item["risk_score"] = float(item.get("risk_score") or 0.0)
        item["risk_level"] = str(item.get("risk_level") or "Low")
        item["case_status"] = str(item.get("case_status") or "Open")
        item["monthly_charges"] = round(monthly_bill, 2)
        item["annual_exposure"] = round(monthly_bill * 12, 2)
        item["contract"] = str(feats.get("Contract") or "—")
        item["created_at"] = str(item.get("created_at") or "—")
        records.append(item)

    return templates.TemplateResponse(
        request=request,
        name="customers.html",
        context={
            "user": user,
            "customers": records,
            "csrf_token": generate_csrf_token(request),
        },
    )


@router.get("/customers/{record_id}", response_class=HTMLResponse)
def customer_detail(record_id: int, request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with get_db() as db:
        record = db.execute(
            """
            SELECT *
            FROM churn_predictions
            WHERE id = ? AND user_id = ?
            """,
            (record_id, user["id"]),
        ).fetchone()

    if record is None:
        raise HTTPException(status_code=404, detail="Customer record not found")

    record = dict(record)
    features = json.loads(record["features_json"])
    monthly_bill = float(features.get("MonthlyCharges") or 0.0)

    record["predicted_class"] = int(record.get("predicted_class") or 0)
    record["churn_probability"] = float(record.get("churn_probability") or 0.0)
    record["risk_score"] = float(record.get("risk_score") or 0.0)
    record["risk_level"] = str(record.get("risk_level") or "Low")
    record["case_status"] = str(record.get("case_status") or "Open")
    record["recommendation"] = str(record.get("recommendation") or "")
    record["monthly_charges"] = round(monthly_bill, 2)
    record["annual_exposure"] = round(monthly_bill * 12, 2)
    record["created_at"] = str(record.get("created_at") or "—")

    return templates.TemplateResponse(
        request=request,
        name="customer_detail.html",
        context={
            "user": user,
            "customer": record,
            "features": features,
            "feature_labels": FEATURE_LABELS,
            "csrf_token": generate_csrf_token(request),
        },
    )


@router.patch("/api/customers/{record_id}/status")
def update_customer_status(
    record_id: int, payload: StatusUpdateRequest, request: Request
):
    user = require_user(request)
    if not validate_csrf_token(request):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")

    allowed_statuses = {
        "Open",
        "Action Taken (Retention Offer)",
        "Manual Watchlist",
        "Clear",
    }
    if payload.case_status not in allowed_statuses:
        raise HTTPException(status_code=400, detail="Invalid status")

    with get_db() as db:
        cursor = db.execute(
            """
            UPDATE churn_predictions
            SET case_status = ?
            WHERE id = ? AND user_id = ?
            """,
            (payload.case_status, record_id, user["id"]),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Customer record not found")

    return {"success": True, "case_status": payload.case_status}


@router.get("/export")
def export_customers(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    with get_db() as db:
        records = db.execute(
            """
            SELECT *
            FROM churn_predictions
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user["id"],),
        ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Record ID",
            "Customer ID",
            "Prediction",
            "Churn Probability (%)",
            "Risk Level",
            "Monthly Bill ($)",
            "Annual Revenue At Risk ($)",
            "Retention Status",
            "AI Retention Recommendation",
            "Timestamp",
        ]
    )

    for row in records:
        feats = json.loads(row["features_json"] or "{}")
        m_bill = float(feats.get("MonthlyCharges") or 0.0)
        pred_cls = int(row["predicted_class"] or 0)
        writer.writerow(
            [
                f"CG-{row['id']}",
                row["customer_ref"],
                "High Churn Risk" if pred_cls == 1 else "Retained",
                round(float(row["churn_probability"] or 0.0) * 100, 2),
                row["risk_level"],
                round(m_bill, 2),
                round(m_bill * 12 if pred_cls == 1 else 0.0, 2),
                row["case_status"],
                row["recommendation"],
                str(row["created_at"] or ""),
            ]
        )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=churnguard_revenue_retention_report.csv"
        },
    )