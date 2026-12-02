#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
os.environ['FAISS_OPT_LEVEL'] = ''  # do this BEFORE importing any faiss library

import streamlit as st
import configparser
import random
import pymongo
from rapidfuzz import fuzz
from pathlib import Path

from classes.visualiser import ConferenceVisualiser
from classes.conference import Conference
from classes.storage import ConferenceStorage, normalize_event_title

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
            'selected_event_id', 'selected_series', 'selected_colocated', 'selected_organiser_key',
            'search_mode', 'search_term',
            'org_search_mode', 'org_search_term',
            'selected_openalex_author', 'openalex_search_query'
        ]
        for key in keys_to_clear:
            if key in st.session_state:
                del st.session_state[key]

check_page_change("explore_events")

# Page configuration
st.set_page_config(
    layout="wide",
    page_title=f"Explore Events - {config['APP']['app_acronym']}",
    page_icon="🌐",
)

# Load CSS resources
vis.local('assets/css/bootstrap.min.css')
vis.local('assets/css/mycss.css')

with st.sidebar:
    vis.add_logo()

# Check storage settings to ensure MongoDB is enabled
storage_type = config.get('STORAGE', 'type', fallback='file')
storage_type = storage_type.split('#')[0].split(';')[0].strip()

if storage_type not in ['mongodb', 'both']:
    st.warning("⚠️ The **Explore Events** search page requires MongoDB to be active. Please enable it by setting `type = mongodb` or `type = both` in the `[STORAGE]` section of your `config.ini` file.")
    vis.render_footer()
    st.stop()

# Connect to MongoDB
uri = config.get('MONGODB', 'uri', fallback='mongodb://localhost:27017/')
db_name = config.get('MONGODB', 'db_name', fallback='coci')

try:
    client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=2000)
    client.server_info()  # Triggers exception if connection fails
    db = client[db_name]
except Exception as e:
    st.error(f"❌ Failed to connect to the MongoDB server. Please verify that your MongoDB service is running on `{uri}`. Error details: {e}")
    vis.render_footer()
    st.stop()

@st.cache_data(ttl=60)
def get_all_series(mongo_uri, database_name):
    agg_client = pymongo.MongoClient(mongo_uri)
    agg_db = agg_client[database_name]
    docs = list(agg_db["events"].find({}, {
        "_id": 1,
        "index": 1,
        "created_at": 1,
        "processed.event_name": 1,
        "processed.event_acronym": 1,
        "processed.conference_series": 1,
        "processed.colocated_with": 1,
        "processed.year": 1,
        "processed.location": 1,
    }))

    series_map = {}
    all_ev_infos = []
    for d in docs:
        proc = d.get("processed", {})
        idx = d.get("index") or d.get("_id")
        raw_series = str(proc.get("conference_series") or "").strip()
        ev_info = {
            "index": idx,
            "event_name": str(proc.get("event_name") or "Unknown Event").strip(),
            "event_acronym": str(proc.get("event_acronym") or "").strip(),
            "conference_series": raw_series,
            "colocated_with": str(proc.get("colocated_with") or "").strip(),
            "year": str(proc.get("year") or "").strip(),
            "location": str(proc.get("location") or "").strip(),
            "created_at": str(d.get("created_at") or ""),
        }
        all_ev_infos.append(ev_info)

        if not raw_series:
            continue
        norm_key = normalize_event_title(raw_series) or raw_series.lower()
        if norm_key not in series_map:
            series_map[norm_key] = {
                "norm_key": norm_key,
                "series_name": raw_series,
                "events": [ev_info],
                "satellites": [],
                "acronyms": set(),
                "latest_created": ev_info["created_at"],
                "latest_index": idx if isinstance(idx, int) else 0,
            }
        else:
            entry = series_map[norm_key]
            entry["events"].append(ev_info)
            if ev_info["created_at"] > entry["latest_created"]:
                entry["latest_created"] = ev_info["created_at"]
            if isinstance(idx, int) and idx > entry["latest_index"]:
                entry["latest_index"] = idx

        acr = normalize_event_title(ev_info["event_acronym"])
        if acr:
            series_map[norm_key]["acronyms"].add(acr)

    # Link satellite / co-located events to their parent conference series
    for ev in all_ev_infos:
        coloc_raw = ev["colocated_with"]
        if not coloc_raw:
            continue
        norm_coloc = normalize_event_title(coloc_raw) or coloc_raw.lower()
        if not norm_coloc:
            continue
        for entry in series_map.values():
            # Skip if this event is already a main edition of this series
            if any(e["index"] == ev["index"] for e in entry["events"]):
                continue
            matched = (
                norm_coloc == entry["norm_key"]
                or norm_coloc in entry["acronyms"]
                or (len(entry["norm_key"]) >= 6 and entry["norm_key"] in norm_coloc)
            )
            if matched:
                entry["satellites"].append(ev)

    series_list = []
    for entry in series_map.values():
        entry["events"].sort(key=lambda e: (e["year"], e["index"]), reverse=True)
        entry["satellites"].sort(key=lambda e: (e["year"], e["index"]), reverse=True)
        years = sorted({e["year"] for e in entry["events"] if e["year"]})
        entry["years"] = years
        entry["acronyms"] = sorted(entry["acronyms"])
        series_list.append(entry)
    return series_list


