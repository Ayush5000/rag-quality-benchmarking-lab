"""Reusable Streamlit components."""
from __future__ import annotations

import streamlit as st


def render_placeholder(title: str, icon: str, phase: int, description: str,
                       planned_features: list[str]) -> None:
    """Skeleton page: batata hai ki feature kis phase mein aayega."""
    st.set_page_config(page_title=f"{title} | RAG Quality Lab", page_icon=icon, layout="wide")
    st.title(f"{icon} {title}")
    st.info(f"🚧 Yeh page **Phase {phase}** mein implement hoga. Abhi sirf skeleton hai.")
    st.write(description)
    st.subheader("Planned features")
    for feature in planned_features:
        st.markdown(f"- ⬜ {feature}")
