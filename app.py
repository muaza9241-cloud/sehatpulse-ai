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
            res = requests.get(GSHEET_URL, timeout=5)
            if res.status_code == 200 and res.text.strip().startswith("["):
                rows = res.json()
                if len(rows) > 1:
                    df_cloud = pd.DataFrame(rows[1:], columns=rows[0])
                    for col in ["systolic_bp", "diastolic_bp", "heart_rate", "spo2", "sleep_hours"]:
                        if col in df_cloud.columns:
                            df_cloud[col] = pd.to_numeric(df_cloud[col], errors="coerce")
                    df_cloud = df_cloud.dropna(subset=["systolic_bp"])
                    if len(df_cloud) > 0:
                        return df_cloud
        except Exception:
            pass
    return pd.read_csv("data/sample_vitals.csv")

if "vitals_df" not in st.session_state or len(st.session_state.vitals_df) == 0:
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
        st.rerun()

# --- MAIN DASHBOARD ---
st.title("🩺 SehatPulse AI — Preventive Health & Vitals Copilot")
db_status = "🟢 Cloud Database Connected (Google Sheets)" if GSHEET_URL else "🟡 Demo Mode (Local CSV)"
st.caption(f"Proactive trend monitoring & Bilingual Voice Copilot • {db_status}")

latest = df.iloc[-1]
prev = df.iloc[-2] if len(df) > 1 else latest

needs_escalation = (
    latest["systolic_bp"] >= 140
    or latest["diastolic_bp"] >= 90
    or latest["heart_rate"] > 100
    or latest["heart_rate"] < 50
    or latest["spo2"] < 94
)

if needs_escalation:
    st.error(
        f"🚨 **Escalation Alert:** Latest vitals ({int(latest['systolic_bp'])}/{int(latest['diastolic_bp'])} mmHg, "
        f"HR {int(latest['heart_rate'])} bpm, SpO2 {int(latest['spo2'])}%) crossed preventive safety thresholds. "
        "Please generate a Doctor Consultation Brief and book a physician review below."
    )

c1, c2, c3, c4 = st.columns(4)
c1.metric("Latest BP", f"{int(latest['systolic_bp'])}/{int(latest['diastolic_bp'])} mmHg",
          f"{int(latest['systolic_bp'] - prev['systolic_bp'])} sys")
c2.metric("Heart Rate", f"{int(latest['heart_rate'])} bpm",
          f"{int(latest['heart_rate'] - prev['heart_rate'])} bpm")
c3.metric("SpO2", f"{int(latest['spo2'])}%", f"{int(latest['spo2'] - prev['spo2'])}%")
c4.metric("Sleep", f"{latest['sleep_hours']} hrs", f"{round(latest['sleep_hours'] - prev['sleep_hours'], 1)} hrs")

col_chart1, col_chart2 = st.columns(2)
with col_chart1:
    fig_bp = px.line(df, x="date", y=["systolic_bp", "diastolic_bp"], markers=True,
                     title="Blood Pressure Trend (mmHg)")
    st.plotly_chart(fig_bp, use_container_width=True)

with col_chart2:
    fig_hr = px.line(df, x="date", y=["heart_rate", "sleep_hours"], markers=True,
                     title="Heart Rate (bpm) & Sleep (hrs) Correlation")
    st.plotly_chart(fig_hr, use_container_width=True)

# --- SECTION 1: BILINGUAL VOICE COPILOT (URDU + ENGLISH) ---
st.divider()
st.subheader("🎙️ Voice Health Copilot (Urdu & English — Bol Kar Poochein)")
st.caption("Mic button daba kar Urdu ya English mein apne BP, neend, ya vitals ke baray mein poochein.")

audio_bytes = st.audio_input("Record your voice question in Urdu or English")

if audio_bytes is not None:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        st.error("GROQ_API_KEY missing in Secrets!")
    else:
        client = Groq(api_key=api_key)
        rules = load_agents_rules()
        with st.spinner("Aapki aawaz samajh kar jawab tayyar ho raha hai..."):
            transcription = client.audio.transcriptions.create(
                file=("voice_query.wav", audio_bytes.read()),
                model="whisper-large-v3-turbo",
                prompt="Urdu and English medical vitals conversation: blood pressure, BP, heart rate, oxygen SpO2, neend, sleep."
            )
            user_spoken_text = transcription.text.strip()

            if len(user_spoken_text) < 4 or user_spoken_text.lower() in ["thank you.", "thank you", "شکریہ"]:
                st.warning("⚠️ Aawaz saaf record nahi hui. Mic button daba kar 1 second baad zara oonchi aawaz mein bolein.")
            else:
                st.info(f"🗣️ **You Said / Aapne Kaha:** {user_spoken_text}")

                csv_context = df.tail(7).to_csv(index=False)
                voice_prompt = (
                    f"The patient asked via voice: '{user_spoken_text}'\n\n"
                    f"Their recent 7-day vitals log:\n{csv_context}\n\n"
                    "Language rule: If the user spoke in English, reply in clear English. "
                    "If the user spoke in Urdu/Hindi, reply clearly in **Roman Urdu** (using English alphabet, e.g., 'Aapka BP 144/92 hai...'). "
                    "Keep the answer concise (4-5 bullet points), empathetic, non-diagnostic, and advise seeing a doctor if vitals cross safe limits."
                )

                reply_text = generate_chat_reply(
                    client,
                    messages=[
                        {"role": "system", "content": rules},
                        {"role": "user", "content": voice_prompt}
                    ],
                    temperature=0.3,
                    frequency_penalty=0.6,
                    max_tokens=350
                )
                st.success("🩺 **SehatPulse Voice Assistant:**")
                st.markdown(reply_text)