# Support direct deep-linking to a specific event by ID (e.g. ?event_id=42 from Batch Upload)
param_event_id = st.query_params.get("event_id", "")
if param_event_id and 'selected_event_id' not in st.session_state:
    try:
        st.session_state['selected_event_id'] = int(param_event_id)
    except ValueError:
        pass

# Support direct deep-linking to a co-located target (searches both conference series and event names)
param_colocated = st.query_params.get("colocated", "")
if param_colocated and 'selected_colocated' not in st.session_state and 'selected_event_id' not in st.session_state:
    st.session_state['selected_colocated'] = param_colocated

# Support direct deep-linking to a conference series via query parameter (e.g. ?series=European+Semantic+Web+Conference)
param_series = st.query_params.get("series", "")
if param_series and 'selected_series' not in st.session_state and 'selected_event_id' not in st.session_state:
    st.session_state['selected_series'] = param_series


# ----------------- LEVEL 1: EVENT DETAILS VIEW -----------------
if 'selected_event_id' in st.session_state:
    selected_id = st.session_state['selected_event_id']
    event_doc = db["events"].find_one({"_id": selected_id})
    if 'selected_colocated' in st.session_state:
        back_label = "← Back to co-located events"
    elif 'selected_series' in st.session_state:
        back_label = "← Back to conference series"
    else:
        back_label = "← Back to search results"

    if not event_doc:
        st.error(f"Event with ID {selected_id} not found in the database.")
        if st.button(back_label):
            del st.session_state['selected_event_id']
            if "event_id" in st.query_params:
                del st.query_params["event_id"]
            st.rerun()
    else:
        if st.button(back_label, type="secondary"):
            del st.session_state['selected_event_id']
            if "event_id" in st.query_params:
                del st.query_params["event_id"]
            st.rerun()

        st.divider()
        conf = Conference.from_dict(event_doc.get("processed", {}))
        dest_folder = config.get('FOLDERS', 'destination_folder', fallback='processed_cfps')
        storage = ConferenceStorage(dest_folder)
        filenames = event_doc.get("filenames", [])
        filename = filenames[0] if filenames else f"event_{selected_id}"

        # Check if there is a CFP text saved
        cfps = event_doc.get("cfps", [])

        cfp_text = ""
        if isinstance(cfps, list):
            try:
                idx = filenames.index(filename)
                if idx < len(cfps):
                    cfp_text = cfps[idx]
            except ValueError:
                if cfps:
                    cfp_text = cfps[0]
        elif isinstance(cfps, dict):
            cfp_text = cfps.get(filename, "")
            if not cfp_text and cfps:
                cfp_text = next(iter(cfps.values()))

        processed_at = event_doc.get("processed_at") or event_doc.get("created_at")

        tab1, tab2 = st.tabs(["**Results**", "**Read Call for Papers**"])
        with tab1:
            vis.display_main(conf, filename, storage)
        with tab2:
            vis.display_cfp_tab(
                cfp_text,
                filename,
                storage,
                processed_at=processed_at,
                all_cfps=cfps if isinstance(cfps, list) else None,
                all_filenames=filenames if isinstance(filenames, list) else None
            )

