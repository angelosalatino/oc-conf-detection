#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import streamlit as st
from classes.visualiser import CoreVisualiser

if 'config' not in st.session_state:
    st.switch_page("COCI.py")

config = st.session_state['config']
vis = CoreVisualiser()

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

check_page_change("about")

st.set_page_config(
    layout="wide",
    page_title=f"About {config['APP']['app_acronym']}",
    page_icon="🌐",
)

# Load styles
vis.local('assets/css/bootstrap.min.css')
vis.local('assets/css/mycss.css')

with st.sidebar:
    vis.add_logo()

st.markdown("<div id='top' style='height: 40px;'></div>", unsafe_allow_html=True)
st.title(f"About the {config['APP']['app_name']}")
st.markdown(
    f"The **{config['APP']['app_name']}** is an AI-powered system designed to automate the extraction, "
    f"enrichment, search, and audit of scholarly conference metadata and academic organiser records."
)

st.divider()

# Table of Contents
st.markdown("### Table of Contents")
st.markdown(
    """
    * [1. Processing Modes](#processing-modes)
    * [2. Key Data Extracted & External Indexes](#key-data-extracted)
    * [3. Topic Extraction and FAISS Matching](#topic-extraction-and-faiss-matching)
    * [4. Organiser Matching and Verification](#organiser-matching-and-verification)
    * [5. Database Storage, Merging, and Reprocessing](#database-storage-and-parallel-call-for-papers)
    * [6. Search, Exploration, and Export Pipelines](#search-and-exploration-pipelines)
    * [7. Researcher Auditing Integrations](#researcher-auditing-integrations)
    * [8. Statistics and Insights](#statistics-and-insights)
    * [9. System Status & API Monitoring](#system-status-and-api-monitoring)
    * [10. Rebranding COCI](#rebranding-coci)
    * [11. The Team](#the-team)
    """,
    unsafe_allow_html=True
)

st.divider()

# Section 1
st.subheader("1. Processing Modes", anchor="processing-modes")
st.markdown(
    "To optimise processing speed and control API resource utilisation, the system offers three execution modes when parsing a document:\n\n"
    "* **Cached**: Instantly loads the fully matched and finalised JSON data from the database or local storage cache if the file was processed previously.\n"
    "* **Mild Force**: Reuses the LLM metadata extraction from the cache, but forces a clean execution of local semantic vector search pipelines and database matching algorithms to fetch updated database links.\n"
    "* **Force**: Bypasses all cache systems, initiating a fresh LLM extraction and top-to-bottom re-processing of the document."
)

st.write("")

# Section 2
st.subheader("2. Key Data Extracted & External Indexes", anchor="key-data-extracted")
st.markdown(
    "The system uses deterministic LLM extraction (`temperature=0`) to parse the following structured elements from Call for Papers texts and links them to authoritative academic registries:\n\n"
    "* **Event Name**: Full title of the conference or standalone workshop (track and sub-call names such as *Research Track* or *Ph.D. Symposium* are excluded from `event_name` and recorded under each organiser's `track_name` instead).\n"
    "* **Conference Series**: Normalised name of the recurring conference series (without edition number, year, acronym, or track/sub-call names).\n"
    "* **Event Acronym**: The official acronym for the event.\n"
    "* **Colocated With**: Details of any co-hosted or parent conferences.\n"
    "* **Year**: Calendar year of the conference.\n"
    "* **Location**: Scheduled city and country.\n"
    "* **Topics of Interest**: Research areas and call topics extracted from the text.\n"
    "* **Organisers**: Structured list of organising committee members, including their affiliations, countries, and roles/tracks.\n"
    "* **External Conference Indexes**: Automatically matches events against **DBLP**, the **AIDA Dashboard**, and **Conference ConfIDent** to provide historical context and persistent external identifiers."
)

st.write("")

# Section 3
st.subheader("3. Topic Extraction and FAISS Matching", anchor="topic-extraction-and-faiss-matching")
st.markdown(
    "Standardising extracted topics of interest is key to categorising events:\n\n"
    "1. **Raw Extraction**: Extracted topics are retrieved directly from the text.\n"
    "2. **Vector Embedding**: Raw topics are encoded into high-dimensional semantic vectors using a SentenceTransformer model.\n"
    "3. **Similarity Indexing**: Vectors query a local FAISS index containing standardised OpenAlex topics.\n"
    "4. **Interactive Filtering**: The interface includes a similarity threshold slider. Users can dynamically filter mapped topics on the fly, with zero-lag recalculation, and persist their custom threshold choice to the database."
)

st.write("")

