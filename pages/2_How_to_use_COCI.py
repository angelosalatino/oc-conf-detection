#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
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

check_page_change("how_to_use")

st.set_page_config(
    layout="wide",
    page_title=f"How to use {config['APP']['app_acronym']}",
    page_icon="🌐",
)

# Load styles
vis.local('assets/css/bootstrap.min.css')
vis.local('assets/css/mycss.css')

with st.sidebar:
    vis.add_logo()

st.markdown("<div id='top' style='height: 40px;'></div>", unsafe_allow_html=True)
st.title(f"How to Use {config['APP']['app_acronym']}")
st.markdown(
    f"Welcome to the user guide for the **{config['APP']['app_name']}** portal. "
    f"This guide contains step-by-step instructions on how to use the different sections of the application."
)

# Fixed right-hand Table of Contents rail
vis.render_toc_rail([
    ("1. Hub Landing Page", "getting-started-the-hub-landing-page"),
    ("2. Add Events", "add-events"),
    ("3. Explore Events", "explore-events"),
    ("4. Search Organiser", "search-organiser"),
    ("5. Audit Researcher", "audit-researcher"),
    ("6. Statistics", "statistics"),
    ("7. System Status", "system-status"),
    ("8. COCI-Friendly CFP", "coci-friendly-call-for-papers"),
    ("9. Nomenclature & Merging", "nomenclature-and-merging-guidelines"),
])

st.divider()

# Section 1
st.subheader("1. Getting Started: The Hub Landing Page", anchor="getting-started-the-hub-landing-page")
st.markdown(
    f"When you launch the {config['APP']['app_acronym']} application, you are presented with a central landing page. "
    f"This page displays navigation cards pointing to the six primary features of the platform. "
    f"You can click on any card to navigate directly to that section. "
    f"Alternatively, you can navigate using the left sidebar. "
    f"To ensure a clean workspace, switching pages will automatically clear active search queries and selection states from other tools."
)

st.write("")

# Section 2
st.subheader("2. Add Events", anchor="add-events")
st.markdown(
    "The **Add Events** tool allows you to upload a conference's Call for Papers (CFP) to automatically extract metadata, topics, and organiser details.\n\n"
    "1. **Prepare the text file (Best Practices for Merging)**: Locate the official Call for Papers text on the conference website, paste it into a plain text editor, and save it as a UTF-8 `.txt` file (Word documents and PDFs are not supported). **Important tip:** Always place the **full conference name/series**, **dates (including year)**, and **location** at the **very top** of the file — even for track-specific calls (such as Ph.D. Symposium, Workshops, or Posters & Demos). For example:\n\n"
    "   ```text\n"
    "   24th European Semantic Web Conference (ESWC)\n"
    "   May 23-27, 2027 | Limassol, Cyprus\n\n"
    "   Call for Papers: Research Track\n"
    "   ```\n\n"
    "   Putting the series, year, and location at the very beginning dramatically improves automatic canonical matching so complementary track CFPs merge cleanly into a single unified event. See [Section 8: Writing a COCI-Friendly Call for Papers](#coci-friendly-call-for-papers) for a complete template.\n"
    "2. **Upload Files or Paste Text**: **Add Events** provides two tabs:\n"
    "   * **📄 Upload Files**: Drag and drop or browse to select **one or more** plain UTF-8 `.txt` files. If you upload **a single file**, COCI opens directly into the full interactive event visualisation once processing finishes. If you upload **multiple files**, COCI processes them sequentially with a live progress log, automatically merges exact canonical matches (e.g., complementary tracks of the same conference), and displays a persistent summary list of created/updated events with **Explore ↗** buttons that open each event in a new tab.\n"
    "   * **📋 Paste Call for Papers**: Paste raw Call for Papers text directly into the text box and submit in **Force** mode without creating a `.txt` file first.\n"
    "3. **Choose Processing Mode** *(Upload Files tab)*:\n"
    "   * *Cached*: Retrieves previous results from the database if this exact file name has been processed before.\n"
    "   * *Mild Force*: Reuses the extracted metadata from LLM output but reruns local database matching and mapping logic.\n"
    "   * *Force*: Reprocesses the entire text file from scratch through the LLM orchestrator.\n"
    "4. **Automatic & Interactive Merging**: Click **Add Event(s)**. If a parsed event matches an existing same-year event canonically (100% normalised name/series match), COCI auto-merges it and shows the complete merged event (with live OpenAlex **h-index** batch-fetched for all mapped organisers without saving `h-index` to the database). In single-file or paste mode, if a fuzzy candidate (80%–99% similarity) is detected, COCI prompts you to **🔗 Merge into this** or **➕ Save as a new event**.\n"
    "5. **Analyse Results & Tune Topics**: Check the **Results** tab for structured conference details, external index links (**DBLP**, **AIDA Dashboard**, **ConfIDent**), combined tracks, and matched organisers. Under **Topics of Interest**, use the **Similarity Threshold** slider to dynamically filter mapped OpenAlex topics and click **Save this setting!** to persist your preferred threshold.\n"
    "6. **Export to Excel**: Click **Download data as Excel** at the bottom of the **Results** tab to export a formatted `.xlsx` workbook containing sheets for *Conference Summary*, *Organisers*, *Topics of Interest*, and *Tracks*.\n"
    "7. **Read Call for Papers & Multi-CFP Rerun**: Switch to the **Read Call for Papers** tab to view all merged CFP documents (each in its own collapsible section), processing timestamp, and source file names. Click **🔄 Rerun Process** to re-execute in **Mild Force** or **Force** mode — when multiple CFPs are stored, **Force** mode lets you choose between *Process each CFP separately & merge* (recommended for large events) or *Combine all CFPs into one call*."
)

