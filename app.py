import json
import os
import sys
import time

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5.5")
MAX_DIARY_LENGTH = 100
MIN_INTERVAL_SECONDS = 2

st.set_page_config(page_title="AI 공감 다이어리", page_icon="🤍", layout="centered")

if not OPENAI_API_KEY:
    st.error("OPENAI_API_KEY가 설정되어 있지 않습니다. `.env` 파일을 확인해주세요.")
    st.stop()

EMOTION_LABELS = ["기쁨", "슬픔", "분노", "불안", "지침", "평온", "놀람"]

SYSTEM_PROMPT = f"""당신은 따뜻하고 다정한 공감 상담가입니다. 사용자가 오늘 있었던 일을 한 줄로 적으면,
1) 그 글에서 느껴지는 핵심 감정을 분석하고,
2) 그 감정에 진심으로 공감하며 위로가 되는 짧은 메시지를 건넵니다.

반드시 아래 JSON 형식으로만 응답하세요. 다른 설명이나 마크다운 코드블록 없이 순수 JSON만 출력합니다.

{{
  "emotion": {{
    "label": "다음 중 하나: {", ".join(EMOTION_LABELS)}",
    "emoji": "감정을 나타내는 이모지 1개",
    "intensity": "1~5 사이의 정수 (감정의 강도)"
  }},
  "message": "1~3문장 내외의 따뜻하고 다정한 공감/위로 메시지 (존댓말)"
}}"""


def normalize_ai_result(parsed):
    emotion = parsed.get("emotion") if isinstance(parsed, dict) else None
    emotion = emotion if isinstance(emotion, dict) else {}

    label = emotion.get("label")
    if label not in EMOTION_LABELS:
        label = "평온"

    try:
        intensity = round(float(emotion.get("intensity")))
    except (TypeError, ValueError):
        intensity = 3
    intensity = min(5, max(1, intensity))

    emoji = emotion.get("emoji")
    emoji = emoji.strip() if isinstance(emoji, str) and emoji.strip() else "🙂"

    message = parsed.get("message") if isinstance(parsed, dict) else None
    message = (
        message.strip()
        if isinstance(message, str) and message.strip()
        else "오늘 하루도 애쓰셨어요. 당신의 마음을 알아주고 싶어요."
    )

    return {"emotion": {"label": label, "emoji": emoji, "intensity": intensity}, "message": message}


def analyze_diary_with_ai(diary):
    try:
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {OPENAI_API_KEY}",
            },
            json={
                "model": OPENAI_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": diary},
                ],
                "response_format": {"type": "json_object"},
            },
            timeout=20,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"OpenAI API 요청 실패: {exc}") from exc

    if not response.ok:
        detail = ""
        try:
            detail = response.json().get("error", {}).get("message", "")
        except ValueError:
            pass
        raise RuntimeError(
            f"OpenAI API 오류 (status: {response.status_code})" + (f": {detail}" if detail else "")
        )

    data = response.json()
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content")
    if not content:
        raise RuntimeError("OpenAI 응답에 content가 없습니다.")

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError("OpenAI 응답이 올바른 JSON 형식이 아닙니다.") from exc

    return normalize_ai_result(parsed)


st.markdown(
    """
    <style>
    .stApp { background: linear-gradient(180deg, #FFF7ED 0%, #FFEDE0 100%); }
    h1 { color: #C2410C; }
    div.stButton > button {
        background-color: #FB923C;
        color: white;
        border-radius: 999px;
        border: none;
        padding: 0.5rem 1.5rem;
        font-weight: 600;
    }
    div.stButton > button:hover { background-color: #EA580C; color: white; }
    .diary-card {
        background: #FFFFFF;
        border-radius: 20px;
        padding: 1.5rem;
        margin-top: 1rem;
        box-shadow: 0 4px 16px rgba(194, 65, 12, 0.08);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🤍 AI 공감 다이어리")
st.write("오늘 있었던 일을 한 줄로 적어주시면, 당신의 마음을 헤아려볼게요.")

if "last_submit_at" not in st.session_state:
    st.session_state.last_submit_at = 0.0
if "result" not in st.session_state:
    st.session_state.result = None
if "diary" not in st.session_state:
    st.session_state.diary = ""

diary = st.text_input(
    "오늘 있었던 일을 한 줄로 적어주세요",
    max_chars=MAX_DIARY_LENGTH,
    value=st.session_state.diary,
    placeholder="예) 오늘 발표를 무사히 마쳐서 홀가분했다",
)
st.caption(f"{len(diary)} / {MAX_DIARY_LENGTH}자")

submitted = st.button("마음 전하기", use_container_width=True)

if submitted:
    trimmed = diary.strip()
    now = time.monotonic()

    if not trimmed:
        st.warning("오늘 있었던 일을 한 줄만 적어주시겠어요?")
    elif now - st.session_state.last_submit_at < MIN_INTERVAL_SECONDS:
        st.warning("너무 빠르게 여러 번 요청하셨어요. 잠시 후 다시 시도해주세요.")
    else:
        st.session_state.last_submit_at = now
        with st.spinner("당신의 하루를 헤아리고 있어요..."):
            try:
                result = analyze_diary_with_ai(trimmed)
                st.session_state.result = result
                st.session_state.diary = trimmed
            except Exception as exc:
                print(f"[analyze] 처리 중 오류: {exc}", file=sys.stderr)
                st.session_state.result = None
                st.error("지금은 마음을 전하기 어려운 상황이에요. 잠시 후 다시 시도해주세요.")

if st.session_state.result:
    emotion = st.session_state.result["emotion"]
    message = st.session_state.result["message"]

    st.markdown(
        f"""
        <div class="diary-card">
            <div style="font-size:2.5rem;">{emotion['emoji']}</div>
            <div style="font-size:1.1rem; font-weight:600; color:#C2410C;">{emotion['label']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.progress(emotion["intensity"] / 5, text=f"감정 강도 {emotion['intensity']} / 5")
    st.markdown(f'<div class="diary-card">💌 {message}</div>', unsafe_allow_html=True)