# Section 4
st.subheader("4. Organiser Matching and Verification", anchor="organiser-matching-and-verification")
st.markdown(
    "Matches extracted organiser names against OpenAlex to identify verified academic records:\n\n"
    "1. **Quality Check**: Discards homogeneous/default affiliations to avoid false matches.\n"
    "2. **Profile Mapping**: Attempts to map names to profiles within their stated institution. If unsuccessful, runs a name-based fallback search.\n"
    "3. **Affiliation Verification**: Cross-references stated affiliations with recent publication history. Validated matches are marked with a verification symbol (✪).\n"
    "4. **Identifier Extraction & Country Standardisation**: Retrieves ORCID and ROR identifiers to link profiles to global registries. Organiser countries are preserved from the Call for Papers whenever available (falling back to OpenAlex only when missing) and standardised to canonical full English names via `country_converter`.\n"
    "5. **Dynamic h-index**: Extracts each matched author's live `h-index` from OpenAlex `summary_stats` during event processing, via the on-demand **Get h-index** single-batch button, or during **Audit Organisers** (automatically reusing already-fetched values to avoid duplicate OpenAlex API calls) without persisting it to the database, as bibliometric indices change over time."
)

st.write("")

# Section 5
st.subheader("5. Database Storage, Merging, and Reprocessing", anchor="database-storage-and-parallel-call-for-papers")
st.markdown(
    "The system supports flexible storage configurations (`file`, `mongodb`, or `both`) and preserves full provenance across multiple track calls and updates:\n\n"
    "* **Single-File, Multi-File Batch & Paste Workflows**: In **Add Events**, uploading a single `.txt` file opens the full interactive event visualisation immediately; uploading multiple `.txt` files runs a sequential batch pipeline with a live progress log, automatic Tier 1 canonical merging, and a summary list with **Explore ↗** buttons; and the **Paste Call for Papers** tab lets users submit raw text directly.\n"
    "* **Canonical Event Disambiguation & Manual Admin Merge**: Within the same year, COCI normalises `event_name` and `conference_series` (stripping edition ordinals like `24th`, years, parenthetical acronyms, and punctuation) while guarding against merging co-located workshops into main conferences and treating online/virtual/TBA locations as neutral. Exact canonical matches auto-merge directly; 80%–99% fuzzy matches prompt for user confirmation. Administrators can also manually merge any two events via the hidden `/Admin` panel (**🔗 Merge Two Events**, where the Target Event's metadata takes precedence).\n"
    "* **Parallel CFP Arrays & Multi-CFP Viewer**: Stored MongoDB documents preserve every distinct Call for Papers text in a parallel `cfps` array synchronised 1-to-1 with source file stems (`filenames`). All merged CFPs are rendered in collapsible sections inside the **Read Call for Papers** tab.\n"
    "* **Track-Aware Metadata Merging**: When complementary track CFPs for the same conference and year are processed, COCI deduplicates and merges organisers (preserving verified status, enriching missing ORCID/OpenAlex IDs, upgrading generic tracks, and combining distinct track roles such as `Research Track Chair; Workshop Chair`), batch-fetches live OpenAlex `h-index` values for all mapped organisers without saving them to the database, combines topic lists (retaining highest semantic similarity scores), and merges external dataset links.\n"
    "* **Provenance & Multi-CFP Reprocessing**: Every record tracks `created_at` and `processed_at` timestamps. Users can trigger an in-place **🔄 Rerun Process** (**Mild Force** or **Force** — with a choice to process each merged CFP separately and merge, or combine them into a single LLM call) directly from the **Read Call for Papers** tab, or upload/paste a missing CFP text for legacy records."
)

st.write("")

# Section 6
st.subheader("6. Search, Exploration, and Export Pipelines", anchor="search-and-exploration-pipelines")
st.markdown(
    "The search interface supports multi-level exploration and structured export of database records:\n\n"
    "* **Event & Series Search**: Switch between **Conference Events** (matching names, acronyms, series, and standard OpenAlex topics with lightbulb badges) and **Conference Series** (grouping all editions under canonical series names, with dedicated series pages and direct deep-linking via `Explore_Events?series=...`, `?colocated=...`, and `?event_id=...`).\n"
    "* **Event Details & View Toggle**: When inspecting an event, a summary breakdown indicates the total count of organisers alongside their country distribution. The table displays 1-based row numbers and defaults to a **Simplified view** (organiser **Name** linked directly to their COCI profile page, Affiliation, Country, Track, a dedicated **OpenAlex** ID column linked to OpenAlex, and live **h-index** when processed, fetched, or audited) with an optional **Comprehensive view** toggle for full metadata.\n"
    "* **Get h-index & Audit Organisers**: Two compact action buttons sit side by side below the organisers table with an info icon (`ⓘ`) tooltip: **Get h-index** fetches live `h-index` values from OpenAlex in a single batch request (not saved to the database), and **Audit Organisers** fetches publication DOIs from OpenAlex (reusing any already-collected `h-index` to avoid duplicate API calls) and evaluates all mapped organisers against RetractionWatch and PubPeer with direct deep-links to full researcher profiles.\n"
    "* **Multi-Sheet Excel Export**: Any event can be exported to a formatted `.xlsx` workbook containing sheets for *Conference Summary*, *Organisers* (including verification and audit statuses), *Topics of Interest*, and *Tracks*.\n"
    "* **Search Organiser Module**: Aggregates unique organiser records across the database using ORCIDs, OpenAlex IDs, and normalised names. Each organiser profile features dual tabs for inspecting their contributed conferences and instantly auditing their academic record.\n"
    "* **Match Constraints**: Searches enforce a strict **60% minimum similarity threshold** to filter out irrelevant results."
)

