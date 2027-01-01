"""ReleasePilot canary console (Streamlit). Simulated data, labelled."""
from __future__ import annotations

from typing import Any

import streamlit as st

from dashboard.data import simulate_release

MARKERS = {"PROMOTE": "PROMOTE", "HOLD": "HOLD", "ROLLBACK": "ROLLBACK"}


def main() -> None:
    st.set_page_config(page_title="ReleasePilot Canary Console", layout="wide",
                       initial_sidebar_state="expanded")
    st.markdown(
        "<style>.block-container{padding-top:1.4rem;max-width:1500px}"
        ".rp-title{font-size:2.45rem;font-weight:800;line-height:1.05}"
        ".rp-sub{color:#9FB3D9;font-size:1.05rem}"
        ".rp-badge{display:inline-block;padding:.28rem .72rem;border:1px solid #FF4B4B;"
        "border-radius:999px;color:#FFD7D7;background:rgba(255,75,75,.16);"
        "font-size:.82rem;font-weight:700}</style>",
        unsafe_allow_html=True,
    )
    st.markdown('<div class="rp-title">ReleasePilot</div>', unsafe_allow_html=True)
    st.markdown('<div class="rp-sub">Progressive delivery console</div>',
                unsafe_allow_html=True)
    st.markdown('<span class="rp-badge">Simulated data - labelled demo</span>',
                unsafe_allow_html=True)
    st.write("")
    with st.sidebar:
        st.header("Release controls")
        scenario = st.selectbox("Scenario", ["healthy", "degraded", "failing"], index=0)
        service = st.text_input("Service name", value="demo")
        version = st.text_input("Canary version", value="v2")
        stable = st.text_input("Stable version", value="v1")
        seed = st.number_input("Seed", min_value=0, max_value=999999, value=42, step=1)
        slo_pct = st.slider("SLO target (%)", 99.0, 99.99, 99.9, 0.01, format="%.2f%%")
        run = st.button("Run release", type="primary", use_container_width=True)
        st.caption("Simulated, deterministic per seed.")
    inputs = (str(scenario), int(seed), service.strip() or "demo",
              version.strip() or "v2", stable.strip() or "v1", float(slo_pct) / 100.0)
    if run or st.session_state.get("inputs") != inputs:
        st.session_state["result"] = simulate_release(
            scenario=inputs[0], seed=inputs[1], service=inputs[2], version=inputs[3],
            stable_version=inputs[4], slo_target=inputs[5])
        st.session_state["inputs"] = inputs
    result: dict[str, Any] = st.session_state["result"]
    decisions: list[dict[str, Any]] = result["decisions"]
    final_rate = float(decisions[-1]["error_rate"]) if decisions else 0.0
    max_burn = max((float(d["burn_rate"]) for d in decisions), default=0.0)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Final status", str(result["final_status"]))
    c2.metric("Steps promoted", f"{result['steps_promoted']} / 4")
    c3.metric("Final error rate", f"{final_rate * 100:.4f}%")
    c4.metric("Max burn rate", f"{max_burn:.3f}x")
    st.write("")
    left, right = st.columns(2)
    with left:
        st.subheader("Canary weight progression")
        st.bar_chart({"weight %": [int(d["weight"]) for d in decisions]})
        st.dataframe([{"Step": d["step"], "Weight %": d["weight"],
                       "Decision": d["action"]} for d in decisions],
                     use_container_width=True, hide_index=True)
    with right:
        st.subheader("Error rate vs threshold")
        st.bar_chart({"error rate %": [round(float(d["error_rate"]) * 100, 4)
                                       for d in decisions],
                      "threshold %": [0.2 for _ in decisions]})
        st.caption("Threshold: 0.20% per-step promotion limit.")
    st.subheader("Decision timeline")
    filt = st.multiselect("Filter by action", ["PROMOTE", "HOLD", "ROLLBACK"],
                          default=["PROMOTE", "HOLD", "ROLLBACK"])
    rows = [{"Step": d["step"], "Weight %": d["weight"], "Samples": d["samples"],
             "Error rate %": round(float(d["error_rate"]) * 100, 4),
             "Burn rate": round(float(d["burn_rate"]), 3),
             "p95 worst ms": round(float(d["p95_worst"]), 1),
             "Action": d["action"], "Reason": d["reason"]}
            for d in decisions if d["action"] in filt]
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No simulated decisions match the selected action filter.")
    st.subheader("Error budget")
    consumed = float(result["error_budget_consumed_pct"])
    st.progress(min(max(consumed / 100.0, 0.0), 1.0))
    st.metric("Error budget consumed (simulated run)", f"{consumed:.2f}%")


if __name__ == "__main__":
    main()