# ----------------- LEVEL 2A: CO-LOCATED EVENT / SERIES VIEW -----------------
elif 'selected_colocated' in st.session_state:
    import re as _re
    coloc_query = str(st.session_state['selected_colocated']).strip()
    year_match = _re.search(r"\b(?:19|20)\d{2}\b", coloc_query)
    target_year = year_match.group(0) if year_match else ""
    norm_q = normalize_event_title(coloc_query) or coloc_query.lower()

    if st.button("← Back to search results", type="secondary"):
        del st.session_state['selected_colocated']
        if "colocated" in st.query_params:
            del st.query_params["colocated"]
        st.rerun()

    st.divider()

    # Search across both conference_series and event_name / event_acronym
    all_docs = list(db["events"].find({}, {
        "_id": 1,
        "index": 1,
        "processed.event_name": 1,
        "processed.event_acronym": 1,
        "processed.conference_series": 1,
        "processed.colocated_with": 1,
        "processed.year": 1,
        "processed.location": 1,
    }))

    main_events = []
    matched_series_keys = set()
    matched_acronyms = set()
    resolved_title = coloc_query

    for d in all_docs:
        proc = d.get("processed", {})
        idx = d.get("index") or d.get("_id")
        ev_name = str(proc.get("event_name") or "Unknown Event").strip()
        ev_acr = str(proc.get("event_acronym") or "").strip()
        ev_series = str(proc.get("conference_series") or "").strip()
        ev_coloc = str(proc.get("colocated_with") or "").strip()
        ev_year = str(proc.get("year") or "").strip()
        ev_loc = str(proc.get("location") or "").strip()

        norm_name = normalize_event_title(ev_name)
        norm_series = normalize_event_title(ev_series)
        norm_acr = normalize_event_title(ev_acr)

        is_main_match = (
            (norm_q and norm_name and norm_q == norm_name)
            or (norm_q and norm_series and norm_q == norm_series)
            or (norm_q and norm_acr and norm_q == norm_acr)
            or coloc_query.lower() == ev_name.lower()
            or coloc_query.lower() == ev_series.lower()
        )

        # Avoid counting a satellite workshop as the parent main event if it is co-located with this query
        if is_main_match and not ev_coloc:
            ev_obj = {
                "index": idx,
                "event_name": ev_name,
                "conference_series": ev_series,
                "year": ev_year,
                "location": ev_loc,
            }
            main_events.append(ev_obj)
            if norm_series:
                matched_series_keys.add(norm_series)
            if norm_name:
                matched_series_keys.add(norm_name)
            if norm_acr:
                matched_acronyms.add(norm_acr)
            if ev_series and resolved_title == coloc_query:
                resolved_title = ev_series

    # If a specific year was part of coloc_query (e.g. "ESWC 2025") and matching edition(s) exist, sort them first
    main_events.sort(key=lambda e: (e["year"] == target_year if target_year else False, e["year"], e["index"]), reverse=True)
    main_ids = {e["index"] for e in main_events}

    # Find all co-located / satellite events matching either the query or the resolved conference series/acronyms
    satellites = []
    for d in all_docs:
        idx = d.get("index") or d.get("_id")
        if idx in main_ids:
            continue
        proc = d.get("processed", {})
        ev_coloc = str(proc.get("colocated_with") or "").strip()
        if not ev_coloc:
            continue
        norm_c = normalize_event_title(ev_coloc) or ev_coloc.lower()
        sat_matches = (
            norm_c == norm_q
            or ev_coloc.lower() == coloc_query.lower()
            or (norm_c in matched_series_keys)
            or (norm_c in matched_acronyms)
            or (len(norm_q) >= 6 and norm_q in norm_c)
            or any(len(k) >= 6 and k in norm_c for k in matched_series_keys)
        )
        if sat_matches:
            satellites.append({
                "index": idx,
                "event_name": str(proc.get("event_name") or "Unknown Event").strip(),
                "colocated_with": ev_coloc,
                "year": str(proc.get("year") or "").strip(),
                "location": str(proc.get("location") or "").strip(),
            })

    satellites.sort(key=lambda e: (e["year"] == target_year if target_year else False, e["year"], e["index"]), reverse=True)

    st.title(f"📚 {resolved_title}")
    if resolved_title.lower() != coloc_query.lower():
        st.caption(f"Matched from co-located reference: `{coloc_query}`")

    # Section 1: Matching Conference Event(s)
    if main_events:
        ed_label = "event" if len(main_events) == 1 else "events"
        st.markdown(f"Found **{len(main_events)}** matching conference {ed_label}:")
        st.write("")
        for ev in main_events:
            with st.container(border=True):
                info_col, btn_col = st.columns([5, 1], vertical_alignment="center")
                with info_col:
                    st.markdown(f"#### {ev['event_name']}")
                    meta_parts = [f"**ID / Index**: {ev['index']}"]
                    if ev["year"]:
                        meta_parts.append(f"**Year**: {ev['year']}")
                    if ev["location"]:
                        meta_parts.append(f"📍 {ev['location']}")
                    st.markdown(" | ".join(meta_parts))
                with btn_col:
                    if st.button("View Event", key=f"coloc_main_ev_{ev['index']}", type="primary", width="stretch"):
                        st.session_state['selected_event_id'] = ev["index"]
                        st.rerun()
    else:
        st.info(f"No main conference record matching **{coloc_query}** was found in the database yet.")

    # Section 2: All Co-located / Satellite Events
    if satellites:
        st.divider()
        sat_label = "co-located event" if len(satellites) == 1 else "co-located events"
        st.subheader(f"🛰️ Co-located / Satellite Events ({len(satellites)})")
        st.markdown(f"Found **{len(satellites)}** {sat_label}:")
        st.write("")
        for sat in satellites:
            with st.container(border=True):
                info_col, btn_col = st.columns([5, 1], vertical_alignment="center")
                with info_col:
                    st.markdown(f"#### {sat['event_name']}")
                    meta_parts = [f"**Co-located with**: {sat['colocated_with']}", f"**ID / Index**: {sat['index']}"]
                    if sat["year"]:
                        meta_parts.append(f"**Year**: {sat['year']}")
                    if sat["location"]:
                        meta_parts.append(f"📍 {sat['location']}")
                    st.markdown(" | ".join(meta_parts))
                with btn_col:
                    if st.button("View Event", key=f"coloc_sat_ev_{sat['index']}", type="primary", width="stretch"):
                        st.session_state['selected_event_id'] = sat["index"]
                        st.rerun()