st.write("")

# Section 3
st.subheader("3. Explore Events", anchor="explore-events")
st.markdown(
    "The **Explore Events** tool enables you to search and browse through all processed conferences and conference series stored in the database.\n\n"
    "1. **Events vs. Conference Series Toggle**: Use the radio switch above the search bar to toggle between **Conference Events** (individual editions) and **Conference Series** (grouped series cards showing edition counts and year spans). Clicking **View Series** on a series card — or clicking the hyperlinked series name inside any event's top header card (deep-linked via `?series=...`) — opens a dedicated page listing every edition of that series sorted by year.\n"
    "2. **Fuzzy Search & Relevance Filtering**: Type keywords into the search bar. In **Conference Events** mode, the tool searches across conference names, acronyms, series, and extracted topic lists (highlighting topic matches with a lightbulb icon, e.g. `Matched topic: 'Ontology Engineering'`). In **Conference Series** mode, it matches canonical series names. Results exclude any match with a similarity score below **60%**.\n"
    "3. **Quick Browse**: Click **Show recently added** to list the 10 most recently added events or series, or click **I'm feeling lucky** to sample 10 random entries from the database.\n"
    "4. **Add Event Call-to-Action**: If you cannot find the conference you are looking for, a dedicated **+ Add Event** button next to the search results header and in empty search states takes you directly to the **Add Events** page.\n"
    "5. **Organisers Table & Toggle View**: When inspecting an event, a summary sentence directly under the header indicates the total number of organisers and their country breakdown (with individual organiser counts in parentheses, e.g. `Found 12 organisers from different countries: India (8), United Kingdom (4)`). The table displays rows numbered starting from 1 and defaults to a **Simplified view** where each organiser's **Name** links directly to their COCI profile page (showing all events they organised and their Researcher Audit tab), alongside Affiliation, Country, Track, and a dedicated **OpenAlex** column showing their OpenAlex ID linked to OpenAlex. You can switch on the **Comprehensive view** toggle to display all metadata columns (including ORCID, OpenAlex Profile, and ROR).\n"
    "6. **Get h-index, Audit Organisers & Excel Export**: Below the table, two compact buttons sit side by side with an info icon (`ⓘ`) tooltip at the end:\n"
    "   * **Get h-index**: Fetches live **h-index** values from **OpenAlex** for all mapped organisers in a single batch request (values are not saved to the database).\n"
    "   * **Audit Organisers**: Fetches publication DOIs from OpenAlex for all mapped committee members and screens them against the RetractionWatch database and PubPeer post-publication peer review. If **h-index** values were already collected (via **Get h-index** or during **Add Events**), they are reused automatically without making duplicate OpenAlex calls. Auditing adds a summary `RW-PB` status column (`✅` clean, `⚠️` retracted paper found, `💬` PubPeer discussions, or `➖` no profile) with a direct `🔗` link to inspect individual researcher profiles.\n"
    "   * **Download data as Excel**: Exports all event sheets, including audit statuses if an audit has been run.\n"
    "7. **Read Call for Papers & Rerun Process**: In the **Read Call for Papers** tab, you can inspect the processing timestamp (`🕒 Processed`) and all merged CFP texts (each in its own collapsible section), or open the **🔄 Rerun Process** popover to reprocess the event in **Mild Force** or **Force** mode (with a Multi-CFP strategy choice when multiple CFPs are stored). If an older record is missing its Call for Papers text, you can upload a `.txt` file or paste the CFP text directly inside the popover to process and save it."
)

