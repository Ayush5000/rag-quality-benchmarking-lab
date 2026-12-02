"""Home page: RAG Quality & Benchmarking Lab."""
import sys

import pandas as pd
import streamlit as st

from src.config import ConfigError, get_settings
from src.health import run_health_checks
from src.logger import get_logger, setup_logging

st.set_page_config(page_title="RAG Quality Lab", page_icon="🧪", layout="wide")

# ---------- settings load (galat .env ho to saaf error) ----------
try:
    settings = get_settings()
except ConfigError as exc:
    st.error(f"⚠️ .env configuration mein problem hai: {exc}")
    st.stop()

settings.ensure_directories()
setup_logging(settings.logs_dir, settings.log_level)
logger = get_logger(__name__)

# ---------- header ----------
st.title("🧪 RAG Quality & Benchmarking Lab")
st.caption("An Advanced AI Evaluation, Experimentation and Observability Platform")
st.markdown(
    "Yeh platform aapke RAG application ko **measure** karta hai: retrieval quality, "
    "answer quality, citations, cost aur latency, sab **real calculations** se, fake scores se nahi."
)

# ---------- system health ----------
st.header("🩺 System Health")
checks = run_health_checks(settings)
icons = {"ok": "✅", "warn": "⚠️", "error": "❌"}
health_df = pd.DataFrame(
    [{"": icons[c.status], "Check": c.name, "Details": c.detail} for c in checks]
)
st.dataframe(health_df, hide_index=True, use_container_width=True)

errors = [c for c in checks if c.status == "error"]
warns = [c for c in checks if c.status == "warn"]
if errors:
    st.error(f"{len(errors)} check(s) fail hue. Upar ❌ wali rows dekho.")
    logger.error("Health check failures: %s", [c.name for c in errors])
elif warns:
    st.warning(f"Sab zaroori checks pass. {len(warns)} warning (neeche/upar dekho).")
else:
    st.success("Sab checks pass ✅")

# ---------- active configuration ----------
st.header("⚙️ Active Configuration")
col1, col2, col3 = st.columns(3)
with col1:
    st.subheader("LLM & Budget")
    st.write(f"**Model:** `{settings.llm_model}`")
    st.write(f"**API key:** `{settings.masked_api_key}`")
    st.write(f"**Budget limit:** ${settings.api_budget_usd:.2f}")
    st.write(f"**Max LLM calls/run:** {settings.max_llm_calls_per_run}")
with col2:
    st.subheader("Pricing (per 1M tokens)")
    st.write(f"**Input:** ${settings.price_input_per_1m}")
    st.write(f"**Output:** ${settings.price_output_per_1m}")
    st.write(f"**Cache:** {'ON' if settings.enable_cache else 'OFF'}")
    st.write(f"**AI Judge (optional):** {'ON' if settings.enable_ai_judge else 'OFF'}")
with col3:
    st.subheader("RAG Defaults")
    st.write(f"**Embedding model:** `{settings.embedding_model}`")
    st.write(f"**Chunk size / overlap:** {settings.chunk_size} / {settings.chunk_overlap}")
    st.write(f"**Top-K:** {settings.top_k}")

# ---------- roadmap ----------
st.header("🗺️ Project Roadmap")
roadmap = pd.DataFrame(
    [
        (1, "Foundation", "🟡 Testing"),
        (2, "Document Intelligence", "⬜ Pending"),
        (3, "RAG Engine", "⬜ Pending"),
        (4, "Dataset Management", "⬜ Pending"),
        (5, "Evaluation Engine", "⬜ Pending"),
        (6, "Failure Analysis", "⬜ Pending"),
        (7, "Experiment Studio", "⬜ Pending"),
        (8, "Regression Testing", "⬜ Pending"),
        (9, "Observability", "⬜ Pending"),
        (10, "Dashboard & Reports", "⬜ Pending"),
        (11, "Final Testing", "⬜ Pending"),
    ],
    columns=["Phase", "Name", "Status"],
)
st.dataframe(roadmap, hide_index=True, use_container_width=True)

st.sidebar.info(f"🐍 Python {sys.version_info.major}.{sys.version_info.minor}")
st.sidebar.caption("Left menu se pages dekho. Abhi sab skeleton hain.")