# ----------------- LEVEL 2B: CONFERENCE SERIES VIEW -----------------
elif 'selected_series' in st.session_state:
    selected_series_query = str(st.session_state['selected_series']).strip()
    all_series = get_all_series(uri, db_name)
    norm_q = normalize_event_title(selected_series_query) or selected_series_query.lower()

    series_obj = next(
        (s for s in all_series if s["norm_key"] == norm_q or s["series_name"].lower() == selected_series_query.lower()),
        None
    )
    if not series_obj and norm_q:
        # Fallback for co-located links that use an acronym (e.g. "ESWC 2025" -> "eswc")
        series_obj = next(
            (s for s in all_series if norm_q in s.get("acronyms", [])),
            None
        )

    if st.button("← Back to search results", type="secondary"):
        del st.session_state['selected_series']
        if "series" in st.query_params:
            del st.query_params["series"]
        st.rerun()

    st.divider()
    if not series_obj:
        st.title(f"📚 {selected_series_query}")
        st.info("No events found in the database for this conference series.")
    else:
        st.title(f"📚 {series_obj['series_name']}")
        editions = series_obj["events"]
        years = series_obj["years"]
        year_span = f" ({years[0]} – {years[-1]})" if len(years) > 1 else (f" ({years[0]})" if years else "")
        ed_label = "edition" if len(editions) == 1 else "editions"
        st.markdown(f"Found **{len(editions)}** {ed_label} in this conference series{year_span}:")
        st.write("")

        for ev in editions:
            idx = ev["index"]
            name = ev["event_name"]
            year = ev["year"]
            loc = ev["location"]
            with st.container(border=True):
                info_col, btn_col = st.columns([5, 1], vertical_alignment="center")
                with info_col:
                    st.markdown(f"#### {name}")
                    meta_parts = [f"**ID / Index**: {idx}"]
                    if year:
                        meta_parts.append(f"**Year**: {year}")
                    if loc:
                        meta_parts.append(f"📍 {loc}")
                    st.markdown(" | ".join(meta_parts))
                with btn_col:
                    if st.button("View Event", key=f"series_view_ev_{idx}", type="primary", width="stretch"):
                        st.session_state['selected_event_id'] = idx
                        st.rerun()

        satellites = series_obj.get("satellites", [])
        if satellites:
            st.divider()
            sat_label = "satellite event" if len(satellites) == 1 else "satellite events"
            st.subheader(f"🛰️ Co-located / Satellite Events ({len(satellites)})")
            st.markdown(f"Found **{len(satellites)}** {sat_label} co-located with this conference series:")
            st.write("")

            for sat in satellites:
                s_idx = sat["index"]
                s_name = sat["event_name"]
                s_year = sat["year"]
                s_loc = sat["location"]
                s_coloc = sat["colocated_with"]
                with st.container(border=True):
                    info_col, btn_col = st.columns([5, 1], vertical_alignment="center")
                    with info_col:
                        st.markdown(f"#### {s_name}")
                        meta_parts = [f"**Co-located with**: {s_coloc}", f"**ID / Index**: {s_idx}"]
                        if s_year:
                            meta_parts.append(f"**Year**: {s_year}")
                        if s_loc:
                            meta_parts.append(f"📍 {s_loc}")
                        st.markdown(" | ".join(meta_parts))
                    with btn_col:
                        if st.button("View Event", key=f"series_view_sat_{s_idx}", type="primary", width="stretch"):
                            st.session_state['selected_event_id'] = s_idx
                            st.rerun()

