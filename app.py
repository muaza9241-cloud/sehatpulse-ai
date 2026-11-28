import os
import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(page_title="SehatPulse AI — Preventive Health Copilot", page_icon="🩺", layout="wide")

def load_agents_rules():
    if os.path.exists("AGENTS.md"):
        with open("AGENTS.md", "r", encoding="utf-8") as f:
            return f.read()
    return "You are a preventive health assistant. Never diagnose; always recommend consulting a doctor for abnormal trends."

DATA_PATH = "data/sample_vitals.csv"
if "vitals_df" not in st.session_state:
    st.session_state.vitals_df = pd.read_csv(DATA_PATH)

df = st.session_state.vitals_df

st.sidebar.header("📝 Daily Vitals Check-in")
with st.sidebar.form("vitals_form"):
    new_date = st.date_input("Date")
    sys_bp = st.number_input("Systolic BP (mmHg)", min_value=80, max_value=220, value=122)
    dia_bp = st.number_input("Diastolic BP (mmHg)", min_value=50, max_value=140, value=80)
    hr = st.number_input("Resting Heart Rate (bpm)", min_value=40, max_value=180, value=74)
    spo2 = st.number_input("SpO2 (%)", min_value=80, max_value=100, value=98)
    sleep = st.number_input("Sleep Hours", min_value=0.0, max_value=16.0, value=7.0, step=0.5)
    notes = st.text_input("Lifestyle / Notes", placeholder="e.g., 30 min walk, low salt")
    submitted = st.form_submit_button("Log Today's Vitals")

    if submitted:
        new_row = pd.DataFrame([{
            "date": str(new_date),
            "systolic_bp": sys_bp,
            "diastolic_bp": dia_bp,
            "heart_rate": hr,
            "spo2": spo2,
            "sleep_hours": sleep,
            "notes": notes
        }])
        st.session_state.vitals_df = pd.concat([df, new_row], ignore_index=True)
        st.session_state.vitals_df.to_csv(DATA_PATH, index=False)
        st.sidebar.success("Vitals saved!")
        st.rerun()

st.title("🩺 SehatPulse AI — Preventive Health & Vitals Copilot")
st.caption("Proactive trend monitoring for Healthy MAUs • Non-diagnostic decision support")

latest = df.iloc[-1]
prev = df.iloc[-2] if len(df) > 1 else latest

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

st.divider()
st.subheader("🤖 AI Preventive Risk & Doctor Brief Generator")

mode = st.radio("Select Output Mode:", ["Patient Preventive Guidance", "1-Page Doctor Consultation Brief"], horizontal=True)

if st.button("Analyze Vitals Trend with AI", type="primary"):
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        st.error("GROQ_API_KEY missing in .env file!")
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
         available_models = [m.id for m in client.models.list().data if "whisper" not in m.id and "guard" not in m.id]
         selected_model = next((m for m in available_models if "70b" in m or "llama" in m), available_models[0])

         completion = client.chat.completions.create(
             model=selected_model,
             messages=[
                 {"role": "system", "content": rules},
                 {"role": "user", "content": user_prompt}
             ],
             temperature=0.3
         )
         st.markdown(completion.choices[0].message.content)
         st.info("⚠️ **Disclaimer:** SehatPulse AI provides preventive wellness insights only and is not a substitute for professional medical advice or diagnosis.")
            st.markdown(completion.choices[0].message.content)
            st.info("⚠️ **Disclaimer:** SehatPulse AI provides preventive wellness insights only and is not a substitute for professional medical advice or diagnosis.")