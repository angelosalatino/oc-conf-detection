#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import configparser
import streamlit as st

from classes.visualiser import CoreVisualiser
from classes.admin_auth import require_admin_auth, trigger_admin_logout
from classes.status_checks import (
    check_openalex,
    check_llm_api,
    format_reset_from_seconds,
    format_openrouter_reset,
)

# Ensure configuration is loaded (always re-read config.ini so newly added [ADMIN] keys are picked up)
config = configparser.ConfigParser()
config.read('config.ini')
st.session_state['config'] = config

vis = CoreVisualiser()

st.set_page_config(
    layout="wide",
    page_title=f"Admin - {config.get('APP', 'app_acronym', fallback='COCI')}",
    page_icon="🛠️",
)

# Load CSS styles
vis.local('assets/css/bootstrap.min.css')
vis.local('assets/css/mycss.css')

with st.sidebar:
    vis.add_logo()

st.markdown("<div id='top' style='height: 40px;'></div>", unsafe_allow_html=True)

# ----------------- AUTHENTICATION GATE -----------------
service_name = config.get('ADMIN', 'service_name', fallback='coci.service').strip() or 'coci.service'
require_admin_auth(
    config,
    vis,
    unconfigured_title="COCI Admin",
    login_title="🔒 COCI Admin Login",
    form_key="admin_login_form",
)

# ----------------- AUTHENTICATED ADMIN DASHBOARD -----------------
head_col, logout_col = st.columns([5, 1], vertical_alignment="bottom")
with head_col:
    st.title("COCI Administration")
    st.caption("Protected administration panel for managing the COCI server process and monitoring API quotas & credits.")
with logout_col:
    if st.button("🔒 Log Out", key="btn_admin_logout", type="secondary", width="stretch"):
        trigger_admin_logout()

tab_quotas, tab_service = st.tabs([
    "**💳 API Quotas & Credits**",
    "**🔄 Service Control (Restart)**",
])

# ================= TAB 1: SERVICE CONTROL (RESTART) =================
with tab_service:
    st.subheader(f"🔄 Manage `{service_name}`")
    has_systemctl = shutil.which("systemctl") is not None

    def get_uptime_info(svc_name: str, use_systemd: bool) -> dict:
        info = {"state": "local", "started_at": "—", "uptime": "—", "pid": str(os.getpid())}
        try:
            if use_systemd:
                st_res = subprocess.run(
                    ["systemctl", "is-active", svc_name],
                    capture_output=True, text=True, timeout=5
                )
                info["state"] = st_res.stdout.strip() or st_res.stderr.strip() or "unknown"

                ts_res = subprocess.run(
                    ["systemctl", "show", svc_name, "--property=ActiveEnterTimestamp", "--value"],
                    capture_output=True, text=True, timeout=5
                )
                ts_val = ts_res.stdout.strip()
                if ts_val:
                    info["started_at"] = ts_val

                pid_res = subprocess.run(
                    ["systemctl", "show", svc_name, "--property=MainPID", "--value"],
                    capture_output=True, text=True, timeout=5
                )
                main_pid = pid_res.stdout.strip()
                if main_pid and main_pid != "0":
                    info["pid"] = main_pid

            # Elapsed uptime & fallback start time from ps (works on both Linux and macOS)
            if shutil.which("ps"):
                et_res = subprocess.run(
                    ["ps", "-o", "etime=", "-p", info["pid"]],
                    capture_output=True, text=True, timeout=5
                )
                if et_res.returncode == 0 and et_res.stdout.strip():
                    info["uptime"] = et_res.stdout.strip()
                if info["started_at"] == "—":
                    ls_res = subprocess.run(
                        ["ps", "-o", "lstart=", "-p", info["pid"]],
                        capture_output=True, text=True, timeout=5
                    )
                    if ls_res.returncode == 0 and ls_res.stdout.strip():
                        info["started_at"] = ls_res.stdout.strip()
        except Exception:
            pass
        return info

    up = get_uptime_info(service_name, has_systemctl)
    u1, u2, u3 = st.columns(3)
    with u1:
        state_display = "🟢 Active" if up["state"] == "active" else ("🟢 Running (local)" if up["state"] == "local" else f"🟡 {up['state']}")
        st.metric("Service Status", state_display)
    with u2:
        st.metric("Uptime", up["uptime"], help="Elapsed time since the current COCI process started (format: [DD-]HH:MM:SS)")
    with u3:
        st.metric("Process PID", up["pid"])

    st.caption(f"🕒 **Running since:** `{up['started_at']}`")

    if not has_systemctl:
        st.info("ℹ️ `systemctl` is not available on this machine (local macOS development). Restart control is active on your Linux server.")
    else:
        st.warning(
            f"**Caution:** Restarting `{service_name}` will terminate the current Streamlit process and let `systemd` "
            f"(`Restart=always`) automatically relaunch it (~5 seconds). Active sessions will briefly reconnect."
        )

        confirm_restart = st.checkbox(f"I understand and want to restart `{service_name}` now.", key="confirm_restart_chk")
        if st.button("🔄 Restart COCI Service", type="primary", disabled=not confirm_restart):
            import threading
            # Gracefully trigger a process exit after 1s so Streamlit flushes the message
            # and systemd (Restart=always) cleanly relaunches the service without needing sudo.
            threading.Timer(1.0, lambda: os._exit(0)).start()
            st.success(f"✅ Restart triggered! `{service_name}` is shutting down and `systemd` will bring it back up in ~5 seconds. Refresh this page shortly.")

    with st.expander("ℹ️ How Service Restart Works"):
        st.markdown(
            f"Because `{service_name}` is configured with `Restart=always` (`RestartSec=5`), clicking the button "
            f"exits the running Streamlit process cleanly and lets `systemd` automatically start a fresh instance "
            f"— no `sudo` or root privileges required."
        )