st.write("")

# Section 7
st.subheader("7. Researcher Auditing Integrations", anchor="researcher-auditing-integrations")
st.markdown(
    "The portal incorporates rigorous integrity checks to audit researcher publication lists:\n\n"
    "* **Publications Fetch & Live Metrics**: Retrieves the complete publication list of a selected author from OpenAlex using cursor-based pagination, displaying live **Total Papers**, **Total Citations**, and **h-index** metrics.\n"
    "* **Retraction Watch Checks**: Cross-references publication DOIs against retraction registries. This utilises OpenAlex's retraction updates and cross-checks the Crossref API using `update-type:retraction` verified strictly at the individual paper (DOI) and ORCID level to eliminate false positives.\n"
    "* **PubPeer Checks**: Gathers DOIs and queries the PubPeer publications API via batch POST requests, displaying commenter lists and direct links to post-publication peer review discussions.\n"
    "* **Deep-Link Integration**: Supports direct URL parameter routing (`?author_id=...`), allowing seamless navigation from search and event exploration views into pre-loaded audit dashboards."
)

st.write("")

# Section 8
st.subheader("8. Statistics and Insights", anchor="statistics-and-insights")
st.markdown(
    "The **Statistics** module provides macro-level analytics across the entire COCI knowledge base:\n\n"
    "* **Key Performance Metrics**: Tracks total indexed conferences, unique scholars, recurring conference series, and total committee/track roles assigned.\n"
    "* **Temporal & Series Distributions**: Visualises conference counts per year and highlights the most frequently indexed conference series.\n"
    "* **Organiser Demographics**: Ranks the most active conference organisers (with verification indicators) and charts the geographic distribution of organiser affiliations by country.\n"
    "* **Topic & Linked Open Data Coverage**: Summarises the most common tracks/topics and reports matching coverage percentages across **DBLP**, **AIDA Dashboard**, and **ConfIDent**."
)

st.write("")

# Section 9
st.subheader("9. System Status & API Monitoring", anchor="system-status-and-api-monitoring")
st.markdown(
    "The **System Status** module (accessible from the Hub landing page or the top-right settings gear menu on any page) provides live health checks, version info, and quota visibility across COCI's infrastructure:\n\n"
    "* **Build & Version Info**: Displays the deployed COCI version (read from the repository `VERSION` file, also shown in the left sidebar alongside live indexed event/organiser counts) together with the active Git commit hash and date.\n"
    "* **Service Connectivity**: Verifies real-time availability and response latency for **MongoDB**, **OpenAlex API**, **LLM API** (OpenRouter / OpenAI), **PubPeer API**, and **Retraction Watch (Crossref API)**.\n"
    "* **API Quotas & Credits**: Queries OpenAlex's `/rate-limit` endpoint to show your remaining daily budget and countdown until midnight UTC reset, and queries OpenRouter's `/key` and `/credits` endpoints to monitor remaining LLM spending credits."
)

st.write("")

# Section 10
st.subheader("10. Rebranding COCI", anchor="rebranding-coci")
st.markdown(
    "By shifting the definition of the acronym COCI from \"Conference Organising Committee Identifier\" to "
    "**\"Conference Organisers and Content Identifier\"**, the focus has been broadened from identifying committee members "
    "to capturing a complete snapshot of the event's scientific topics, tracks, and metadata, while preserving the established branding."
)

st.write("")

# Section 11
st.subheader("11. The Team", anchor="the-team")
st.markdown(
    f"This portal is developed by the **Knowledge Media Institute** of the **Open University** in collaboration with **Springer Nature**.\n\n"
    f"For questions or info, contact **Angelo Salatino** (angelo.salatino at open.ac.uk)."
)

# Scroll to top button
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
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        z-index: 999999;
        transition: transform 0.2s;
    " onmouseover="this.style.transform='scale(1.1)'" onmouseout="this.style.transform='scale(1)'">↑</a>
    """,
    unsafe_allow_html=True
)

st.write("")
vis.render_footer()