st.write("")

# Section 4
st.subheader("4. Search Organiser", anchor="search-organiser")
st.markdown(
    "The **Search Organiser** page compiles unique organiser records across all stored conferences.\n\n"
    "1. **Organiser Search**: Enter an organiser's name or affiliation. Results are filtered using a **60% minimum similarity match**.\n"
    "2. **Quick Browse**: Click **I'm feeling lucky** to display the 10 most recently added organisers.\n"
    "3. **Dual Profile Tabs**: Selecting an organiser opens their dedicated profile, split into two tabs:\n"
    "   * **📚 Organised Events**: Displays all conferences in the database they have contributed to, with direct links to view complete event details.\n"
    "   * **🔍 Researcher Audit**: Directly runs an automated integrity audit using their verified OpenAlex profile without requiring profile reselection, displaying live **Total Papers**, **Total Citations**, and **h-index** metrics and checking their full publication record against RetractionWatch and PubPeer."
)

st.write("")

# Section 5
st.subheader("5. Audit Researcher", anchor="audit-researcher")
st.markdown(
    "The **Audit Researcher** tool verifies publication integrity by checking researcher profiles against RetractionWatch and PubPeer.\n\n"
    "1. **Search Profiles**: Enter a researcher's name to query academic profiles on OpenAlex. Each result card displays their institution, ORCID, paper count, citation count, and **h-index**. Select the correct profile from the results list.\n"
    "2. **Direct Deep-Linking**: You can open this tool pre-populated via URL query parameter (e.g. `?author_id=https://openalex.org/A...`), which automatically loads the researcher and initiates the audit.\n"
    "3. **Fetch Publications & Metrics**: The tool queries OpenAlex, displays live **Total Papers**, **Total Citations**, and **h-index** metrics, and downloads the researcher's complete publication record using cursor pagination.\n"
    "4. **RetractionWatch Check**: Scans the publication list for retracted articles. This uses OpenAlex's retraction status and cross-checks the Crossref update API for retraction records verified at the individual paper (DOI) and ORCID level.\n"
    "5. **PubPeer Discussion Check**: Extracts DOIs from the publication list and queries the PubPeer API in batch. It displays any publications with comments, providing commenters' lists and direct links to read discussions on PubPeer."
)

st.write("")

# Section 6
st.subheader("6. Statistics", anchor="statistics")
st.markdown(
    "The **Statistics** page provides a visual overview and analytics dashboard of all conferences, organisers, topics, and external links stored in the MongoDB database.\n\n"
    "1. **Top-Level Metrics**: View summary counters for **Total Conferences**, **Unique Organisers**, **Conference Series**, and **Total Roles Assigned** across all indexed tracks.\n"
    "2. **Events & Series Charts**: Explore interactive bar charts showing the chronological distribution of **Events per Year** and the **Top Conference Series** in the database.\n"
    "3. **Organiser Demographics**: Inspect the **Most Frequent Organisers** table (listing affiliations, countries, number of events organised, and verification badges) alongside the **Top Organiser Countries** chart.\n"
    "4. **Topics & Linked Dataset Coverage**: Review the most frequent **Common Tracks & Topic Keywords**, and check the **Linked Dataset Matching Coverage** table showing the number and percentage of conferences matched to **DBLP**, **AIDA Dashboard**, and **ConfIDent**.\n"
    "5. **Event Loading Frequency**: At the bottom of the page, inspect how frequently events have been loaded into COCI over time. Use the controls to switch between **Daily**, **Weekly** *(default)*, **Monthly**, and **Yearly** grouping, and filter by **All time**, **Last month**, **Last 6 months**, or **Last year**."
)

st.write("")

