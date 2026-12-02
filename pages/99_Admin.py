#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import time
import hmac
import hashlib
import shutil
import subprocess
import configparser
import pandas as pd
import pymongo
import streamlit as st
import streamlit.components.v1 as components

from classes.visualiser import CoreVisualiser
from classes.storage import merge_event_data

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
admin_password = config.get('ADMIN', 'password', fallback='').strip()
service_name = config.get('ADMIN', 'service_name', fallback='coci.service').strip() or 'coci.service'
try:
    _raw_hours = config.get('ADMIN', 'session_hours', fallback='24').split('#')[0].split(';')[0].strip()
    admin_session_hours = float(_raw_hours)
    if admin_session_hours <= 0:
        admin_session_hours = 24.0
except Exception:
    admin_session_hours = 24.0
admin_session_seconds = int(admin_session_hours * 3600)

ADMIN_COOKIE_NAME = "coci_admin_session"


def _make_admin_token(password: str, expires_ts: int) -> str:
    payload = str(expires_ts)
    sig = hmac.new(password.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def _verify_admin_token(token: str, password: str) -> int | None:
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    payload, sig = parts
    try:
        expires_ts = int(payload)
    except ValueError:
        return None
    if expires_ts <= int(time.time()):
        return None
    expected_sig = hmac.new(password.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected_sig):
        return expires_ts
    return None


if not admin_password or admin_password == 'CHANGE_ME_ADMIN_PASSWORD':
    st.title("🛠️ COCI Admin")
    st.warning(
        "⚠️ **Admin access is not configured yet.**\n\n"
        "Add an `[ADMIN]` section to your `config.ini` file with a strong password:\n"
        "```ini\n"
        "[ADMIN]\n"
        "password = your_strong_password_here\n"
        "service_name = coci.service\n"
        "session_hours = 24\n"
        "```"
    )
    vis.render_footer()
    st.stop()

if 'admin_authenticated' not in st.session_state:
    st.session_state['admin_authenticated'] = False

# Expire in-memory session if its deadline has passed
if st.session_state.get('admin_authenticated'):
    _exp = st.session_state.get('admin_session_expires', 0)
    if _exp and _exp <= int(time.time()):
        st.session_state['admin_authenticated'] = False
        st.session_state.pop('admin_session_expires', None)

# Check persistent signed cookie if not yet authenticated in this WebSocket session
_just_logged_out = st.session_state.pop('_admin_clear_cookie', False)
if not st.session_state['admin_authenticated'] and not _just_logged_out:
    try:
        _cookie_val = st.context.cookies.get(ADMIN_COOKIE_NAME, "")
    except Exception:
        _cookie_val = ""
    _valid_exp = _verify_admin_token(_cookie_val, admin_password)
    if _valid_exp is not None:
        st.session_state['admin_authenticated'] = True
        st.session_state['admin_session_expires'] = _valid_exp

if not st.session_state['admin_authenticated']:
    if _just_logged_out:
        components.html(
            f"""<script>
            try {{
                window.parent.document.cookie = "{ADMIN_COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax";
            }} catch (e) {{}}
            </script>""",
            height=0,
        )
    st.title("🔒 COCI Admin Login")
    col_l, col_m, col_r = st.columns([1, 2, 1])
    with col_m:
        with st.form("admin_login_form"):
            entered_pw = st.text_input("Admin Password", type="password", placeholder="Enter admin password")
            login_btn = st.form_submit_button("Sign In", type="primary", width="stretch")
        if login_btn:
            if hmac.compare_digest(entered_pw, admin_password):
                _exp_ts = int(time.time()) + admin_session_seconds
                st.session_state['admin_authenticated'] = True
                st.session_state['admin_session_expires'] = _exp_ts
                st.session_state['_admin_set_cookie'] = _make_admin_token(admin_password, _exp_ts)
                st.rerun()
            else:
                st.error("❌ Incorrect password.")
    vis.render_footer()
    st.stop()

# Persist signed session cookie in browser after successful sign-in
_pending_cookie = st.session_state.pop('_admin_set_cookie', None)
if _pending_cookie:
    components.html(
        f"""<script>
        try {{
            const secure = window.parent.location.protocol === 'https:' ? '; Secure' : '';
            window.parent.document.cookie = "{ADMIN_COOKIE_NAME}={_pending_cookie}; path=/; max-age={admin_session_seconds}; SameSite=Lax" + secure;
        }} catch (e) {{}}
        </script>""",
        height=0,
    )

# ----------------- AUTHENTICATED ADMIN DASHBOARD -----------------
head_col, logout_col = st.columns([5, 1], vertical_alignment="bottom")
with head_col:
    st.title("🛠️ COCI Administration")
    st.caption("Hidden administration panel for inspecting/deleting MongoDB records and managing the COCI server process.")
with logout_col:
    if st.button("🔒 Log Out", type="secondary", width="stretch"):
        st.session_state['admin_authenticated'] = False
        st.session_state.pop('admin_session_expires', None)
        st.session_state['_admin_clear_cookie'] = True
        st.rerun()

tab_db, tab_merge, tab_service = st.tabs([
    "**🗄️ Database Inspector & Delete**",
    "**🔗 Merge Two Events**",
    "**🔄 Service Control (Restart)**"
])

# ================= TAB 1: DATABASE INSPECTOR & DELETE =================
with tab_db:
    storage_type = config.get('STORAGE', 'type', fallback='file').split('#')[0].split(';')[0].strip()
    uri = config.get('MONGODB', 'uri', fallback='mongodb://localhost:27017/')
    db_name = config.get('MONGODB', 'db_name', fallback='coci')

    if storage_type not in ['mongodb', 'both']:
        st.warning(f"⚠️ MongoDB is currently disabled (`type = {storage_type}` in `config.ini`).")
    else:
        try:
            client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=3000)
            client.server_info()
            db = client[db_name]
        except Exception as e:
            st.error(f"❌ Could not connect to MongoDB at `{uri}`: {e}")
            db = None

        if db is not None:
            events_coll = db["events"]
            idx_coll = db["events_index"]

            all_docs = list(events_coll.find({}, {
                "_id": 1,
                "index": 1,
                "filenames": 1,
                "cfps": 1,
                "created_at": 1,
                "processed_at": 1,
                "processed.event_name": 1,
                "processed.conference_series": 1,
                "processed.year": 1,
                "processed.organisers": 1,
            }).sort([("_id", -1)]))

            m1, m2, m3, m_refresh = st.columns([2, 2, 2, 1], vertical_alignment="center")
            with m1:
                st.metric("Events (`events`)", len(all_docs))
            with m2:
                st.metric("Index Entries (`events_index`)", idx_coll.count_documents({}))
            with m3:
                st.metric("Database", db_name)
            with m_refresh:
                if st.button("🔄 Refresh", key="btn_refresh_db_inspector", type="secondary", width="stretch"):
                    st.cache_data.clear()
                    st.rerun()

            if not all_docs:
                st.info("No records found in the `events` collection.")
            else:
                # Filterable overview table
                filter_text = st.text_input("Filter records by ID, event name, series, year, or filename", placeholder="e.g. ESWC, 2027, 42...")
                rows = []
                for d in all_docs:
                    proc = d.get("processed", {})
                    doc_id = d.get("_id")
                    ev_name = str(proc.get("event_name") or "")
                    series = str(proc.get("conference_series") or "")
                    year = str(proc.get("year") or "")
                    fnames = d.get("filenames", [])
                    cfps_list = d.get("cfps", [])
                    orgs_list = proc.get("organisers", [])
                    proc_at = str(d.get("processed_at") or d.get("created_at") or "")[:19]

                    row_blob = f"{doc_id} {ev_name} {series} {year} {' '.join(fnames)}".lower()
                    if filter_text.strip() and filter_text.strip().lower() not in row_blob:
                        continue

                    rows.append({
                        "ID": doc_id,
                        "Event Name": ev_name,
                        "Series": series,
                        "Year": year,
                        "Filenames": ", ".join(fnames),
                        "CFPs": len(cfps_list) if isinstance(cfps_list, list) else (1 if cfps_list else 0),
                        "Organisers": len(orgs_list) if isinstance(orgs_list, list) else 0,
                        "Processed At": proc_at,
                    })

                st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

                st.divider()
                st.subheader("🔍 Inspect or Delete a Record")

                options_map = {
                    f"[{d['_id']}] {d.get('processed', {}).get('event_name', 'Unknown')} ({d.get('processed', {}).get('year', '')})": d["_id"]
                    for d in all_docs
                }
                selected_label = st.selectbox("Select an event record by ID", options=list(options_map.keys()))
                selected_id = options_map[selected_label]

                full_doc = events_coll.find_one({"_id": selected_id})
                idx_doc = idx_coll.find_one({"index": selected_id})

                if full_doc:
                    proc_doc = full_doc.get("processed", {})
                    llm_doc = full_doc.get("llm-output", {})
                    fnames = full_doc.get("filenames", [])
                    cfps_list = full_doc.get("cfps", [])
                    orgs_count = len(proc_doc.get("organisers", []))
                    cfps_count = len(cfps_list) if isinstance(cfps_list, list) else (1 if cfps_list else 0)

                    with st.expander("📄 `processed` JSON", expanded=False):
                        st.json(proc_doc)

                    with st.expander("🗂️ `events_index` & Provenance Metadata", expanded=False):
                        meta_view = {
                            "events_index": {k: str(v) if k == "_id" else v for k, v in (idx_doc or {}).items()},
                            "filenames": fnames,
                            "cfp_count": cfps_count,
                            "cfp_char_lengths": [len(str(c or "")) for c in cfps_list] if isinstance(cfps_list, list) else [],
                            "created_at": full_doc.get("created_at"),
                            "processed_at": full_doc.get("processed_at"),
                        }
                        st.json(meta_view)

                    with st.expander("🤖 Raw `llm-output` JSON", expanded=False):
                        st.json(llm_doc)

                    # Danger Zone: Delete with strict confirmation
                    st.markdown("---")
                    st.markdown("#### 🚨 Danger Zone — Delete Record")
                    st.error(
                        f"**Warning:** Deleting record **`_id = {selected_id}`** (**{proc_doc.get('event_name', 'Unknown')}**, "
                        f"Year: `{proc_doc.get('year', '—')}`, `{orgs_count}` organisers, `{cfps_count}` stored CFP(s)) "
                        f"will permanently remove it from **both** `events` and `events_index`. This action cannot be undone."
                    )

                    confirm_id_input = st.text_input(
                        f"Type `{selected_id}` to confirm permanent deletion:",
                        key=f"confirm_del_{selected_id}",
                        placeholder=str(selected_id)
                    )
                    del_disabled = (confirm_id_input.strip() != str(selected_id))

                    if st.button("🗑️ Permanently Delete Record", type="primary", disabled=del_disabled, key=f"btn_del_{selected_id}"):
                        res_ev = events_coll.delete_one({"_id": selected_id})
                        res_idx = idx_coll.delete_one({"index": selected_id})
                        st.cache_data.clear()
                        st.toast(
                            f"Deleted record {selected_id} (events: {res_ev.deleted_count}, events_index: {res_idx.deleted_count}).",
                            icon="🗑️",
                            duration=8
                        )
                        st.rerun()

