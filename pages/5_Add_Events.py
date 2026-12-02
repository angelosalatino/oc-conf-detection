import streamlit as st
import json
import os
import configparser
from io import StringIO
import html
from pathlib import Path

from classes.orchestrator import Orchestrator
from classes.openalex_wrapper import OpenAlexWrapper
from classes.visualiser import ConferenceVisualiser
from classes.conference import Conference
from classes.call_for_paper import CallForPaper
from classes.storage import ConferenceStorage

def read_config_file():
    if 'config' not in st.session_state:
        st.session_state['config'] = configparser.ConfigParser()
        st.session_state['config'].read('config.ini')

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

def main():
    read_config_file()
    check_page_change("add_events")
    
    dest_folder = st.session_state['config']['FOLDERS']['destination_folder']
    storage = ConferenceStorage(dest_folder)
    
    st.set_page_config(
        layout="wide",
        page_title=f"Add Events - {st.session_state['config']['APP']['app_acronym']}",
        page_icon="🌐"
    )
    
    filename = ""
    call_for_papers = None
    
    vis = ConferenceVisualiser()
    
    vis.local('assets/css/bootstrap.min.css')
    vis.local('assets/css/mycss.css')
    
    st.markdown("<div id='top' style='height: 40px;'></div>", unsafe_allow_html=True)
    st.title(f"Add Events to {st.session_state['config']['APP']['app_acronym']}")

    with st.sidebar:
        vis.add_logo()
    
    # Manage processing states
    if 'processed_conf' not in st.session_state:
        st.session_state['processed_conf'] = None
    if 'processed_filename' not in st.session_state:
        st.session_state['processed_filename'] = ""
    if 'processed_cfp_text' not in st.session_state:
        st.session_state['processed_cfp_text'] = ""
    if 'pending_merge' not in st.session_state:
        st.session_state['pending_merge'] = None

    # Helper to restore in-memory h-index values and batch-fetch missing h-indices via OpenAlexWrapper
    def _preserve_in_memory_h_index(target_conf: Conference, source_conf: Conference):
        if not target_conf or not target_conf.organisers:
            return
        oa_api = st.session_state.get('config', {}).get('OPENALEX', 'openalex_api', fallback='') if 'config' in st.session_state else ''
        source_orgs = source_conf.organisers.to_dict() if (source_conf and source_conf.organisers) else None
        OpenAlexWrapper.populate_missing_h_indices(target_conf.organisers.to_dict(), openalex_api=oa_api, source_organisers=source_orgs)

    # PENDING MERGE CONFIRMATION VIEW (Tier 2 fuzzy candidate found)
    if st.session_state['pending_merge'] is not None:
        pm = st.session_state['pending_merge']
        new_conf = pm["conf"]
        st.warning("🔎 **Similar Event Found in Database** — Please confirm whether this Call for Papers belongs to an existing event (e.g., a complementary track) or should be saved as a new event.")

        with st.container(border=True):
            st.markdown("##### 📄 Newly Parsed Event")
            st.markdown(f"**Event Name**: {new_conf.name}  \n**Series**: {new_conf.series or '—'} | **Year**: {new_conf.year or '—'} | **Location**: {new_conf.location or '—'}")

        st.markdown("##### 🗂️ Matching Candidate(s) in Database")
        for cand in pm["candidates"]:
            with st.container(border=True):
                c_info, c_btn = st.columns([4, 1], vertical_alignment="center")
                with c_info:
                    loc_badge = ""
                    if cand["loc_status"] == "match":
                        loc_badge = " · 🟢 Same location"
                    elif cand["loc_status"] == "conflict":
                        loc_badge = " · ⚠️ Different location"
                    else:
                        loc_badge = " · ⚪ Location neutral/online"
                    st.markdown(f"#### {cand['event_name']} ({cand['year']}) :blue-badge[{cand['similarity']:.1f}% name match]")
                    st.markdown(f"**Series**: {cand['conference_series'] or '—'} | **Location**: {cand['location'] or '—'}{loc_badge} | **Organisers**: {cand['organisers_count']} | **ID**: {cand['index']}")
                with c_btn:
                    if st.button("🔗 Merge into this", key=f"merge_cand_{cand['index']}", type="primary", width="stretch"):
                        saved_proc = storage.save(pm["filename"], new_conf.to_dict(), pm["llm_result"], pm["cfp_text"], target_index=cand["index"])
                        if isinstance(saved_proc, dict):
                            merged_conf = Conference.from_dict(saved_proc)
                            _preserve_in_memory_h_index(merged_conf, new_conf)
                        else:
                            merged_conf = new_conf
                        st.session_state['processed_conf'] = merged_conf
                        st.session_state['processed_filename'] = pm["filename"]
                        st.session_state['processed_cfp_text'] = pm["cfp_text"]
                        st.session_state['pending_merge'] = None
                        st.session_state['merge_toast_msg'] = f"Merged into existing event: **{cand['event_name']}**"
                        st.rerun()

        act_col1, act_col2 = st.columns([1, 4])
        with act_col1:
            if st.button("➕ Save as a new event", type="secondary", width="stretch"):
                storage.save(pm["filename"], new_conf.to_dict(), pm["llm_result"], pm["cfp_text"], force_new=True)
                st.session_state['processed_conf'] = new_conf
                st.session_state['processed_filename'] = pm["filename"]
                st.session_state['processed_cfp_text'] = pm["cfp_text"]
                st.session_state['pending_merge'] = None
                st.toast("Saved as a new event!", icon="✅")
                st.rerun()
        with act_col2:
            if st.button("Cancel", type="secondary"):
                st.session_state['pending_merge'] = None
                st.rerun()

    # BACK BUTTON VIEW (if processed)
    elif st.session_state['processed_conf'] is not None:
        if st.session_state.get('merge_toast_msg'):
            merge_msg = st.session_state.pop('merge_toast_msg')
            st.markdown(
                """
                <style>
                div[data-testid="stToast"] {
                    min-width: 360px !important;
                    padding: 16px 20px !important;
                    font-size: 1rem !important;
                    border-left: 5px solid #1e6b60 !important;
                    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.14) !important;
                }
                div[data-testid="stToast"] p {
                    font-size: 1rem !important;
                    line-height: 1.45 !important;
                }
                </style>
                """,
                unsafe_allow_html=True
            )
            st.toast(merge_msg, icon="🔗", duration=10)

        if st.button("← Back to upload form", type="secondary"):
            st.session_state['processed_conf'] = None
            st.session_state['processed_filename'] = ""
            st.session_state['processed_cfp_text'] = ""
            st.rerun()
            
        st.divider()
        conf = st.session_state['processed_conf']
        filename = st.session_state['processed_filename']
        call_for_papers = st.session_state['processed_cfp_text']
        
        tab1, tab2 = st.tabs(["**Results**", "**Read Call for Papers**"])
        with tab1:
            vis.display_main(conf, filename, storage)
        with tab2:
            vis.display_cfp_tab(call_for_papers, filename, storage)
            
    # UPLOAD FORM VIEW (3 Modalities: Upload Single File, Paste CFP, Batch Upload)
    else:
        if 'batch_results' not in st.session_state:
            st.session_state['batch_results'] = None

        def _run_single_event_pipeline(cfp_text_input: str, file_label: str, mode: str):
            """Run orchestrator + Tier 1/2 merge logic for single-file or pasted CFP."""
            to_recompute = (mode == "Force")
            mild_force = (mode == "Mild Force")

            cached_llm_result = None
            if mild_force and not to_recompute and storage.is_processed(file_label):
                loaded_data = storage.load(file_label)
                cached_llm_result = loaded_data.get("llm-output")

            if not storage.is_processed(file_label) or to_recompute or mild_force:
                api_url = st.session_state['config']['DEFAULT']['api_url']
                api_key = st.session_state['config']['DEFAULT']['api_key']
                referer = st.session_state['config']['TEAM']['website']
                title = st.session_state['config']['TEAM']['description']
                openalex_api = st.session_state['config']['OPENALEX']['openalex_api']

                progress_placeholder = st.empty()
                logs = []

                def update_progress(message: str):
                    logs.append(message)
                    logs_html = "<br>".join([f"&gt; {msg}" for msg in logs])
                    spinner_html = f'''
                    <div style="display: flex; align-items: flex-start; margin-bottom: 20px; background-color: #f4f6f9; padding: 15px; border-radius: 5px; border: 1px solid #ddd;">
                        <img src="{vis.render_image('assets/gifs/cooking.gif')}" width="60" height="60" style="margin-right: 15px; margin-top: 5px;" />
                        <div style="font-size: 14px; font-family: monospace; color: #333;">
                            {logs_html}
                        </div>
                    </div>
                    '''
                    progress_placeholder.markdown(spinner_html, unsafe_allow_html=True)

                orchestrator = Orchestrator(api_url, api_key, referer, title, openalex_api)
                conf, llm_result = orchestrator.process(cfp_text_input, progress_callback=update_progress, cached_llm_result=cached_llm_result)
                progress_placeholder.empty()

                # Check for exact canonical/filename match (auto-merge) or fuzzy candidates (ask user)
                match_info = storage.find_matching_events(conf.to_dict(), filename=file_label)
                if match_info["exact"]:
                    target_idx = match_info["exact"]["index"]
                    saved_proc = storage.save(file_label, conf.to_dict(), llm_result, cfp_text_input, target_index=target_idx)
                    if isinstance(saved_proc, dict):
                        merged_conf = Conference.from_dict(saved_proc)
                        _preserve_in_memory_h_index(merged_conf, conf)
                        conf = merged_conf
                    st.session_state['merge_toast_msg'] = f"Merged into existing event: **{match_info['exact']['event_name']}**"
                elif match_info["candidates"]:
                    st.session_state['pending_merge'] = {
                        "conf": conf,
                        "llm_result": llm_result,
                        "filename": file_label,
                        "cfp_text": cfp_text_input,
                        "candidates": match_info["candidates"],
                    }
                    st.rerun()
                else:
                    saved_proc = storage.save(file_label, conf.to_dict(), llm_result, cfp_text_input)
                    if isinstance(saved_proc, dict):
                        merged_conf = Conference.from_dict(saved_proc)
                        _preserve_in_memory_h_index(merged_conf, conf)
                        conf = merged_conf
            else:
                loaded_data = storage.load(file_label)
                conf = Conference.from_dict(loaded_data.get("processed"))
                if not cfp_text_input and loaded_data.get("cfp_text"):
                    cfp_text_input = loaded_data["cfp_text"]

            st.session_state['processed_conf'] = conf
            st.session_state['processed_filename'] = file_label
            st.session_state['processed_cfp_text'] = cfp_text_input
            st.rerun()

        tab_upload, tab_paste = st.tabs([
            "**📄 Upload Files**",
            "**📋 Paste Call for Papers**"
        ])

        # ---------------- TAB 1: UPLOAD FILES (SINGLE OR MULTIPLE) ----------------
        with tab_upload:
            st.markdown("Upload one or more `.txt` Call for Papers files. A single file opens directly into its event visualisation; multiple files are processed sequentially (auto-merging complementary tracks) and listed with links to explore each event in a new tab.")
            b_left, b_main, b_right = st.columns([1, 2, 1])
            with b_main:
                uploaded_files = st.file_uploader(
                    "Choose one or more .txt files",
                    type=["txt"],
                    accept_multiple_files=True,
                    key="cfp_files_uploader"
                )
                st.caption("**Cached**: Uses cache if available. **Mild Force**: Reuses LLM extractions but reruns matching. **Force**: Reprocesses everything from scratch.")
                batch_mode = st.radio(
                    "Select Mode",
                    options=["Cached", "Mild Force", "Force"],
                    index=0,
                    label_visibility="collapsed",
                    horizontal=True,
                    key="upload_mode_radio"
                )
                btn_label = f"Process {len(uploaded_files)} Files" if uploaded_files and len(uploaded_files) > 1 else "Add Event"
                b_btn1, b_btn2 = st.columns(2)
                with b_btn1:
                    batch_submitted = st.button(
                        btn_label,
                        type="primary",
                        width="stretch",
                        key="upload_submit_btn"
                    )
                with b_btn2:
                    batch_clear = st.button("Clear", type="secondary", width="stretch", key="upload_clear_btn")

            if batch_clear:
                st.session_state['batch_results'] = None
                st.rerun()

            if batch_submitted:
                if not uploaded_files:
                    st.error("Cannot add event as no **call for papers** has been provided.")
                elif len(uploaded_files) == 1:
                    single_uf = uploaded_files[0]
                    single_cfp = CallForPaper(single_uf)
                    if not single_cfp.text or not single_cfp.text.strip():
                        st.error("The **call for papers** file is empty.")
                    else:
                        st.session_state['batch_results'] = None
                        _run_single_event_pipeline(single_cfp.text, single_uf.name, batch_mode)
                else:
                    api_url = st.session_state['config']['DEFAULT']['api_url']
                    api_key = st.session_state['config']['DEFAULT']['api_key']
                    referer = st.session_state['config']['TEAM']['website']
                    title = st.session_state['config']['TEAM']['description']
                    openalex_api = st.session_state['config']['OPENALEX']['openalex_api']
                    orchestrator = Orchestrator(api_url, api_key, referer, title, openalex_api)

                    batch_to_recompute = (batch_mode == "Force")
                    batch_mild_force = (batch_mode == "Mild Force")

                    overall_bar = st.progress(0)
                    status_box = st.empty()
                    batch_log_placeholder = st.empty()
                    aggregated_events = {}
                    failed_files = []

                    total_files = len(uploaded_files)
                    for f_idx, uf in enumerate(uploaded_files, start=1):
                        fname = uf.name
                        status_box.info(f"⏳ Processing file **{f_idx} of {total_files}**: `{fname}`...")
                        file_logs = [f"[{f_idx}/{total_files}] Starting '{fname}'..."]

                        def update_batch_progress(message: str):
                            file_logs.append(message)
                            logs_html = "<br>".join([f"&gt; {html.escape(str(msg))}" for msg in file_logs])
                            spinner_html = f'''
                            <div style="display: flex; align-items: flex-start; margin-bottom: 20px; background-color: #f4f6f9; padding: 15px; border-radius: 5px; border: 1px solid #ddd;">
                                <img src="{vis.render_image('assets/gifs/cooking.gif')}" width="60" height="60" style="margin-right: 15px; margin-top: 5px;" />
                                <div style="font-size: 14px; font-family: monospace; color: #333;">
                                    {logs_html}
                                </div>
                            </div>
                            '''
                            batch_log_placeholder.markdown(spinner_html, unsafe_allow_html=True)

                        update_batch_progress("Reading Call for Papers file...")
                        try:
                            cfp_obj = CallForPaper(uf)
                            cfp_str = cfp_obj.text
                            if not cfp_str or not cfp_str.strip():
                                failed_files.append({"filename": fname, "error": "Empty file"})
                                overall_bar.progress(f_idx / total_files)
                                continue

                            ev_idx = None
                            ev_data = None
                            action_label = "Processed"

                            if not storage.is_processed(fname) or batch_to_recompute or batch_mild_force:
                                cached_llm = None
                                if batch_mild_force and not batch_to_recompute and storage.is_processed(fname):
                                    loaded_d = storage.load(fname)
                                    cached_llm = loaded_d.get("llm-output")

                                conf_item, llm_item = orchestrator.process(
                                    cfp_str,
                                    progress_callback=update_batch_progress,
                                    cached_llm_result=cached_llm
                                )
                                update_batch_progress("Checking database for existing matching events...")
                                match_info = storage.find_matching_events(conf_item.to_dict(), filename=fname)
                                if match_info["exact"]:
                                    t_idx = match_info["exact"]["index"]
                                    update_batch_progress(f"Merging into existing event: {match_info['exact']['event_name']}...")
                                    ev_data = storage.save(fname, conf_item.to_dict(), llm_item, cfp_str, target_index=t_idx)
                                    ev_idx = getattr(storage, "last_saved_index", t_idx)
                                    action_label = "Merged"
                                else:
                                    update_batch_progress("Saving new event to database...")
                                    ev_data = storage.save(fname, conf_item.to_dict(), llm_item, cfp_str)
                                    ev_idx = getattr(storage, "last_saved_index", None)
                                    action_label = "New"
                            else:
                                update_batch_progress("Loaded from cache.")
                                loaded_d = storage.load(fname)
                                ev_data = loaded_d.get("processed", {})
                                ev_idx = loaded_d.get("index")
                                action_label = "Cached"

                            ev_key = str(ev_idx) if ev_idx is not None else f"{ev_data.get('event_name', fname)}_{ev_data.get('year', '')}"
                            if ev_key not in aggregated_events:
                                aggregated_events[ev_key] = {
                                    "event_id": ev_idx,
                                    "event_name": ev_data.get("event_name", "Unknown Event"),
                                    "conference_series": ev_data.get("conference_series", ""),
                                    "year": ev_data.get("year", ""),
                                    "location": ev_data.get("location", ""),
                                    "organisers_count": len(ev_data.get("organisers", [])),
                                    "files": [fname],
                                    "actions": [action_label],
                                }
                            else:
                                entry = aggregated_events[ev_key]
                                entry["files"].append(fname)
                                entry["actions"].append(action_label)
                                entry["organisers_count"] = len(ev_data.get("organisers", []))
                                if ev_data.get("event_name"):
                                    entry["event_name"] = ev_data["event_name"]
                        except Exception as exc:
                            failed_files.append({"filename": fname, "error": str(exc)})

                        overall_bar.progress(f_idx / total_files)

                    status_box.empty()
                    batch_log_placeholder.empty()
                    overall_bar.empty()
                    st.session_state['batch_results'] = {
                        "events": list(aggregated_events.values()),
                        "failed": failed_files,
                        "total_files": total_files,
                    }
                    st.rerun()

            # Display Batch Summary List (persists across reruns so user can open each event in a new tab)
            if st.session_state.get('batch_results'):
                br = st.session_state['batch_results']
                ev_list = br["events"]
                failed_list = br["failed"]

                st.divider()
                st.success(f"✅ Batch complete: processed **{br['total_files']}** file(s) into **{len(ev_list)}** event(s).")

                if failed_list:
                    with st.expander(f"⚠️ {len(failed_list)} file(s) failed", expanded=True):
                        for fail in failed_list:
                            st.error(f"`{fail['filename']}`: {fail['error']}")

                for ev in ev_list:
                    ev_id = ev["event_id"]
                    ev_name = ev["event_name"]
                    ev_year = ev["year"]
                    ev_series = ev["conference_series"]
                    ev_loc = ev["location"]
                    n_orgs = ev["organisers_count"]
                    files_str = ", ".join(f"`{f}`" for f in ev["files"])
                    action_badges = " ".join(f":blue-badge[{a}]" for a in sorted(set(ev["actions"])))

                    with st.container(border=True):
                        info_col, link_col = st.columns([5, 1], vertical_alignment="center")
                        with info_col:
                            st.markdown(f"#### {ev_name} {action_badges}")
                            meta_parts = []
                            if ev_series:
                                meta_parts.append(f"**Series**: {ev_series}")
                            if ev_year:
                                meta_parts.append(f"**Year**: {ev_year}")
                            if ev_loc:
                                meta_parts.append(f"📍 {ev_loc}")
                            meta_parts.append(f"👥 **{n_orgs}** organisers")
                            if ev_id is not None:
                                meta_parts.append(f"**ID**: {ev_id}")
                            st.markdown(" | ".join(meta_parts))
                            st.caption(f"📄 Source file(s): {files_str}")
                        with link_col:
                            if ev_id is not None:
                                st.link_button(
                                    "Explore ↗",
                                    f"Explore_Events?event_id={ev_id}",
                                    type="primary",
                                    width="stretch",
                                )
                            else:
                                st.caption("Saved locally")

        # ---------------- TAB 2: PASTE CALL FOR PAPERS ----------------
        with tab_paste:
            st.markdown("Paste the raw Call for Papers text directly below — no need to create a `.txt` file.")
            p_left, p_main, p_right = st.columns([1, 3, 1])
            with p_main:
                pasted_label = st.text_input(
                    "Optional source label (e.g., eswc2027_research)",
                    placeholder="Leave blank to auto-generate a timestamped label",
                    key="paste_label_input"
                )
                pasted_text = st.text_area(
                    "Call for Papers Text",
                    height=320,
                    placeholder="Paste the full Call for Papers text here...\n\nTip: Include the conference name/series, dates (with year), and location at the very top for accurate automatic merging.",
                    key="paste_cfp_textarea"
                )
                st.caption("ℹ️ Pasted Calls for Papers always run in **Force** mode through the full LLM and OpenAlex pipeline, then automatically check MongoDB for matching same-year events to merge.")

                p_btn1, p_btn2 = st.columns(2)
                with p_btn1:
                    paste_submitted = st.button("Add Event", type="primary", width="stretch", key="paste_submit_btn")
                with p_btn2:
                    paste_clear = st.button("Clear", type="secondary", width="stretch", key="paste_clear_btn")

            if paste_clear:
                st.session_state['paste_cfp_textarea'] = ""
                st.session_state['paste_label_input'] = ""
                st.rerun()

            if paste_submitted:
                if not pasted_text or not pasted_text.strip():
                    st.error("Please paste the **Call for Papers** text before submitting.")
                else:
                    import datetime
                    clean_label = pasted_label.strip().replace(" ", "_") if pasted_label and pasted_label.strip() else f"pasted_cfp_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
                    if not clean_label.lower().endswith(".txt"):
                        clean_label = f"{clean_label}.txt"
                    _run_single_event_pipeline(pasted_text.strip(), clean_label, "Force")
    vis.render_footer()

if __name__ == '__main__':
    main()
