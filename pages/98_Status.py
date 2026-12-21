#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import time
import configparser
from pathlib import Path
from datetime import datetime, timezone

import streamlit as st
import requests
import pymongo

from classes.visualiser import ConferenceVisualiser, get_app_build_info
from classes.status_checks import check_openalex, check_llm_api

# Ensure configuration is loaded
if 'config' not in st.session_state:
    st.session_state['config'] = configparser.ConfigParser()
    st.session_state['config'].read('config.ini')

config = st.session_state['config']
vis = ConferenceVisualiser()


def check_page_change(page_name):
    if 'current_page' not in st.session_state:
        st.session_state['current_page'] = page_name
    elif st.session_state['current_page'] != page_name:
        st.session_state['current_page'] = page_name
        keys_to_clear = [
            'selected_event_id', 'selected_organiser_key',
            'search_mode', 'search_term',
            'org_search_mode', 'org_search_term',
            'selected_openalex_author', 'openalex_search_query'
        ]
        for key in keys_to_clear:
            if key in st.session_state:
                del st.session_state[key]


check_page_change("status")

st.set_page_config(
    layout="wide",
    page_title=f"System Status - {config['APP']['app_acronym']}",
    page_icon="🌐",
)

# Load CSS styles
vis.local('assets/css/bootstrap.min.css')
vis.local('assets/css/mycss.css')

with st.sidebar:
    vis.add_logo()


def check_mongodb(cfg) -> dict:
    storage_type = cfg.get('STORAGE', 'type', fallback='file').split('#')[0].split(';')[0].strip()
    uri = cfg.get('MONGODB', 'uri', fallback='mongodb://localhost:27017/')
    db_name = cfg.get('MONGODB', 'db_name', fallback='coci')
    dest_folder = cfg.get('FOLDERS', 'destination_folder', fallback='processed_cfps')

    result = {
        "name": "Database (MongoDB)",
        "storage_type": storage_type,
        "uri": uri,
        "db_name": db_name,
        "status": "unknown",
        "latency_ms": None,
        "details": "",
        "events_count": None,
        "index_count": None,
        "mongo_version": None,
        "local_json_count": None,
    }

    # Count local JSON files if folder exists
    local_dir = Path(dest_folder)
    if not local_dir.is_dir():
        alt = Path("service") / dest_folder
        if alt.is_dir():
            local_dir = alt
    if local_dir.is_dir():
        result["local_json_count"] = len(list(local_dir.glob("*.json")))

    if storage_type == "file":
        result["status"] = "disabled"
        result["details"] = f"Storage mode is set to 'file' (MongoDB disabled). Local folder has {result['local_json_count'] or 0} JSON files."
        return result

    t0 = time.perf_counter()
    try:
        client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=3000)
        info = client.server_info()
        db = client[db_name]
        events_count = db["events"].count_documents({})
        index_count = db["events_index"].count_documents({})
        latency = round((time.perf_counter() - t0) * 1000)

        result["status"] = "online"
        result["latency_ms"] = latency
        result["mongo_version"] = info.get("version", "unknown")
        result["events_count"] = events_count
        result["index_count"] = index_count
        result["details"] = f"Connected to '{db_name}' (v{result['mongo_version']}) — {events_count} events indexed."
    except Exception as e:
        result["status"] = "offline"
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        result["details"] = f"Connection failed: {e}"

    return result


def check_pubpeer() -> dict:
    result = {
        "name": "PubPeer API",
        "status": "unknown",
        "latency_ms": None,
        "details": "",
    }
    t0 = time.perf_counter()
    try:
        resp = requests.post(
            "https://pubpeer.com/v3/publications",
            json={"dois": ["10.1038/nature12373"], "devkey": "Zotero"},
            timeout=8,
        )
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        if resp.status_code == 200:
            result["status"] = "online"
            result["details"] = "PubPeer v3 publications endpoint is operational."
        else:
            result["status"] = "degraded" if resp.status_code < 500 else "offline"
            result["details"] = f"Returned HTTP {resp.status_code}."
    except Exception as e:
        result["status"] = "offline"
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        result["details"] = f"Request failed: {e}"
    return result