# --- SECTION 2: AI ANALYSIS & 1-CLICK DOWNLOAD ---
st.divider()
st.subheader("🤖 AI Preventive Risk & Doctor Brief Generator")

mode = st.radio("Select Output Mode:", ["Patient Preventive Guidance", "1-Page Doctor Consultation Brief"], horizontal=True)

if st.button("Analyze Vitals Trend with AI", type="primary"):
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        st.error("GROQ_API_KEY missing in Secrets / .env file!")
    else:
        client = Groq(api_key=api_key)
        rules = load_agents_rules()
        csv_text = df.tail(14).to_csv(index=False)

        user_prompt = (
            f"Mode: {mode}\n\n"
            f"Analyze the following 14-day patient vitals log:\n{csv_text}\n\n"
            "Identify longitudinal trends, early lifestyle risk factors, and whether any escalation threshold is crossed."
        )

        with st.spinner("Analyzing longitudinal health trends..."):
            st.session_state.ai_report = generate_chat_reply(
                client,
                messages=[
                    {"role": "system", "content": rules},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.3,
                max_tokens=700
            )
            st.session_state.ai_mode = mode

if st.session_state.ai_report:
    st.markdown(st.session_state.ai_report)
    st.info("⚠️ **Disclaimer:** SehatPulse AI provides preventive wellness insights only and is not a substitute for professional medical advice or diagnosis.")

    download_content = (
        f"SEHATPULSE AI — {st.session_state.ai_mode.upper()}\n"
        f"Generated On: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"Latest Vitals: BP {int(latest['systolic_bp'])}/{int(latest['diastolic_bp'])} mmHg | "
        f"HR {int(latest['heart_rate'])} bpm | SpO2 {int(latest['spo2'])}% | Sleep {latest['sleep_hours']} hrs\n"
        + "=" * 60 + "\n\n"
        + st.session_state.ai_report
        + "\n\n" + "=" * 60 + "\n"
        + "Disclaimer: Non-diagnostic preventive decision support. Please review with a licensed physician."
    )

    st.download_button(
        label="📥 Download Doctor Brief (.txt)",
        data=download_content,
        file_name=f"SehatPulse_Doctor_Brief_{datetime.now().strftime('%Y%m%d')}.txt",
        mime="text/plain"
    )

# --- SECTION 3: DOCTOR APPOINTMENT BOOKING WORKFLOW ---
st.divider()
st.subheader("📅 Book Doctor Consultation (Clinic / Tele-Health)")
st.caption("Attach your 14-day vitals summary automatically to your doctor appointment.")

with st.form("appointment_form"):
    b_col1, b_col2 = st.columns(2)
    with b_col1:
        patient_name = st.text_input("Patient Full Name", placeholder="e.g., Muaz Ajmal")
        patient_phone = st.text_input("WhatsApp / Phone Number", placeholder="e.g., +92 300 1234567")
        specialty = st.selectbox(
            "Select Specialist",
            [
                "General Physician / Internal Medicine",
                "Cardiologist (Blood Pressure & Heart)",
                "Pulmonologist (SpO2 & Breathing)",
                "Preventive Health & Lifestyle Specialist"
            ]
        )
    with b_col2:
        consult_type = st.radio("Consultation Type", ["In-Clinic Visit", "Video Tele-Consultation"], horizontal=True)
        appt_date = st.date_input("Preferred Date")
        appt_slot = st.selectbox("Preferred Time Slot", ["10:00 AM", "12:30 PM", "04:00 PM", "07:30 PM"])

    attach_vitals = st.checkbox("Attach latest 14-day vitals log & AI summary for the doctor", value=True)
    book_btn = st.form_submit_button("✅ Confirm Appointment Slot", type="primary")

    if book_btn:
        if not patient_name or not patient_phone:
            st.warning("Please enter Patient Name and WhatsApp/Phone Number to confirm booking.")
        else:
            booking_id = f"SP-{datetime.now().strftime('%H%M%S')}"
            appt_headers = ["booking_id", "booked_at", "patient_name", "phone", "specialty", "type", "date", "slot", "latest_bp", "attached"]
            appt_row = [
                booking_id,
                datetime.now().strftime("%Y-%m-%d %H:%M"),
                patient_name,
                patient_phone,
                specialty,
                consult_type,
                str(appt_date),
                appt_slot,
                f"{int(latest['systolic_bp'])}/{int(latest['diastolic_bp'])}",
                "Yes" if attach_vitals else "No"
            ]
            save_to_gsheet("Appointments", appt_headers, appt_row)

            st.session_state.booking_confirmed = {
                "id": booking_id,
                "name": patient_name,
                "phone": patient_phone,
                "specialty": specialty,
                "type": consult_type,
                "date": str(appt_date),
                "slot": appt_slot,
                "attached": attach_vitals
            }

if st.session_state.booking_confirmed:
    b = st.session_state.booking_confirmed
    status_txt = "Yes (14-day CSV + AI Brief)" if b["attached"] else "No"
    st.success(
        f"🎉 **Appointment Confirmed! (Booking ID: {b['id']})**\n\n"
        f"- **Patient:** {b['name']} ({b['phone']})\n"
        f"- **Specialist:** {b['specialty']} ({b['type']})\n"
        f"- **Date & Time:** {b['date']} at {b['slot']}\n"
        f"- **Vitals Log Attached:** {status_txt}"
    )