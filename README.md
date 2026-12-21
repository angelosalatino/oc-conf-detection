# Conference Organisers and Content Identifier (COCI)

[![Python 3.12+](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/frontend-Streamlit-red.svg)](https://streamlit.io/)
[![MongoDB](https://img.shields.io/badge/database-MongoDB-green.svg)](https://www.mongodb.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

The **Conference Organisers and Content Identifier (COCI)** is an AI-powered system designed to automate the extraction, semantic enrichment, exploration, and integrity audit of academic **Call for Papers (CfPs)**, conference metadata, and scientific organising committees.

By combining modern Large Language Models (LLMs), semantic vector similarity (FAISS & SentenceTransformers), and authoritative scholarly registries (OpenAlex, DBLP, AIDA Dashboard, and ConfIDent), COCI transforms unstructured text into structured, searchable, and verified knowledge graphs.

---

## Table of Contents

- [Conference Organisers and Content Identifier (COCI)](#conference-organisers-and-content-identifier-coci)
  - [Table of Contents](#table-of-contents)
  - [Core Features](#core-features)
  - [Key Data Extracted](#key-data-extracted)
    - [Conference Metadata](#conference-metadata)
    - [Organiser Details](#organiser-details)
  - [Integrations and Knowledge Mapping](#integrations-and-knowledge-mapping)
    - [OpenAlex Profile Matching \& Verification](#openalex-profile-matching--verification)
    - [Semantic Topic Modeling \& FAISS Indexing](#semantic-topic-modeling--faiss-indexing)
    - [External Registries (DBLP, AIDA, ConfIDent)](#external-registries-dblp-aida-confident)
    - [Research Integrity Auditing (RetractionWatch \& PubPeer)](#research-integrity-auditing-retractionwatch--pubpeer)
  - [Storage Engines and Schema](#storage-engines-and-schema)
    - [Dual/Hybrid Storage Architecture](#dualhybrid-storage-architecture)
    - [Canonical Disambiguation \& Track-Aware Merging](#canonical-disambiguation--track-aware-merging)
  - [Guidelines for Preparing Call for Papers](#guidelines-for-preparing-call-for-papers)
  - [Organiser Matching Process](#organiser-matching-process)
  - [Application Portal Modules](#application-portal-modules)
  - [Protected Curate \& Admin Panels (`/Curate` \& `/Admin`)](#protected-curate--admin-panels-curate--admin)
  - [Database Management CLI Utilities](#database-management-cli-utilities)
  - [Getting Started](#getting-started)
    - [Prerequisites](#prerequisites)
    - [Installation](#installation)
    - [Configuration (`config.ini`)](#configuration-configini)
    - [Running the Application](#running-the-application)
  - [LLM Extraction Prompt](#llm-extraction-prompt)
  - [The Team \& Acknowledgements](#the-team--acknowledgements)

---

## Core Features

* **Automated CFP Parsing**: Deterministic (`temperature=0`) LLM extraction of full conference details, year, location, co-locations, tracks, organising committees, and call topics from uploaded `.txt` files (single or multi-file batch) or pasted raw text, keeping track/sub-call names out of `event_name` and `conference_series`.
* **Three Processing Execution Modes**: Support for **Cached** (instant retrieval), **Mild Force** (reuses LLM extraction, re-runs database and vector matching), and **Force** (full top-to-bottom recomputation).
* **Multi-CFP Merging & Deduplication**: Intelligently aggregates multiple Calls for Papers for the same event and year (both automatically via canonical matching and manually via the protected **Curate** panel), maintaining raw CFP history and merging committee members and topics.
* **Semantic Vector Topic Filtering**: High-dimensional semantic embeddings with interactive similarity threshold filtering against the OpenAlex topic taxonomy.
* **On-Demand Live `h-index` & Academic Integrity Auditing**: One-click batch **Get h-index** lookup from OpenAlex (reused automatically by **Audit Organisers** to avoid duplicate API calls), alongside real-time screening of researcher bibliographies against **Retraction Watch** (paper-level and ORCID verification) and **PubPeer** community review discussions.
* **Multi-Sheet Formatted Excel Export**: Downloads structured `.xlsx` workbooks containing conference summaries, audited organisers, topics, and tracks.
* **Comprehensive Analytics & System Status**: Macro-level database statistics (yearly distributions, series rankings, country demographics, linked open data coverage, and interactive daily/weekly/monthly/yearly event loading frequency) alongside a live **System Status** dashboard monitoring database/API connectivity (with protected API quota & credit tracking in **Admin**).

---

## Key Data Extracted

### Conference Metadata
- **`event_name`**: Full official title of the conference or workshop.
- **`conference_series`**: Recurring series name, normalized without edition or year.
- **`event_acronym`**: Official acronym (e.g., "ISWC", "K-CAP").
- **`colocated_with`**: Parent or co-located conference details.
- **`year`**: Scheduled calendar year.
- **`location`**: Host city and country.
- **`topics`**: List of scientific areas and research topics extracted from the CFP.
- **`enhanced_topics`**: Semantic OpenAlex topics mapped with cosine similarity scores.

### Organiser Details
Each individual in the committee is structured with:
- **`organiser_name`**: Full name of the committee member.
- **`organiser_affiliation`**: Stated academic institution or industry organisation. Verified affiliations cross-referenced with publication history are marked with a verification badge (✪).
- **`organiser_country`**: Canonical, full-form country name (standardized via `country_converter`, e.g., "United States", "United Kingdom", "Netherlands"). Preserves the country extracted from the Call for Papers whenever available, falling back to OpenAlex only when missing.
- **`track_name`**: Specific conference track or committee role (e.g., "General Chair", "Research Track", "Workshop Chair").
- **`affiliation_ror`**: Research Organization Registry (ROR) persistent identifier.
- **`openalex_page` / `openalex_name`**: Matched OpenAlex author profile identifier and display name.
- **`orcid`**: Verified ORCID identifier.
- **`h-index` *(dynamic, not persisted)***: Fetched live from OpenAlex `summary_stats` during event processing, via the on-demand **Get h-index** button (single batch request), or during **Audit Organisers** (automatically reusing already-fetched values to avoid duplicate OpenAlex API costs) without ever being saved to the database.

---

## Integrations and Knowledge Mapping

### OpenAlex Profile Matching & Verification
Organisers are cross-referenced against OpenAlex to identify global scholarly records:
1. **Quality Check**: Rejects homogeneous or default affiliations to prevent false positive matches.
2. **Institutional & Name Search**: Queries authors by institution first; falls back to Levenshtein fuzzy matching on alternative author names and publication counts.
3. **Affiliation Verification**: Validates stated affiliations against recent publication records. Verified matches are assigned a `verified: true` flag (✪).
4. **Identifier Extraction**: Enriches profiles with ROR and ORCID persistent URIs.

### Semantic Topic Modeling & FAISS Indexing
Extracted scientific topics are standardized to avoid keyword fragmentation:
1. Topics are transformed into dense vector embeddings using `SentenceTransformer`.
2. High-dimensional vector search queries a local **FAISS index** containing standardized OpenAlex research topics.
3. An interactive **Similarity Threshold** slider in the UI enables real-time filtering with instant persistence to database records.

### External Registries (DBLP, AIDA, ConfIDent)
Conferences are matched against persistent external academic indexes:
* **DBLP Computer Science Bibliography**: Links to official proceedings and historic publication volumes.
* **AIDA Dashboard**: Provides industry-academia collaborative metrics.
* **Conference ConfIDent**: Provides persistent event IDs and registry verification.

### Research Integrity Auditing (RetractionWatch & PubPeer)
COCI incorporates built-in scientific integrity auditing:
* **Cursor-Based Publication Fetch**: Downloads a researcher's complete bibliography from OpenAlex.
* **RetractionWatch Audits**: Scans publication DOIs and queries the Crossref update API (`update-type:retraction`), verified strictly at the individual paper (DOI) and author ORCID level to eliminate false positives.
* **PubPeer Discussion Checks**: Queries the PubPeer API in batch requests, providing direct links to post-publication peer review comments and discussion threads.
* **In-Event Committee Screening & Live `h-index`**: Below the organisers table, two compact action buttons sit side by side with an info icon (`ⓘ`) tooltip: **Get h-index** fetches live `h-index` values from OpenAlex for all mapped organisers in a single batch request (not saved to the database), and **Audit Organisers** fetches publication DOIs (reusing any already-collected `h-index` to avoid duplicate API costs) and screens committee members against RetractionWatch and PubPeer, displaying a visual `RW-PB` status summary (`✅` passed, `⚠️` retraction found, `💬` comments found) with deep-links to full researcher audit profiles.

---

## Storage Engines and Schema

### Dual/Hybrid Storage Architecture
Configured via `config.ini` (`type = file | mongodb | both`):
- **File Storage**: Saves individual conference JSON files under `processed_cfps/`.
- **MongoDB Storage**: Persists data across two collections:
  1. **`events`**: Contains the full document: progressive integer index (`_id`), array of source file stems (`filenames`), parallel array of raw CFP texts (`cfps`), raw `llm-output`, enriched `processed` schema, and ISO timestamps.
  2. **`events_index`**: High-speed index tracking `index`, `event_name`, `conference_series`, and `year` with compound unique constraints.
- **Hybrid Storage**: Concurrently writes to both local JSON files and MongoDB.

### Canonical Disambiguation & Track-Aware Merging
When processing a Call for Papers for an event and year that already exists in MongoDB (e.g., complementary tracks such as Research, Resources, In-Use, Workshops, and Ph.D. Symposium):
- **Canonical Event Matching (Same Year)**: Normalizes `event_name` and `conference_series` by stripping edition ordinals (`24th`), 4-digit years, parenthetical acronyms (`(ESWC)`), and punctuation — avoiding brittle acronym collisions (e.g. *ISWC* Wearable Computers vs. Semantic Web). A workshop/co-location guard ensures co-located workshops are never merged into a main conference, while online/virtual/TBA locations are treated as neutral.
  - **Tier 1 (Exact Canonical or Existing Filename Match)**: Auto-merges directly into the parent event and reloads the full merged record.
  - **Tier 2 (80%–99% Fuzzy Match)**: Pauses in **Add Events** to show candidate event(s) with match score and location status, letting you choose **🔗 Merge into this** or **➕ Save as a new event**.
- **All CFPs Preserved & Displayed**: Distinct CFP texts are always preserved and appended to the parallel `filenames` and `cfps` arrays (identical CFP texts update in place without duplicating). The **Read Call for Papers** tab displays every merged CFP in labeled collapsible sections, and **🔄 Rerun Process** (Force mode) offers a **Multi-CFP Strategy** (*Process each CFP separately & merge* vs. *Combine all CFPs into one call*).
- **Track-Aware Committee Merging**: Organisers are matched by ORCID, OpenAlex page, or normalized name. Existing records are enriched with missing attributes, `verified` status is preserved, generic tracks (`main`, `Other`) are upgraded when specific tracks arrive, and distinct track roles are combined (`Research Track Chair; Workshop Chair`). After merging, `OpenAlexWrapper.populate_missing_h_indices()` batch-fetches live `h-index` values for all mapped organisers in a single OpenAlex request (without persisting `h-index` to MongoDB).
- **Topic & Registry Consolidation**: Merges topic keyword lists (case-insensitive deduplication), retains the higher similarity score for mapped semantic OpenAlex topics, and merges external DBLP, AIDA, and ConfIDent metadata.

---

## Guidelines for Preparing Call for Papers

To maximise extraction accuracy and ensure complementary track CFPs automatically merge into the same event, format each `.txt` file as follows:

1. **Put the conference series/name, dates (including year), and location at the very top** of every file — even for track-specific calls (e.g., Ph.D. Symposium, Posters & Demos, Resources Track):
   ```text
   24th European Semantic Web Conference (ESWC)
   May 23-27, 2027 | Limassol, Cyprus

   Call for Papers: Research Track
   ```
   Placing the full series name, year, and location on the first lines guarantees consistent LLM extraction across tracks and dramatically increases automatic canonical merging accuracy.
2. **State the track title clearly** right below the header (e.g., `Call for Research Track Papers`, `Call for Workshops and Tutorials`) so COCI assigns accurate `track_name` labels to each organiser.
3. **Upload one `.txt` file per track if needed**: You do not need to manually concatenate track calls — upload each track's plain UTF-8 `.txt` file and COCI will merge organisers, tracks, topics, and all CFP texts under a single event record.
4. **Keep organiser affiliations and countries intact**: When countries are present in the CFP text, COCI prioritises them over OpenAlex (standardised to full canonical form) so historical event affiliations remain accurate.

---

## Organiser Matching Process

```
                      +-----------------------------+
                      |   Extracted Organiser from  |
                      |     Call for Papers text    |
                      +--------------+--------------+
                                     |
                                     v
                      +-----------------------------+
                      |  Affiliation Diversity Check|
                      +--------------+--------------+
                                     |
                  +------------------+------------------+
                  |                                     |
     (Has Valid Affiliation)               (No / Low-Quality Affiliation)
                  |                                     |
                  v                                     v
   +------------------------------+     +-------------------------------+
   |   Search OpenAlex Authors    |     |    Search OpenAlex Authors    |
   |    filtered by Institution   |     |         by Name Only          |
   +--------------+---------------+     +---------------+---------------+
                  |                                     |
          (Match Found?)                        (Multiple Matches?)
           /          \                                 |
        (Yes)         (No)                              v
         /              \               +-------------------------------+
        v                v              |  Fuzzy Match Alternative Names|
+---------------+  +------------+       |   Ranked by Publication Count |
| Verify Recent |  | Fallback to|       +---------------+---------------+
| Publications  |  | Name Search|                       |
+-------+-------+  +-----+------+                       |
        |                |                              |
        +----------------+------------------------------+
                                 |
                                 v
                 +-------------------------------+
                 |  Enrich ORCID, ROR, OpenAlex  |
                 |   Canonical Country Full Form |
                 +-------------------------------+
```

A detailed graphical flowchart is available at [`assets/images/flowchart.png`](assets/images/flowchart.png).

---

## Application Portal Modules

COCI is organized into 6 primary interactive modules accessible via the Hub landing page, custom `st.navigation()` sidebar (which also displays a brief COCI overview, live indexed event/organiser counts, and the current version from `VERSION`), and a floating top-right settings gear (`⚙️`) popover on every page:

1. **Add Events**: Consolidated into two tabs:
   - **📄 Upload Files**: Upload a single plain `.txt` Call for Papers (which opens directly into the full interactive event visualisation once finished) or multiple `.txt` files at once (sequential batch processing with a live progress log, automatic Tier 1 canonical merging, and a persistent summary list with **Explore ↗** buttons opening each event in a new tab via `Explore_Events?event_id=...`). Supports **Cached**, **Mild Force**, and **Force** execution modes.
   - **📋 Paste Call for Papers**: Paste raw Call for Papers text directly (processed in **Force** mode) without needing to save a `.txt` file first.
   Both workflows display structured results (including live OpenAlex `h-index` for mapped organisers) and an interactive **Read Call for Papers** viewer with an in-place **🔄 Rerun Process** popover.
2. **Explore Events**: Toggle between **Conference Events** and **Conference Series** browsing, or deep-link directly to an event via `?event_id=...`. Search by title, acronym, series, or research topics (with a strict **60% relevance match filter** and lightbulb topic badges), click **Show recently added** for the 10 newest events/series, or click **I'm feeling lucky** to sample 10 random entries. Selecting a **Conference Series** (or navigating via deep-link `Explore_Events?series=...` from any event header card) displays all editions belonging to that series sorted by year, followed by all linked **Co-located / Satellite Events**. Clicking `co-located with` in a workshop's header card routes to `Explore_Events?colocated=...`, which searches across both conference series and event names and displays the matching conference event(s) alongside all sibling co-located workshops. In event details, organiser **Names** link directly to their COCI profile page (`Search_Organiser`), accompanied by a dedicated **OpenAlex** ID column, a compact **Get h-index** button (live OpenAlex batch lookup), and an **Audit Organisers** button (reusing any already-fetched `h-index`) with an info icon (`ⓘ`) tooltip at the end of the row.
3. **Search Organiser**: Aggregates unique organisers database-wide and supports direct deep-linking (`?organiser_key=...`). Features dual-tab profiles displaying an organiser's historical conferences and an on-demand **Researcher Audit** (with live Total Papers, Total Citations, and `h-index`).
4. **Audit Researcher**: Dedicated research integrity tool. Queries OpenAlex author profiles (showing `h-index` on search cards and in the audit header), downloads complete publication bibliographies, and conducts automated **RetractionWatch** and **PubPeer** checks. Supports direct URL deep-linking (`?author_id=...`).
5. **Statistics**: Macro-analytics dashboard displaying comma-formatted totals (conferences, unique scholars, series, roles), distribution of events per year, top series, country demographics, external dataset matching coverage (**DBLP**, **AIDA**, **ConfIDent**), and an interactive **Event Loading Frequency** diagram (**Daily / Weekly / Monthly / Yearly** with **All time / Last month / Last 6 months / Last year** range filtering).
6. **System Status**: Accessible via the Hub card, the top-right settings gear (`⚙️`) popover, or `/Status` (hidden from the left sidebar via `st.navigation(..., position="hidden")`). Live monitoring dashboard displaying the deployed software version (`VERSION`) and Git commit hash/date, plus operational status and response latency for **MongoDB**, **OpenAlex API**, **LLM API** (OpenRouter / OpenAI), **PubPeer API**, and **Retraction Watch (Crossref API)**.

---

## Protected Curate & Admin Panels (`/Curate` & `/Admin`)

COCI separates live-data curation from infrastructure administration into two password-protected pages, both hidden from the sidebar navigation menu (via `st.navigation(..., position="hidden")` and `.streamlit/config.toml` `showSidebarNavigation = false`) and accessible via the top-right settings gear (`⚙️`) popover or directly at `/Curate` and `/Admin`:

* **Shared Password Gate & Persistent Sessions (`classes/admin_auth.py`)**: Authenticates against `[ADMIN] password` in `config.ini` using constant-time comparison (`hmac.compare_digest`), and persists the session via an HMAC-signed browser cookie (`coci_admin_session`) whose duration is configurable with `[ADMIN] session_hours` (defaults to `24` hours). Signing in or clicking **🔒 Log Out** on either page applies to both, and sessions survive browser refreshes, idle disconnects, and service restarts.
* **Curate (`pages/97_Curate.py`, `/Curate`)** — Live Data Management:
  * **🗄️ Database Inspector & Safe Delete**: Browse and filter all MongoDB records (`events` and `events_index`), click **🔄 Refresh** at any time to reload counts and tables after merges or edits, inspect full `processed` JSON, provenance metadata (`filenames`, CFP counts/lengths, timestamps), and raw `llm-output` JSON, or permanently delete a record from both collections after typing its numeric ID to confirm.
  * **🔗 Merge Two Events**: Manually combine a duplicate or track-specific **Source Event** into a **Target Event** (e.g., if two events were split due to slightly different names or series). The **Target Event** always takes precedence for `event_name`, `conference_series`, `event_acronym`, `year`, `location`, and `colocated_with` (Source fills only empty fields), while all organisers (track-aware), topics, external registry links, filenames, and distinct CFP texts are merged into Target and the Source record is removed from both `events` and `events_index`.
* **🛠️ Admin (`pages/99_Admin.py`, `/Admin`)** — API Quotas & Service Control:
  * **💳 API Quotas & Credits** *(first tab)*: Live monitoring of your OpenAlex daily budget (with progress bar and midnight UTC reset countdown) and OpenRouter/OpenAI API credit balances, with a **🔄 Refresh Quotas** button.
  * **🔄 Service Control (Restart COCI)** *(second tab)*: Displays live `systemctl is-active` status, PID, uptime, and start time for `coci.service` and provides a confirmation-gated **🔄 Restart COCI Service** button. Because `coci.service` uses `Restart=always`, the button exits the Streamlit process cleanly so `systemd` automatically launches a fresh instance (~5 seconds) without requiring `sudo` or root privileges.

---

## Database Management CLI Utilities

A complete suite of database maintenance tools is provided in `service/db_utilities/`:

* **Export Database**:
  ```bash
  python service/db_utilities/export_mongodb.py --output coci_backup.json.gz
  ```
* **Import Database**:
  ```bash
  python service/db_utilities/import_mongodb.py coci_backup.json.gz --drop --force
  ```
* **Batch Import Processed CFPs Folder**:
  ```bash
  python service/db_utilities/import_processed_cfps.py --folder service/processed_cfps
  ```
* **Batch Country Standardization**:
  Standardizes country names across all database records to full canonical form with automated pre-run backup:
  ```bash
  # Preview transformations safely
  python service/db_utilities/standardize_countries.py --dry-run

  # Apply standardization to MongoDB and local JSON files
  python service/db_utilities/standardize_countries.py --folder service/processed_cfps
  ```

---

## Getting Started

### Prerequisites
* Python 3.12 or 3.13
* MongoDB instance (optional, required for MongoDB/hybrid storage modes):
  ```bash
  brew services start mongodb-community
  ```

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/angelosalatino/oc-conf-detection.git
   cd oc-conf-detection
   ```

2. Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install required packages:
   ```bash
   pip install -r requirements.txt
   ```

### Configuration (`config.ini`)
Copy `config_sample.ini` to `config.ini` in the root directory:
```bash
cp config_sample.ini config.ini
```

Configure your API keys and storage parameters:
```ini
[DEFAULT]
api_url = https://openrouter.ai/api/v1
api_key = YOUR_OPENROUTER_OR_OPENAI_KEY
model = openai/gpt-4o

[OPENALEX]
openalex_api = YOUR_OPENALEX_API_KEY

[APP]
app_name = Conference Organisers and Content Identifier
app_acronym = COCI

[FOLDERS]
destination_folder = processed_cfps

[TEAM]
email = your.email@example.ac.uk
website = https://your-lab-website.org
description = Your Research Group

[STORAGE]
# Options: file, mongodb, both
type = both

[MONGODB]
uri = mongodb://localhost:27017/
db_name = coci

[ADMIN]
password = YOUR_STRONG_ADMIN_PASSWORD
service_name = coci.service
session_hours = 24
```

### Running the Application
Launch the Streamlit portal:
```bash
streamlit run COCI.py
```

or

```bash
# from terminal
python -m streamlit run COCI.py
```

---

## LLM Extraction Prompt

Below is the core system prompt utilized by the orchestrator to extract structured entities from Call for Papers texts:

```text
In this prompt, you will receive a Call for Papers of a scientific event. Your task is to parse it, and identify some crucial elements.

You must be exhaustive when extracting people. Extract **ALL** organisers, chairs, committee members, and track chairs listed in the text. Do not leave anyone out.

For each person extracted:
- 'organiser_name': The full name.
- 'organiser_affiliation': The institution or company.
- 'organiser_country': The country of the institution (infer if necessary/possible).
- 'track_name': The specific role (e.g., 'General Chair', 'Program Chair') or the track they are associated with (e.g., 'Research Track', 'Demo Track'). If they are part of the general Program Committee, use 'Program Committee'.

Extract:
- the event name and its acronym (NOTE: if the Call for Papers is for a specific track or sub-call of a conference — such as Research Track, Industry Track, Resources Track, In-Use Track, Posters & Demos, Doctoral Consortium, Ph.D. Symposium, or Tutorials — use the main conference name as 'event_name' and DO NOT append the track or sub-call name; record the track in each organiser's 'track_name' instead. Only use a workshop's own title when the CFP is for an independent, standalone workshop co-located with a parent conference);
- the conference series (without edition number, year, acronym, or any track/sub-call name);
- any co-located events;
- the year of the event;
- the location of the event;
- the list of topics of interest;
- the list of all organisers/people.

<call_for_papers>
{cfp.text}
</call_for_papers>
```


---

## The Team & Acknowledgements

Developed by the **[Knowledge Media Institute (KMi)](https://kmi.open.ac.uk/)** of **The Open University** in collaboration with **Springer Nature**.

For inquiries or contributions, please contact:
* **Angelo Salatino** — `angelo.salatino@open.ac.uk`