# ------------------ LEVEL 3: LIST & SEARCH VIEW ------------------
else:
    st.markdown("<div id='top' style='height: 40px;'></div>", unsafe_allow_html=True)
    st.title("Explore Events in COCI")
    st.markdown("Browse by **Conference Events** or **Conference Series** — search by keyword, click **Show recently added**, or **I'm feeling lucky**.")

    # Style "Show recently added" button in COCI Explore Events teal (#1e6b60)
    st.markdown(
        """
        <style>
        .st-key-btn_show_recent button {
            background-color: #1e6b60 !important;
            color: #ffffff !important;
            border: 1px solid #1e6b60 !important;
        }
        .st-key-btn_show_recent button:hover {
            background-color: #16534a !important;
            border-color: #16534a !important;
            color: #ffffff !important;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # Centered Search controls
    col1, col2, col3 = st.columns([1, 3, 1])
    with col2:
        explore_scope = st.radio(
            "Browse by",
            options=["Conference Events", "Conference Series"],
            horizontal=True,
            key="explore_scope_radio",
            label_visibility="collapsed"
        )

        # Reset active search mode when switching between Events and Series
        if st.session_state.get("last_explore_scope") != explore_scope:
            st.session_state["last_explore_scope"] = explore_scope
            st.session_state["search_mode"] = None
            st.session_state["search_term"] = ""

        placeholder_txt = "e.g. Semantic Web ..." if explore_scope == "Conference Events" else "e.g. European Semantic Web Conference ..."
        search_query = st.text_input("Search events", placeholder=placeholder_txt, label_visibility="collapsed")

        btn_col1, btn_col2, btn_col3 = st.columns([1, 1, 1])
        with btn_col1:
            search_clicked = st.button("Search", width="stretch", type="primary")
        with btn_col2:
            recent_clicked = st.button("Show recently added", key="btn_show_recent", width="stretch")
        with btn_col3:
            lucky_clicked = st.button("I'm feeling lucky", width="stretch")

    # Manage search states in session_state so results persist during interactions
    if 'search_mode' not in st.session_state:
        st.session_state['search_mode'] = None
    if 'search_term' not in st.session_state:
        st.session_state['search_term'] = ''

    if search_clicked:
        st.session_state['search_mode'] = 'search'
        st.session_state['search_term'] = search_query.strip()
    elif recent_clicked:
        st.session_state['search_mode'] = 'recent'
        st.session_state['search_term'] = ''
    elif lucky_clicked:
        st.session_state['search_mode'] = 'lucky'
        st.session_state['search_term'] = ''
        if explore_scope == "Conference Events":
            st.session_state['lucky_results'] = list(db["events_index"].aggregate([{"$sample": {"size": 10}}]))
        else:
            all_s = get_all_series(uri, db_name)
            st.session_state['lucky_series_results'] = random.sample(all_s, min(10, len(all_s)))

    mode = st.session_state.get('search_mode')
    results = []

    if explore_scope == "Conference Series":
        all_series = get_all_series(uri, db_name)
        series_results = []

        if mode == 'recent':
            series_results = sorted(all_series, key=lambda s: (s["latest_created"], s["latest_index"]), reverse=True)[:10]
            st.subheader("Most recently added conference series")
        elif mode == 'lucky':
            series_results = st.session_state.get('lucky_series_results') or random.sample(all_series, min(10, len(all_series)))
            st.subheader("Random conference series from the database")
        elif mode == 'search':
            query = st.session_state.get('search_term', '').strip()
            if not query:
                st.warning("Please enter a query in the search box first.")
            else:
                matched_series = []
                for s in all_series:
                    score = fuzz.WRatio(query.lower(), s["series_name"].lower())
                    if score >= 60:
                        matched_series.append({**s, "similarity": score})
                matched_series.sort(key=lambda x: (x.get("similarity", 0), len(x.get("events", []))), reverse=True)
                series_results = matched_series
                st.subheader(f"Conference series matching '{query}' ({len(series_results)} matches)")

        if mode in ('recent', 'lucky') or (mode == 'search' and st.session_state.get('search_term', '').strip()):
            if not series_results:
                st.info("No matching conference series found in the database.")
            else:
                for s in series_results:
                    s_name = s["series_name"]
                    s_key = s["norm_key"]
                    n_editions = len(s["events"])
                    ed_lbl = "event" if n_editions == 1 else "events"
                    years = s.get("years", [])
                    year_span = f"{years[0]} – {years[-1]}" if len(years) > 1 else (years[0] if years else "—")
                    sim_badge = f" :blue-badge[Match score: {s['similarity']:.1f}%]" if "similarity" in s else ""

                    n_sats = len(s.get("satellites", []))
                    sat_str = f" | **Satellite events**: {n_sats}" if n_sats > 0 else ""

                    with st.container(border=True):
                        info_col, btn_col = st.columns([5, 1], vertical_alignment="center")
                        with info_col:
                            st.markdown(f"#### 📚 {s_name}{sim_badge}")
                            st.markdown(f"**Events in database**: {n_editions} {ed_lbl}{sat_str} | **Years**: {year_span}")
                        with btn_col:
                            if st.button("View Series", key=f"view_series_btn_{s_key}", type="primary", width="stretch"):
                                st.session_state['selected_series'] = s_name
                                st.rerun()
    else:
        if mode == 'recent':
            recent_docs = list(db["events"].find({}, {
                "_id": 1,
                "index": 1,
                "processed.event_name": 1,
                "processed.conference_series": 1,
                "processed.year": 1,
                "created_at": 1,
                "processed_at": 1
            }).sort([("created_at", -1), ("index", -1)]).limit(10))
            results = [
                {
                    "index": d.get("index") or d.get("_id"),
                    "event_name": d.get("processed", {}).get("event_name", "Unknown Event"),
                    "conference_series": d.get("processed", {}).get("conference_series", ""),
                    "year": d.get("processed", {}).get("year", ""),
                }
                for d in recent_docs
            ]
            st.subheader("Most recently added events")
        elif mode == 'lucky':
            results = st.session_state.get('lucky_results') or list(db["events_index"].aggregate([{"$sample": {"size": 10}}]))
            st.subheader("Random events from the database")
        elif mode == 'search':
            query = st.session_state.get('search_term', '').strip()
            if not query:
                st.warning("Please enter a query in the search box first.")
            else:
                # Load event records to search by topics in addition to name and series
                all_events = list(db["events"].find({}, {
                    "_id": 1,
                    "index": 1,
                    "processed.event_name": 1,
                    "processed.event_acronym": 1,
                    "processed.conference_series": 1,
                    "processed.year": 1,
                    "processed.topics": 1
                }))
                matched = []

                for doc in all_events:
                    processed = doc.get("processed", {})
                    name = processed.get("event_name", "")
                    acronym = processed.get("event_acronym", "")
                    series = processed.get("conference_series", "")
                    year = processed.get("year", "")
                    topics = processed.get("topics", [])
                    idx = doc.get("index") or doc.get("_id")

                    # Check fuzzy similarities
                    name_score = fuzz.WRatio(query.lower(), name.lower())
                    acronym_score = fuzz.WRatio(query.lower(), acronym.lower())
                    series_score = fuzz.WRatio(query.lower(), series.lower())

                    # Check topics similarities
                    topic_score = 0
                    best_topic = ""
                    for t in topics:
                        t_score = fuzz.WRatio(query.lower(), t.lower())
                        if t_score > topic_score:
                            topic_score = t_score
                            best_topic = t

                    max_score = max(name_score, acronym_score, series_score, topic_score)

                    if max_score >= 60:  # Relevancy threshold (stricter 60% match score)
                        match_reason = ""
                        if max_score == topic_score and topic_score > 70:
                            match_reason = f"Matched topic: *'{best_topic}'*"

                        matched.append({
                            "index": idx,
                            "event_name": name,
                            "event_acronym": acronym,
                            "conference_series": series,
                            "year": year,
                            "similarity": max_score,
                            "match_reason": match_reason
                        })

                # Sort by similarity score descending, and then by Index ID descending
                matched.sort(key=lambda x: (x.get("similarity", 0), x.get("index", 0)), reverse=True)
                results = matched

                res_head_col, add_btn_col = st.columns([5, 4], vertical_alignment="bottom")
                with res_head_col:
                    st.subheader(f"Search results for '{query}' ({len(results)} matches)")
                with add_btn_col:
                    st.markdown(
                        """
                        <div style="display: flex; justify-content: flex-end; align-items: center; gap: 10px; margin-bottom: 8px;">
                          <span style="color: #666; font-size: 14px;">Did not find the event of your interest?</span>
                          <a href="Add_Events" target="_self" style="
                            background-color: #183642;
                            color: #ffffff !important;
                            padding: 6px 14px;
                            border-radius: 6px;
                            text-decoration: none;
                            font-weight: 500;
                            font-size: 13.5px;
                            display: inline-block;
                            white-space: nowrap;
                          ">
                            <span style="color: #ffffff; font-weight: bold; margin-right: 4px;">+</span><span style="color: #ffffff;">Add Event</span>
                          </a>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

        # Display list of events
        if mode in ('recent', 'lucky') or (mode == 'search' and st.session_state.get('search_term', '').strip()):
            if not results:
                with st.container(border=True):
                    st.info("No matching events found in the database.")
                    st.markdown(
                        """
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 10px;">
                          <span style="color: #555; font-size: 14.5px;">Did not find the event of your interest?</span>
                          <a href="Add_Events" target="_self" style="
                            background-color: #183642;
                            color: #ffffff !important;
                            padding: 6px 16px;
                            border-radius: 6px;
                            text-decoration: none;
                            font-weight: 500;
                            font-size: 14px;
                            display: inline-block;
                          ">
                            <span style="color: #ffffff; font-weight: bold; margin-right: 4px;">+</span><span style="color: #ffffff;">Add Event</span>
                          </a>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
            else:
                for doc in results:
                    idx = doc["index"]
                    name = doc.get("event_name", "Unknown Event")
                    year = doc.get("year", "")
                    series = doc.get("conference_series", "")
                    match_reason = doc.get("match_reason", "")

                    similarity_badge = ""
                    if "similarity" in doc:
                        similarity_badge = f" :blue-badge[Match score: {doc['similarity']:.1f}%]"

                    with st.container(border=True):
                        info_col, btn_col = st.columns([5, 1], vertical_alignment="center")
                        with info_col:
                            st.markdown(f"#### {name}{similarity_badge}")
                            if series:
                                st.markdown(f"**Series**: {series}")
                            if match_reason:
                                st.markdown(f"💡 {match_reason}")
                            year_str = f" | **Year**: {year}" if year else ""
                            st.markdown(f"**ID / Index**: {idx}{year_str}")
                        with btn_col:
                            if st.button("View Event", key=f"view_btn_{idx}", type="primary", width="stretch"):
                                st.session_state['selected_event_id'] = idx
                                st.rerun()

    # Anchor to scroll up
    st.markdown(
        """
        <a href="#top" title="Scroll to top" style="
            position: fixed;
            bottom: 120px;
            right: 30px;
            background-color: #183642;
            color: white;
            border-radius: 50%;
            width: 50px;
            height: 50px;
            display: flex;
            justify-content: center;
            align-items: center;
            font-size: 24px;
            text-decoration: none;
            box-shadow: 0 4px 6px rgba(0,0,0,0.3);
            z-index: 999999;
        ">↑</a>
        """, unsafe_allow_html=True
    )

vis.render_footer()