# Section 7
st.subheader("7. System Status", anchor="system-status")
st.markdown(
    "The **System Status** page (accessible from the Hub landing page or the top-right settings gear `⚙️` menu) lets you monitor live service health directly inside COCI:\n\n"
    "1. **Build & Version Info**: Displays the deployed COCI version (also shown in the left sidebar under the live event and organiser counts) along with the active Git commit hash and date.\n"
    "2. **Service Connectivity**: Displays real-time operational badges and response latencies for **MongoDB**, **OpenAlex API**, **LLM API** (OpenRouter / OpenAI), **PubPeer API**, and **Retraction Watch (Crossref API)**.\n"
    "3. **Manual Refresh**: Click **🔄 Refresh Status** at any time to re-run all connectivity checks.\n\n"
    "*(Note: Protected **Curate** tools for editing/merging live database records and **Admin** tools for API quotas/credits and service restarts are also accessible to authorised users via the top-right settings gear `⚙️` menu.)*"
)

st.write("")

# Section 8
st.subheader("8. Writing a COCI-Friendly (or semi-structured) Call for Papers", anchor="coci-friendly-call-for-papers")
st.markdown(
    "While COCI can parse almost any plain-text Call for Papers, structuring your CFP cleanly maximises extraction accuracy, "
    "ensures complementary tracks automatically merge into the same event, and improves OpenAlex organiser matching. "
    "An ideal **COCI-friendly Call for Papers** follows three clear sections from top to bottom:\n\n"
    "1. **Event Metadata at the Very Top**: Start immediately with the full official **conference name**, **acronym**, **conference series**, "
    "**dates (including the 4-digit year)**, and **location (city and country)**. For standalone workshops, also state the parent event "
    "(`Co-located with: ...`). If the CFP is for a specific track (e.g., *Research Track*, *Resources Track*, *Ph.D. Symposium*), "
    "keep the main conference title at the top and place the track heading right beneath it.\n"
    "2. **Conference Information & Topics of Interest**: Follow with the scope of the event, submission details, and a clean bulleted list under "
    "**Topics of Interest** (COCI maps these topics semantically against the OpenAlex taxonomy via FAISS).\n"
    "3. **Organising Committee & Chairs Towards the End**: Group committee members under clear **role or track headings** "
    "(e.g., *General Chairs*, *Research Track Chairs*, *Program Committee*) and list each person on a separate line with their "
    "**Full Name, Affiliation, and Country**. Including explicit affiliations and countries dramatically improves OpenAlex author verification "
    "and ensures COCI records accurate historical countries directly from the CFP.\n\n"
    "#### Example COCI-Friendly Call for Papers Template"
)

st.code(
    """24th European Semantic Web Conference (ESWC 2027)
Conference Series: European Semantic Web Conference
Dates: May 23-27, 2027
Location: Limassol, Cyprus
Website: https://2027.eswc-conferences.org
(For standalone workshops only: Co-located with: 24th European Semantic Web Conference (ESWC 2027))

Call for Papers: Research Track

======================================================================
About the Conference
======================================================================
The European Semantic Web Conference (ESWC) is a major venue for discussing
the latest scientific results and technology innovations around semantic
technologies, knowledge graphs, and neuro-symbolic AI.

======================================================================
Topics of Interest
======================================================================
Topics of interest include, but are not limited to:
- Knowledge Graphs and Linked Data
- Ontology Engineering and Reasoning
- Semantic Web and Large Language Models
- Natural Language Processing for Knowledge Extraction
- Scholarly Knowledge Graphs and Science of Science
- Trust, Provenance, and Research Integrity

======================================================================
Organising Committee
======================================================================

General Chairs
- Jane Doe, The Open University, United Kingdom
- John Smith, University of Amsterdam, Netherlands

Research Track Chairs
- Maria Rossi, University of Bologna, Italy
- Lukas Weber, Karlsruhe Institute of Technology, Germany

Program Committee
- Aisha Patel, University of Edinburgh, United Kingdom
- Kenji Takahashi, University of Tokyo, Japan
""",
    language="text"
)

st.write("")