# ================= TAB 2: API QUOTAS & CREDITS =================
with tab_quotas:
    q_head_col, q_btn_col = st.columns([4, 1], vertical_alignment="center")
    with q_head_col:
        st.subheader("💳 API Quotas & Credits")
    with q_btn_col:
        if st.button("🔄 Refresh Quotas", key="btn_refresh_quotas", type="secondary", width="stretch"):
            st.rerun()

    with st.spinner("Checking OpenAlex quota and LLM API credits..."):
        openalex_res = check_openalex(config)
        llm_res = check_llm_api(config)

    q_col1, q_col2 = st.columns(2)

    # OpenAlex Quota Card
    with q_col1:
        with st.container(border=True):
            st.markdown("#### 🔬 OpenAlex Daily Quota")
            st.caption(f"API Key: `{openalex_res['masked_key']}`")

            limit = openalex_res["credits_limit"]
            used = openalex_res["credits_used"]
            remaining = openalex_res["credits_remaining"]
            reset_s = openalex_res["reset_seconds"]

            if limit is not None and remaining is not None:
                is_usd = openalex_res.get("is_usd") or (float(limit) <= 100.0)
                fmt = (lambda v: f"${float(v):,.3f}" if is_usd else f"{int(v):,}")

                m1, m2, m3 = st.columns(3)
                with m1:
                    st.metric("Remaining", fmt(remaining))
                with m2:
                    st.metric("Used Today", fmt(used) if used is not None else "—")
                with m3:
                    st.metric("Daily Limit", fmt(limit))

                if limit > 0:
                    pct_remaining = max(0.0, min(1.0, float(remaining) / float(limit)))
                    st.progress(pct_remaining, text=f"{pct_remaining * 100:.1f}% of daily quota remaining")

                if reset_s is not None:
                    st.caption(f"🕒 Quota resets in **{format_reset_from_seconds(reset_s)}**")
            elif openalex_res["status"] == "online":
                st.info("OpenAlex is online, but detailed quota headers were not returned for this key.")
                if openalex_res["raw_rate_limit"]:
                    with st.expander("Raw `/rate-limit` response"):
                        st.json(openalex_res["raw_rate_limit"])
            else:
                st.warning("Unable to retrieve OpenAlex quota while the API is unreachable or unauthorized.")

    # LLM API Credits Card
    with q_col2:
        with st.container(border=True):
            st.markdown(f"#### 🤖 {llm_res['provider']} API Credits")
            st.caption(f"Model: `{llm_res['model']}` &nbsp;•&nbsp; API Key: `{llm_res['masked_key']}`")

            if llm_res["status"] == "online" and llm_res["provider"] == "OpenRouter":
                has_key_limit = llm_res["limit"] is not None
                reset_period = (llm_res.get("limit_reset") or "").strip().lower()

                if has_key_limit:
                    if reset_period == "monthly":
                        used_val = llm_res.get("usage_monthly")
                        used_lbl = "Used This Month"
                        lim_lbl = "Monthly Limit"
                    elif reset_period == "weekly":
                        used_val = llm_res.get("usage_weekly")
                        used_lbl = "Used This Week"
                        lim_lbl = "Weekly Limit"
                    elif reset_period == "daily":
                        used_val = llm_res.get("usage_daily")
                        used_lbl = "Used Today"
                        lim_lbl = "Daily Limit"
                    else:
                        used_val = llm_res.get("usage")
                        used_lbl = "Key Used"
                        lim_lbl = "Key Limit"

                    if used_val is None and llm_res["limit_remaining"] is not None:
                        used_val = max(0.0, float(llm_res["limit"]) - float(llm_res["limit_remaining"]))

                    k1, k2, k3 = st.columns(3)
                    with k1:
                        rem_str = f"${float(llm_res['limit_remaining']):,.2f}" if llm_res["limit_remaining"] is not None else "—"
                        st.metric("Key Remaining", rem_str)
                    with k2:
                        use_str = f"${float(used_val):,.2f}" if used_val is not None else "—"
                        st.metric(used_lbl, use_str)
                    with k3:
                        st.metric(lim_lbl, f"${float(llm_res['limit']):,.2f}")

                    if float(llm_res["limit"]) > 0 and llm_res["limit_remaining"] is not None:
                        pct_k = max(0.0, min(1.0, float(llm_res["limit_remaining"]) / float(llm_res["limit"])))
                        reset_txt = f" of {reset_period} key limit remaining" if reset_period else " of key limit remaining"
                        st.progress(pct_k, text=f"{pct_k * 100:.1f}%{reset_txt}")

                    reset_info = format_openrouter_reset(reset_period)
                    meta_line = []
                    if reset_info:
                        meta_line.append(f"🕒 Quota resets in **{reset_info}**")
                    if llm_res.get("limit_reset"):
                        meta_line.append(f"Reset: **{str(llm_res['limit_reset']).capitalize()}**")
                    if llm_res["is_free_tier"] is not None:
                        meta_line.append("Tier: **Free**" if llm_res["is_free_tier"] else "Tier: **Paid**")
                    if meta_line:
                        st.caption(" &nbsp;•&nbsp; ".join(meta_line))

                    low_acct = llm_res.get("low_account_remaining")
                    if low_acct is not None:
                        allowance_lbl = f"{reset_period} allowance" if reset_period else "key allowance"
                        st.error(f"Actual amount left in account (${float(low_acct):,.2f}) is lower than or equal to the {allowance_lbl}.")
                else:
                    m1, m2, m3 = st.columns(3)
                    with m1:
                        st.metric("Key Remaining", "Unlimited")
                    with m2:
                        use_str = f"${float(llm_res['usage']):,.4f}" if llm_res["usage"] is not None else "—"
                        st.metric("Key Used", use_str)
                    with m3:
                        st.metric("Key Limit", "No Cap")

                    if llm_res["is_free_tier"] is not None:
                        tier_str = "Tier: **Free**" if llm_res["is_free_tier"] else "Tier: **Paid**"
                        st.caption(tier_str)
            elif llm_res["status"] == "online":
                st.info(
                    f"**{llm_res['provider']}** API key is valid and connected (`{llm_res['api_url']}`). "
                    "OpenAI does not expose billing balances via standard API keys — check your balance in the "
                    "[OpenAI Billing Dashboard](https://platform.openai.com/settings/organization/billing/overview)."
                )
            else:
                st.warning(llm_res["details"])

st.write("")
vis.render_footer()