# ================= TAB 2: MERGE TWO EVENTS =================
with tab_merge:
    st.subheader("🔗 Merge Two Events")
    st.markdown(
        "Combine a duplicate or track-specific **Source Event** into a **Target Event**. "
        "All organisers (track-aware), topics, external registry links, filenames, and Call for Papers texts are merged into the Target Event, "
        "and the Source Event is removed from both `events` and `events_index`."
    )
    st.info(
        "ℹ️ **Which metadata is kept?** The **Target Event** always takes precedence for `event_name`, `conference_series`, "
        "`event_acronym`, `year`, `location`, and `colocated_with` (Source only fills in fields that are empty in Target). "
        "Always choose the event with the **correct name/series** as **📥 Target**, and the duplicate/hallucinated one as **📤 Source**."
    )

    m_storage_type = config.get('STORAGE', 'type', fallback='file').split('#')[0].split(';')[0].strip()
    m_uri = config.get('MONGODB', 'uri', fallback='mongodb://localhost:27017/')
    m_db_name = config.get('MONGODB', 'db_name', fallback='coci')

    if m_storage_type not in ['mongodb', 'both']:
        st.warning(f"⚠️ MongoDB is currently disabled (`type = {m_storage_type}` in `config.ini`).")
    else:
        try:
            m_client = pymongo.MongoClient(m_uri, serverSelectionTimeoutMS=3000)
            m_client.server_info()
            m_db = m_client[m_db_name]
        except Exception as e:
            st.error(f"❌ Could not connect to MongoDB at `{m_uri}`: {e}")
            m_db = None

        if m_db is not None:
            m_events_coll = m_db["events"]
            m_idx_coll = m_db["events_index"]
            m_docs = list(m_events_coll.find({}, {
                "_id": 1,
                "filenames": 1,
                "cfps": 1,
                "processed.event_name": 1,
                "processed.conference_series": 1,
                "processed.year": 1,
                "processed.location": 1,
                "processed.organisers": 1,
            }).sort([("_id", -1)]))

            if len(m_docs) < 2:
                st.info("At least 2 events are needed in MongoDB to perform a merge.")
            else:
                m_options = {
                    f"[{d['_id']}] {d.get('processed', {}).get('event_name', 'Unknown')} ({d.get('processed', {}).get('year', '')}) — {len(d.get('processed', {}).get('organisers', []))} orgs": d["_id"]
                    for d in m_docs
                }
                opt_labels = list(m_options.keys())

                sel_col1, sel_col2 = st.columns(2)
                with sel_col1:
                    src_label = st.selectbox(
                        "📤 Source Event (will be merged & deleted)",
                        options=opt_labels,
                        index=0,
                        key="merge_src_select"
                    )
                with sel_col2:
                    tgt_label = st.selectbox(
                        "📥 Target Event (will be kept & enriched)",
                        options=opt_labels,
                        index=min(1, len(opt_labels) - 1),
                        key="merge_tgt_select"
                    )

                src_id = m_options[src_label]
                tgt_id = m_options[tgt_label]

                if src_id == tgt_id:
                    st.warning("⚠️ Please select two **different** events to merge.")
                else:
                    src_doc = m_events_coll.find_one({"_id": src_id})
                    tgt_doc = m_events_coll.find_one({"_id": tgt_id})

                    if src_doc and tgt_doc:
                        src_p = src_doc.get("processed", {})
                        tgt_p = tgt_doc.get("processed", {})

                        # Side-by-side preview
                        prev_col1, prev_col2 = st.columns(2)
                        with prev_col1:
                            with st.container(border=True):
                                st.markdown(f"##### 📤 Source `[_id = {src_id}]` *(will be deleted)*")
                                st.markdown(f"**Name:** {src_p.get('event_name', '—')}")
                                st.markdown(f"**Series:** {src_p.get('conference_series', '—')} | **Year:** {src_p.get('year', '—')}")
                                st.markdown(f"**Location:** {src_p.get('location', '—')}")
                                st.markdown(f"**Organisers:** {len(src_p.get('organisers', []))} | **CFPs:** {len(src_doc.get('cfps', []))}")
                                st.caption(f"Files: {', '.join(src_doc.get('filenames', []))}")
                        with prev_col2:
                            with st.container(border=True):
                                st.markdown(f"##### 📥 Target `[_id = {tgt_id}]` *(will be kept)*")
                                st.markdown(f"**Name:** {tgt_p.get('event_name', '—')}")
                                st.markdown(f"**Series:** {tgt_p.get('conference_series', '—')} | **Year:** {tgt_p.get('year', '—')}")
                                st.markdown(f"**Location:** {tgt_p.get('location', '—')}")
                                st.markdown(f"**Organisers:** {len(tgt_p.get('organisers', []))} | **CFPs:** {len(tgt_doc.get('cfps', []))}")
                                st.caption(f"Files: {', '.join(tgt_doc.get('filenames', []))}")

                        st.warning(
                            f"**Confirm Merge:** This will merge all organisers, topics, external links, and CFPs from "
                            f"**`[{src_id}] {src_p.get('event_name', '')}`** into **`[{tgt_id}] {tgt_p.get('event_name', '')}`**, "
                            f"and permanently delete **`[{src_id}]`**."
                        )

                        confirm_merge = st.checkbox(
                            f"I confirm merging [{src_id}] into [{tgt_id}] and deleting [{src_id}].",
                            key=f"confirm_merge_{src_id}_{tgt_id}"
                        )

                        if st.button("🔗 Merge Source into Target", type="primary", disabled=not confirm_merge):
                            import datetime
                            now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

                            merged_processed = merge_event_data(tgt_doc.get("processed", {}), src_doc.get("processed", {}))
                            merged_llm = merge_event_data(tgt_doc.get("llm-output", {}), src_doc.get("llm-output", {}))

                            # Merge parallel filenames & cfps arrays while preserving all distinct CFPs
                            tgt_fnames = list(tgt_doc.get("filenames", []))
                            tgt_cfps = list(tgt_doc.get("cfps", [])) if isinstance(tgt_doc.get("cfps"), list) else []
                            while len(tgt_cfps) < len(tgt_fnames):
                                tgt_cfps.append("")

                            src_fnames = list(src_doc.get("filenames", []))
                            src_cfps = list(src_doc.get("cfps", [])) if isinstance(src_doc.get("cfps"), list) else []
                            while len(src_cfps) < len(src_fnames):
                                src_cfps.append("")

                            for sf, sc in zip(src_fnames, src_cfps):
                                norm_sc = " ".join(str(sc or "").split())
                                already_present = bool(norm_sc) and any(
                                    " ".join(str(tc or "").split()) == norm_sc for tc in tgt_cfps
                                )
                                if already_present:
                                    continue
                                unique_sf = sf
                                if unique_sf in tgt_fnames:
                                    counter = 2
                                    while f"{sf}_{counter}" in tgt_fnames:
                                        counter += 1
                                    unique_sf = f"{sf}_{counter}"
                                tgt_fnames.append(unique_sf)
                                tgt_cfps.append(sc)

                            m_events_coll.replace_one(
                                {"_id": tgt_id},
                                {
                                    "_id": tgt_id,
                                    "index": tgt_id,
                                    "filenames": tgt_fnames,
                                    "cfps": tgt_cfps,
                                    "llm-output": merged_llm,
                                    "processed": merged_processed,
                                    "created_at": tgt_doc.get("created_at") or now_iso,
                                    "processed_at": now_iso,
                                }
                            )
                            m_events_coll.delete_one({"_id": src_id})
                            m_idx_coll.delete_one({"index": src_id})
                            st.cache_data.clear()
                            st.toast(
                                f"Merged [{src_id}] into [{tgt_id}] ({merged_processed.get('event_name', '')}) and removed [{src_id}]!",
                                icon="🔗",
                                duration=8
                            )
                            st.rerun()

# ================= TAB 3: SERVICE CONTROL (RESTART) =================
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

st.write("")
vis.render_footer()