# Section 9
st.subheader("9. Nomenclature & Event Merging Guidelines", anchor="nomenclature-and-merging-guidelines")
st.markdown(
    "In the context of COCI, scholarly venues follow a well-defined hierarchy. "
    "Specifically, COCI models this structure explicitly so that conference editions, tracks, and satellite workshops stay cleanly organised.\n\n"
    "#### Core Definitions\n\n"
    "* **Conference Series**: A recurring, branded scholarly venue held periodically (typically annually or biennially) under a stable canonical name, independent of edition number, year, or location (e.g., *The Web Conference (TheWebConf)*, *International Semantic Web Conference (ISWC)*, *European Semantic Web Conference (ESWC)*).\n"
    "* **Conference Edition (Event)**: A single concrete occurrence of a Conference Series in a specific year and location (e.g., *TheWebConf 2022*, *ISWC 2025*). In COCI, each Conference Edition is stored as **one Event record** — either **standalone** (built from a single comprehensive CFP) or **merged** (assembled from multiple track-specific CFPs for that same edition).\n"
    "* **Track / Sub-Call**: A structural or thematic division *within* a single Conference Edition (e.g., *Research Track*, *Resources Track*, *In-Use Track*, *Industry Track*, *Ph.D. Symposium*, or domain tracks such as *Web*, *Social Media*, and *Semantics*). Tracks are parts of their parent Conference Edition, not independent events.\n"
    "* **Satellite Event (Workshop)**: An independent scholarly event hosted alongside a Conference Edition (linked in COCI via `co-located with`), with its own title, scope, and organising committee (e.g., *Sci-K 2022*, *Sci-K 2025*).\n"
    "* **Workshop Series**: A recurring series of a satellite workshop across multiple years (e.g., *Sci-K — Scientific Knowledge*). A Workshop Series is **independent** of any Conference Series and can migrate across different host conferences over time — for instance, *Sci-K* was originally co-located with *TheWebConf* and later moved to *ISWC*.\n"
    "* **Multi-Site (Distributed) Edition**: An exceptional case in which a very large conference takes place simultaneously across multiple geographic locations so authors can choose where to attend and present their work (e.g., *NeurIPS 2026* held concurrently in *Sydney*, *Paris*, and *Atlanta*). Because it is a single centralised event with a shared Call for Papers and the same organising committee, it is represented as **one merged Conference Edition** in COCI. Conversely, if two events carry a similar name but have **different organising committees** (and independent Calls for Papers), they represent distinct events and must remain split.\n\n"
    "#### What Should (and Should Not) Be Merged\n\n"
    "Merging is inherently delicate because automatic disambiguation depends on the consistency and quality of the structured metadata (`event_name`, `conference_series`, `year`, `location`, `colocated_with`) extracted by the LLM from heterogeneous CFP texts.\n\n"
    "##### Worth merging (into a single Conference Edition):\n"
    "  * Multiple Calls for Papers that clearly belong to the **same Conference Edition and year** — such as *Research Track*, *Resources Track*, *In-Use Track*, *Industry Track*, *Posters & Demos*, *Doctoral Consortium / Ph.D. Symposium*, or thematic tracks (*Web*, *Social Media*, *Semantics*, etc.).\n"
    "  * **Multi-site hubs of a single centralised edition** — when one large conference runs simultaneously across multiple cities (e.g., *NeurIPS* in *Sydney*, *Paris*, and *Atlanta*) under a shared Call for Papers and the same organising committee.\n"
    "  * Merging consolidates all committee members (preserving each organiser's specific `track_name`), topics, and raw CFP texts under one unified Event record.\n"
    "##### Should NOT be merged:\n"
    "  * **Satellite events / workshops into their host conference** (e.g., *Sci-K 2025* must remain a separate Event linked to *ISWC 2025* via `co-located with`, never merged into *ISWC 2025*).\n"
    "  * **Different editions of the same series** (e.g., *ISWC 2025* and *ISWC 2026* are separate Events under the same Conference Series).\n"
    "  * **Distinct workshops co-located at the same conference** (each workshop is its own Event and belongs to its own Workshop Series).\n"
    "  * **Similarly named events with different organising committees** — if two events share a similar name (or acronym) in the same year but have separate organising committees and independent governance, they must remain split.\n\n"
    "#### Visual Example: Conference Series, Merged Editions & Migrating Workshop Series\n\n"
    "Here is a conceptual model for how COCI organises these relationships:\n"
)

nomenclature_img_path = "assets/images/coci_nomenclature_merging.png"
if os.path.isfile(nomenclature_img_path):
    st.image(
        nomenclature_img_path,
        caption="Conceptual model: Conference Series, Standalone vs. Merged Conference Editions, and an independent Workshop Series migrating across host conferences.",
        width="stretch",
    )
else:
    st.info(f"📊 Diagram placeholder — save your exported figure to `{nomenclature_img_path}` to display it here.")

# Scroll to top button
st.markdown('<a href="#top" title="Scroll to top" class="coci-scroll-top">↑</a>', unsafe_allow_html=True)

st.write("")
vis.render_footer()