def check_retraction_watch() -> dict:
    result = {
        "name": "Retraction Watch (Crossref API)",
        "status": "unknown",
        "latency_ms": None,
        "details": "",
        "total_retractions": None,
    }
    t0 = time.perf_counter()
    try:
        resp = requests.get(
            "https://api.crossref.org/v1/works",
            params={"filter": "update-type:retraction", "rows": 1},
            timeout=8,
        )
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        if resp.status_code == 200:
            total = resp.json().get("message", {}).get("total-results")
            result["status"] = "online"
            result["total_retractions"] = total
            total_str = f" ({total:,} retraction records indexed)" if isinstance(total, int) else ""
            result["details"] = f"Crossref retraction feed is operational{total_str}."
        else:
            result["status"] = "degraded" if resp.status_code < 500 else "offline"
            result["details"] = f"Returned HTTP {resp.status_code}."
    except Exception as e:
        result["status"] = "offline"
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        result["details"] = f"Request failed: {e}"
    return result


def render_status_badge(status: str) -> str:
    if status == "online":
        return "🟢 **Operational**"
    elif status == "degraded":
        return "🟡 **Degraded / Limited**"
    elif status == "disabled":
        return "⚪ **Disabled**"
    return "🔴 **Offline / Error**"


# ----------------- PAGE LAYOUT -----------------
st.markdown("<div id='top' style='height: 40px;'></div>", unsafe_allow_html=True)

build_info = get_app_build_info()
version_badge = f"🏷️ **COCI v{build_info['version']}**"
if build_info.get("commit"):
    date_part = f" ({build_info['commit_date']})" if build_info.get("commit_date") else ""
    version_badge += f" · Commit `{build_info['commit']}`{date_part}"

head_col, btn_col = st.columns([4, 1], vertical_alignment="bottom")
with head_col:
    st.title("System Status")
    st.markdown("Live health checks for COCI's database and external scholarly APIs.")
    st.caption(version_badge)
with btn_col:
    if st.button("🔄 Refresh Status", type="primary", width="stretch"):
        st.cache_data.clear()
        st.rerun()

# Run all checks
with st.spinner("Checking system services..."):
    mongo_res = check_mongodb(config)
    openalex_res = check_openalex(config)
    llm_res = check_llm_api(config)
    pubpeer_res = check_pubpeer()
    rw_res = check_retraction_watch()

checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

# Overall Banner
all_services = [mongo_res, openalex_res, llm_res, pubpeer_res, rw_res]
active_services = [s for s in all_services if s["status"] != "disabled"]
offline_count = sum(1 for s in active_services if s["status"] == "offline")
degraded_count = sum(1 for s in active_services if s["status"] == "degraded")

if offline_count == 0 and degraded_count == 0:
    st.success(f"✅ **All Systems Operational** — Checked at {checked_at}")
elif offline_count == 0:
    st.warning(f"⚠️ **Partial Degradation** ({degraded_count} service limited) — Checked at {checked_at}")
else:
    st.error(f"🚨 **Service Disruption** ({offline_count} offline, {degraded_count} degraded) — Checked at {checked_at}")

st.divider()

# ----------------- 1. SERVICE HEALTH CARDS -----------------
st.subheader("📡 Service Connectivity")

row1 = st.columns(3)
row2 = st.columns(2)
cards = [
    (row1[0], mongo_res),
    (row1[1], openalex_res),
    (row1[2], llm_res),
    (row2[0], pubpeer_res),
    (row2[1], rw_res),
]

for col, svc in cards:
    with col:
        with st.container(border=True):
            st.markdown(f"#### {svc['name']}")
            latency_str = f" &nbsp;•&nbsp; ⏱️ `{svc['latency_ms']} ms`" if svc.get("latency_ms") is not None else ""
            st.markdown(f"{render_status_badge(svc['status'])}{latency_str}")
            st.caption(svc["details"])

st.write("")
vis.render_footer()
