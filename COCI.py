#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import streamlit as st
import configparser
from classes.visualiser import ConferenceVisualiser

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
            'selected_openalex_author', 'openalex_search_query',
            'processed_conf', 'processed_filename', 'processed_cfp_text'
        ]
        for key in keys_to_clear:
            if key in st.session_state:
                del st.session_state[key]

def render_home():
    read_config_file()
    check_page_change("home")

    config = st.session_state['config']
    vis = ConferenceVisualiser()

    st.set_page_config(
        layout="wide",
        page_title=config['APP']['app_acronym'],
        page_icon="🌐"
    )

    vis.local('assets/css/bootstrap.min.css')
    vis.local('assets/css/mycss.css')

    with st.sidebar:
        vis.add_logo()

    st.title(config['APP']['app_name'])
    st.markdown(
        f"<h4 style='text-align: left; color: gray; margin-bottom: 40px; font-weight: normal; line-height: 1.5;'>"
        f"Welcome to the Conference Organisers and Content Identifier (COCI). "
        f"Select one of the tools below or use the sidebar navigation to get started."
        f"</h4>",
        unsafe_allow_html=True
    )

    # Inject CSS to style the cards and define the tinted palettes
    st.markdown(
        """
        <style>
        .coci-card {
            padding: 25px;
            border-radius: 12px;
            cursor: pointer;
            transition: all 0.3s ease;
            box-shadow: 0 2px 4px rgba(0,0,0,0.02);
            height: 180px;
            display: block;
            text-decoration: none !important;
        }
        .coci-card:hover {
            transform: translateY(-4px);
            box-shadow: 0 8px 16px rgba(0,0,0,0.06);
        }
        .coci-card h3 {
            margin-top: 0;
            font-size: 20px;
            text-align: center;
        }
        .coci-card p {
            font-size: 14.5px;
            line-height: 1.6;
            margin-bottom: 0;
            text-align: center;
        }

        /* Card 1: Add Events (Slate Blue) */
        .card-add {
            background-color: #f0f4f8;
            border: 1px solid #d0daf0;
        }
        .card-add:hover {
            border-color: #183642;
        }
        .card-add h3 {
            color: #183642;
        }
        .card-add p {
            color: #405060;
        }

        /* Card 2: Explore Events (Teal/Sage) */
        .card-explore {
            background-color: #edf7f6;
            border: 1px solid #cce8e4;
        }
        .card-explore:hover {
            border-color: #1e6b60;
        }
        .card-explore h3 {
            color: #1e6b60;
        }
        .card-explore p {
            color: #3d5e59;
        }

        /* Card 3: Search Organiser (Warm Amber/Bronze) */
        .card-organisers {
            background-color: #fbf6ef;
            border: 1px solid #f2e3cc;
        }
        .card-organisers:hover {
            border-color: #b37424;
        }
        .card-organisers h3 {
            color: #8c5315;
        }
        .card-organisers p {
            color: #664e33;
        }

        /* Card 4: Audit Researcher (Deep Lavender/Slate Purple) */
        .card-audit {
            background-color: #f4f0f6;
            border: 1px solid #dfd5e7;
        }
        .card-audit:hover {
            border-color: #684b80;
        }
        .card-audit h3 {
            color: #533766;
        }
        .card-audit p {
            color: #4a3a54;
        }

        /* Card 5: Statistics (Sky/Soft Cyan) */
        .card-stats {
            background-color: #f0f7fb;
            border: 1px solid #d4e8f5;
        }
        .card-stats:hover {
            border-color: #1e557d;
        }
        .card-stats h3 {
            color: #184261;
        }
        .card-stats p {
            color: #2b4f6e;
        }

        /* Card 6: System Status (Soft Emerald/Green) */
        .card-status {
            background-color: #eff8f2;
            border: 1px solid #cde8d5;
        }
        .card-status:hover {
            border-color: #227345;
        }
        .card-status h3 {
            color: #1a5c37;
        }
        .card-status p {
            color: #355e47;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # 2x2 Grid Layout for features with clickable HTML links
    row1_col1, row1_col2 = st.columns(2)
    with row1_col1:
        st.markdown(
            """
            <a href="Add_Events" target="_self" class="coci-card card-add">
              <h3>Add Events</h3>
              <p>
                Upload a Call for Papers in text format to automatically extract and structure its conference details, organisers, and research topics using AI.
              </p>
            </a>
            """,
            unsafe_allow_html=True
        )

    with row1_col2:
        st.markdown(
            """
            <a href="Explore_Events" target="_self" class="coci-card card-explore">
              <h3>Explore Events</h3>
              <p>
                Search and inspect all processed conferences in the database by topic, acronym, name, or series, or browse the latest additions.
              </p>
            </a>
            """,
            unsafe_allow_html=True
        )

    st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)

    row2_col1, row2_col2 = st.columns(2)
    with row2_col1:
        st.markdown(
            """
            <a href="Search_Organiser" target="_self" class="coci-card card-organisers">
              <h3>Search Organiser</h3>
              <p>
                Browse and search academic organisers who have contributed to stored conferences, inspect their profiles, and view their events.
              </p>
            </a>
            """,
            unsafe_allow_html=True
        )

    with row2_col2:
        st.markdown(
            """
            <a href="Audit_Researchers" target="_self" class="coci-card card-audit">
              <h3>Audit Researcher</h3>
              <p>
                Verify publication integrity by querying OpenAlex researcher profiles and auditing their papers against RetractionWatch and PubPeer.
              </p>
            </a>
            """,
            unsafe_allow_html=True
        )

    st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
    row3_col1, row3_col2 = st.columns([1, 1])
    with row3_col1:
        st.markdown(
            """
            <a href="Statistics" target="_self" class="coci-card card-stats">
              <h3>Statistics</h3>
              <p>
                Explore database metrics, distribution of events per year, top series, organiser demographics, and external dataset linkages.
              </p>
            </a>
            """,
            unsafe_allow_html=True
        )

    with row3_col2:
        st.markdown(
            """
            <a href="Status" target="_self" class="coci-card card-status">
              <h3>System Status</h3>
              <p>
                Monitor live connectivity for MongoDB, OpenAlex, LLM API, PubPeer, and Retraction Watch, plus track remaining API quotas and credits.
              </p>
            </a>
            """,
            unsafe_allow_html=True
        )

    st.markdown("<div style='height: 30px;'></div>", unsafe_allow_html=True)
    vis.render_footer()

def main():
    read_config_file()
    visible_pages = [
        st.Page(render_home, title="COCI", default=True),
        st.Page("pages/1_About.py", title="About", url_path="About"),
        st.Page("pages/2_How_to_use_COCI.py", title="How to use COCI", url_path="How_to_use_COCI"),
        st.Page("pages/3_Explore_Events.py", title="Explore Events", url_path="Explore_Events"),
        st.Page("pages/4_Search_Organiser.py", title="Search Organiser", url_path="Search_Organiser"),
        st.Page("pages/5_Add_Events.py", title="Add Events", url_path="Add_Events"),
        st.Page("pages/6_Audit_Researchers.py", title="Audit Researchers", url_path="Audit_Researchers"),
        st.Page("pages/7_Statistics.py", title="Statistics", url_path="Statistics"),
    ]
    hidden_pages = [
        st.Page("pages/98_Status.py", title="Status", url_path="Status"),
        st.Page("pages/99_Admin.py", title="Admin", url_path="Admin"),
    ]
    st.session_state["_visible_nav_pages"] = visible_pages
    pg = st.navigation(visible_pages + hidden_pages, position="hidden")
    pg.run()


if __name__ == '__main__':
    main()
