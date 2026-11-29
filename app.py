import os
from datetime import datetime
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(page_title="SehatPulse AI — Preventive Health Copilot", page_icon="🩺", layout="wide")

GSHEET_URL = os.getenv("GSHEET_WEBHOOK_URL", "")

def generate_chat_reply(client, messages, temperature=0.3, frequency_penalty=0.0, max_tokens=600):
    blocked_keywords = ("whisper", "guard", "tts", "safeguard", "vision", "embed")
    available = [
        m.id for m in client.models.list().data
        if not any(k in m.id.lower() for k in blocked_keywords)
    ]
    preferred = [
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3-32b",
    ]
    candidates = [m for m in preferred if m in available] + [m for m in available if m not in preferred]

    last_err = None
    for model_id in candidates:
        try:
            res = client.chat.completions.create(
                model=model_id,
                messages=messages,
                temperature=temperature,
                frequency_penalty=frequency_penalty,
                max_tokens=max_tokens,
            )
            return res.choices[0].message.content
        except Exception as e:
            last_err = e
            continue
    raise last_err

def load_agents_rules():
    if os.path.exists("AGENTS.md"):
        with open("AGENTS.md", "r", encoding="utf-8") as f:
            return f.read()
    return "You are a preventive health assistant. Never diagnose; always recommend consulting a doctor for abnormal trends."

def save_to_gsheet(sheet_name, headers, row):
    if not GSHEET_URL:
        return False
    try:
        res = requests.post(
            GSHEET_URL,
            json={"sheet": sheet_name, "headers": headers, "row": row},
            timeout=8
        )
        return res.status_code == 200
    except Exception:
        return False

def load_vitals_data():
    if GSHEET_URL:
        try:
            res = requests.get(GSHEET_URL, timeout=8)
            rows = res.json()
            if len(rows) > 1:
                df_cloud = pd.DataFrame(rows[1:], columns=rows[0])
                for col in ["systolic_bp", "diastolic_bp", "heart_rate", "spo2", "sleep_hours"]:
                    df_cloud[col] = pd.to_numeric(df_cloud[col], errors="coerce")
                return df_cloud.dropna(subset=["systolic_bp"])
        except Exception:
            pass
    return pd.read_csv("data/sample_vitals.csv")

if "vitals_df" not in st.session_state:
    st.session_state.vitals_df = load_vitals_data()
if "ai_report" not in st.session_state:
    st.session_state.ai_report = ""
if "ai_mode" not in st.session_state:
    st.session_state.ai_mode = ""
if "booking_confirmed" not in st.session_state:
    st.session_state.booking_confirmed = None

df = st.session_state.vitals_df

# --- SIDEBAR: DAILY VITALS CHECK-IN ---
st.sidebar.header("📝 Daily Vitals Check-in")
with st.sidebar.form("vitals_form"):
    user_id = st.text_input("Your Name / ID", value="Guest User")
    new_date = st.date_input("Date")
    sys_bp = st.number_input("Systolic BP (mmHg)", min_value=80, max_value=220, value=122)
    dia_bp = st.number_input("Diastolic BP (mmHg)", min_value=50, max_value=140, value=80)
    hr = st.number_input("Resting Heart Rate (bpm)", min_value=40, max_value=180, value=74)
    spo2 = st.number_input("SpO2 (%)", min_value=80, max_value=100, value=98)
    sleep = st.number_input("Sleep Hours", min_value=0.0, max_value=16.0, value=7.0, step=0.5)
    notes = st.text_input("Lifestyle / Notes", placeholder="e.g., 30 min walk, low salt")
    submitted = st.form_submit_button("Log Today's Vitals")

    if submitted:
        headers = ["date", "systolic_bp", "diastolic_bp", "heart_rate", "spo2", "sleep_hours", "notes", "user_id"]
        row_values = [str(new_date), int(sys_bp), int(dia_bp), int(hr), int(spo2), float(sleep), notes, user_id]

        new_row = pd.DataFrame([dict(zip(headers, row_values))])
        st.session_state.vitals_df = pd.concat([df, new_row], ignore_index=True)

        if save_to_gsheet("Vitals", headers, row_values):
            st.sidebar.success("✅ Saved to Google Sheets!")
        else:
            st.session_state.vitals_df.to_csv("data/sample_vitals.csv", index=False)
            st.sidebar.success("Vitals saved locally!")