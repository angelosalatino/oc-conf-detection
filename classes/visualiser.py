import streamlit as st
import pandas as pd
from io import BytesIO
import base64
import os
import html
import subprocess
from pathlib import Path
import requests
import pyalex
from pyalex import Authors, Works
from .conference import Conference


def get_app_version() -> str:
    """Read the software version from the root VERSION file."""
    try:
        version_file = Path(__file__).resolve().parent.parent / "VERSION"
        if version_file.is_file():
            val = version_file.read_text(encoding="utf-8").strip()
            if val:
                return val
    except Exception:
        pass
    return "unknown"


@st.cache_data(ttl=300, show_spinner=False)
def get_app_build_info() -> dict:
    """Return software version plus optional Git short commit hash and date."""
    repo_root = str(Path(__file__).resolve().parent.parent)
    info = {
        "version": get_app_version(),
        "commit": None,
        "commit_date": None,
    }
    try:
        info["commit"] = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_root,
            stderr=subprocess.DEVNULL,
            timeout=2,
            text=True,
        ).strip() or None
        info["commit_date"] = subprocess.check_output(
            ["git", "show", "-s", "--format=%cs", "HEAD"],
            cwd=repo_root,
            stderr=subprocess.DEVNULL,
            timeout=2,
            text=True,
        ).strip() or None
    except Exception:
        pass
    return info


@st.cache_data(ttl=60, show_spinner=False)
def _get_sidebar_db_counts(mongo_uri: str, db_name: str):
    try:
        import pymongo
        client = pymongo.MongoClient(mongo_uri, serverSelectionTimeoutMS=1500)
        db = client[db_name]
        cursor = db["events"].find(
            {},
            {
                "_id": 1,
                "processed.organisers.organiser_name": 1,
                "processed.organisers.orcid": 1,
                "processed.organisers.openalex_page": 1,
            },
        )
        n_events = 0
        unique_org_keys = set()
        for doc in cursor:
            n_events += 1
            for org in doc.get("processed", {}).get("organisers", []):
                name = str(org.get("organiser_name", "")).strip()
                if not name:
                    continue
                orcid = str(org.get("orcid", "")).strip()
                openalex = str(org.get("openalex_page", "")).strip()
                unique_org_keys.add(orcid or openalex or name.lower())
        return n_events, len(unique_org_keys)
    except Exception:
        return None


class CoreVisualiser:
    def __init__(self):
        pass

    def card(self, title: str, value: str = "", color: str = "#f0f2f6") -> None:
        st.html(f"""<div class="card text-center mb-3" style="background-color: {color};">
              <div class="card-body">
                  <h4 class="card-title" style="padding: 0;">{title}</h4>
                  <p class="card-text">{value}</p>
              </div>
            </div>
            """)

    def card_w_l(self, title: str, value: str = "", link: str = "", link_text: str = "Visit", color: str = "#f0f2f6") -> None:
        image_url = ""
        if title == "DBLP": image_url = "assets/images/dblp_total.png"
        elif title == "AIDA Dashboard": image_url = "assets/images/AIDA-dashboard.png"
        elif title == "ConfIDent": image_url = "assets/images/ConfIDent_TIB_Logo.png"
        else: print(f"Error. Card creation requested with title {title}")

        html_bit = f"""<div class="card text-center mb-3" style="background-color: {color};">
                 <div class="card-header">
                   <img class="logo" src={self.render_image(image_url)}/>
                 </div>
              <div class="card-body">
                  <h4 class="card-title" style="padding: 0;">{title}</h4>
                  <p class="card-text">{value}</p>
                  """
        if len(link) > 0:
            html_bit += f"""<a href="{link}" class="btn oc-btn" target="_blank">{link_text}</a>"""

        html_bit += "</div></div>"
        st.write(html_bit, unsafe_allow_html=True)

    def remote(self, url: str) -> None:
        st.markdown(f'<link href="{url}" rel="stylesheet">', unsafe_allow_html=True)

    def local(self, file_name: str) -> None:
        with open(file_name) as f:
            st.markdown(f'<style>{f.read()}</style>', unsafe_allow_html=True)

    def add_logo(self):
        image_string = self.render_image('assets/images/coci_logo.png')
        visible_nav_pages = st.session_state.get("_visible_nav_pages")
        if visible_nav_pages:
            st.markdown(
                f"""
                <div style="padding: 4px 0 14px 0;">
                    <img src="{image_string}" alt="COCI Logo" style="width: 240px; max-width: 100%; height: auto; display: block;" />
                </div>
                """,
                unsafe_allow_html=True,
            )
            for p in visible_nav_pages:
                st.page_link(p, label=p.title, width="stretch")
            st.markdown("<hr style='margin: 12px 0 8px 0; border: none; border-top: 1px solid rgba(24, 54, 66, 0.14);' />", unsafe_allow_html=True)
        else:
            st.markdown(
                """
                <style>
                    [data-testid="stSidebarNav"] {
                        background-image: url(%s);
                        background-repeat: no-repeat;
                        padding-top: 150px;
                        background-position: 20px 0px;
                        background-size: 240px 120px;
                    }
                </style>
                """ % image_string,
                unsafe_allow_html=True,
            )
        stats_html = ""
        try:
            cfg = st.session_state.get("config")
            if cfg is not None:
                storage_type = cfg.get("STORAGE", "type", fallback="file").split("#")[0].split(";")[0].strip().lower()
                if storage_type in ["mongodb", "both"]:
                    uri = cfg.get("MONGODB", "uri", fallback="mongodb://localhost:27017/")
                    db_name = cfg.get("MONGODB", "db_name", fallback="coci")
                    counts = _get_sidebar_db_counts(uri, db_name)
                    if counts is not None:
                        n_events, n_orgs = counts
                        stats_html = (
                            f'<p style="margin-top: 10px; margin-bottom: 0;">'
                            f'Currently, <strong style="color: #183642;">{n_events:,}</strong> events are indexed in COCI, '
                            f'and <strong style="color: #183642;">{n_orgs:,}</strong> unique organisers.'
                            f'</p>'
                        )
        except Exception:
            pass

        app_version = get_app_version()
        version_html = (
            f'<p style="margin-top: 10px; margin-bottom: 0; font-size: 12.5px; color: #7a8b95;">'
            f'Version <strong style="color: #183642;">{html.escape(app_version)}</strong>'
            f'</p>'
            if app_version and app_version != "unknown"
            else ""
        )

        st.markdown(
            f"""
            <div style="
                margin-top: 8px;
                padding-top: 6px;
                font-size: 14px;
                line-height: 1.55;
                color: #5a6b75;
            ">
                <p style="margin: 0;">
                    <strong style="color: #183642;">COCI</strong>
                    <em>(Conference Organisers and Content Identifier)</em> uses AI and scholarly registries
                    to extract, explore, and audit conference metadata, topics, and organising committees
                    from Calls for Papers.
                </p>
                {stats_html}
                {version_html}
            </div>
            """,
            unsafe_allow_html=True,
        )

    def add_header(self, text: str, level: int = 2):
        st.markdown(f"<h{level}>{text}</h{level}>", unsafe_allow_html=True)

    def render_image(self, filepath: str) -> str:
        mime_type = filepath.split('.')[-1:][0].lower()
        with open(filepath, "rb") as f:
            content_b64encoded = base64.b64encode(f.read())
            image_string = "data:image/png;base64," + content_b64encoded.decode("utf-8")
        return image_string[:-2]

    def get_image_as_base64(self, path):
        try:
            with open(path, "rb") as image_file:
                encoded = base64.b64encode(image_file.read()).decode()
                ext = os.path.splitext(path)[1].lower()
                mime = "image/jpeg" if ext in [".jpg", ".jpeg"] else "image/png"
                return f"data:{mime};base64,{encoded}"
        except Exception:
            return "https://via.placeholder.com/120x40?text=Image+Not+Found"

    def render_footer(self):
        footer = f"""
        <style>
        .custom-footer {{
            position: fixed;
            left: 0;
            bottom: 0;
            width: 100%;
            background-color: #183642;
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 20px 150px;
            border-top: 1px solid #eaeaea;
            z-index: 999999;
        }}
        .custom-footer img {{
            height: 50px;
            object-fit: contain;
        }}
        /* Hide Streamlit default footer so it doesn't overlap */
        footer {{visibility: hidden;}}
        </style>
        <div class="custom-footer">
            <div>
                <img src="{self.get_image_as_base64('assets/logos/KMi-logo-white.png')}" alt="KMi Logo">
            </div>
            <div>
                <img src="{self.get_image_as_base64('assets/logos/ou-logo-white.png')}" alt="Open University Logo">
            </div>
            <div>
                <img src="{self.get_image_as_base64('assets/logos/sn-logo-white.png')}" alt="Springer Nature Logo">
            </div>
        </div>
        """
        st.markdown(footer, unsafe_allow_html=True)
        self.render_settings_menu()

    def render_settings_menu(self):
        menu_html = """
        <style>
        .coci-settings-wrap {
            position: fixed;
            top: 64px;
            right: 24px;
            z-index: 999998;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .coci-settings-btn {
            width: 38px;
            height: 38px;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.94);
            border: 1px solid #d5dfe5;
            box-shadow: 0 2px 8px rgba(24, 54, 66, 0.10);
            display: flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            color: #183642;
            transition: background 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
            outline: none;
        }
        .coci-settings-btn svg {
            width: 19px;
            height: 19px;
            transition: transform 0.35s ease;
        }
        .coci-settings-wrap:hover .coci-settings-btn,
        .coci-settings-wrap:focus-within .coci-settings-btn {
            background: #183642;
            border-color: #183642;
            color: #ffffff;
            box-shadow: 0 4px 12px rgba(24, 54, 66, 0.22);
        }
        .coci-settings-wrap:hover .coci-settings-btn svg,
        .coci-settings-wrap:focus-within .coci-settings-btn svg {
            transform: rotate(45deg);
        }
        .coci-settings-popover-bridge {
            position: absolute;
            top: 38px;
            right: 0;
            padding-top: 8px;
            opacity: 0;
            visibility: hidden;
            transform: translateY(-4px);
            transition: opacity 0.18s ease, transform 0.18s ease, visibility 0.18s ease;
            pointer-events: none;
        }
        .coci-settings-wrap:hover .coci-settings-popover-bridge,
        .coci-settings-wrap:focus-within .coci-settings-popover-bridge {
            opacity: 1;
            visibility: visible;
            transform: translateY(0);
            pointer-events: auto;
        }
        .coci-settings-popover {
            min-width: 175px;
            background: #ffffff;
            border: 1px solid #dce4e8;
            border-radius: 10px;
            box-shadow: 0 8px 24px rgba(24, 54, 66, 0.14);
            padding: 6px;
            display: flex;
            flex-direction: column;
            gap: 2px;
        }
        .coci-settings-item {
            display: flex;
            align-items: center;
            gap: 9px;
            padding: 8px 12px;
            border-radius: 7px;
            font-size: 14px;
            font-weight: 500;
            color: #183642 !important;
            text-decoration: none !important;
            transition: background 0.15s ease, color 0.15s ease;
            white-space: nowrap;
        }
        .coci-settings-item:hover {
            background: #edf3f6;
            color: #183642 !important;
            text-decoration: none !important;
        }
        </style>
        <div class="coci-settings-wrap">
            <div class="coci-settings-btn" tabindex="0" title="Settings & System" aria-label="Settings & System">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="12" cy="12" r="3"></circle>
                    <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
                </svg>
            </div>
            <div class="coci-settings-popover-bridge">
                <div class="coci-settings-popover">
                    <a href="Status" target="_self" class="coci-settings-item">
                        <span>📡</span><span>System Status</span>
                    </a>
                    <a href="Admin" target="_self" class="coci-settings-item">
                        <span>🛠️</span><span>Admin</span>
                    </a>
                </div>
            </div>
        </div>
        """
        st.markdown(menu_html, unsafe_allow_html=True)


class ConferenceVisualiser(CoreVisualiser):
    def display_main(self, conf: Conference, filename: str = None, storage = None) -> None:
        organisers_data = conf.organisers.to_dict() if conf.organisers else []
        organisers_df = pd.DataFrame.from_dict(organisers_data)

        expected_columns = [
            "organiser_name", "openalex_name", "openalex_page", "orcid",
            "organiser_affiliation", "affiliation_ror", "organiser_country",
            "h_index", "track_name", "verified"
        ]
        organisers_df = organisers_df.reindex(columns=expected_columns)

        organisers_df = organisers_df.rename(columns={"organiser_name": "Name",
                                            "organiser_affiliation": "Affiliation",
                                            "organiser_country": "Country",
                                            "track_name": "Track",
                                            "affiliation_ror": "ROR",
                                            "openalex_page": "OpenAlex Profile",
                                            "orcid": "ORCID",
                                            "openalex_name": "OpenAlex Name",
                                            "h_index": "h-index"
                                            })

        if "h-index" in organisers_df.columns:
            organisers_df["h-index"] = pd.to_numeric(organisers_df["h-index"], errors="coerce")

        if "Country" in organisers_df.columns:
            try:
                import country_converter as coco
                def standardize_country_val(c):
                    if pd.notnull(c) and str(c).strip() and str(c).strip().lower() not in ["none", "nan"]:
                        std = coco.convert(names=str(c).strip(), to='name_short', not_found=None)
                        if std and str(std).strip() and str(std).lower() != "not found":
                            return str(std).strip()
                        return str(c).strip()
                    return ""
                organisers_df["Country"] = organisers_df["Country"].apply(standardize_country_val)
            except Exception:
                pass

        def check_series(x):
            for i in x:
                if isinstance(i, bool) and i is True:
                    return True
                elif not isinstance(i, bool) and pd.notnull(i) and len(str(i)) > 0:
                    return True
            return False

        final_list_columns = organisers_df.apply(lambda x: check_series(x), axis=0)
        organisers_df = organisers_df[final_list_columns[final_list_columns==True].index]
        if not organisers_df.empty:
            organisers_df.index = range(1, len(organisers_df) + 1)

        conf_info = dict()
        conf_info["Event"] = conf.name
        conf_info["Acronym"] = conf.acronym
        conf_info["Conference Series"] = conf.series
        if len(conf.colocated) > 0: conf_info["Co-located with"] = conf.colocated
        conf_info["Location"] = conf.location
        if conf.dblp: conf_info["DBLP url"] = conf.dblp.get('url', '')
        if conf.aida: conf_info["AIDA url"] = conf.aida.get('url', '')
        if conf.confident: conf_info["ConfIDent url"] = conf.confident.get('url', '')

        conf_info_df = pd.DataFrame(conf_info.items(), columns=['Info', 'Value'])

        description = ""
        if len(conf.series) > 0:
            import urllib.parse
            encoded_series = urllib.parse.quote(conf.series.strip(), safe="")
            description += f"<a href='Explore_Events?series={encoded_series}' target='_self' style='color: #183642; text-decoration: underline;'>{html.escape(conf.series)}</a>"
        if len(conf.acronym) > 0:
            description += f" ({html.escape(conf.acronym)})"
        if len(conf.colocated) > 0:
            import urllib.parse
            encoded_colocated = urllib.parse.quote(conf.colocated.strip(), safe="")
            description += f"<br> co-located with <a href='Explore_Events?colocated={encoded_colocated}' target='_self' style='color: #183642; text-decoration: underline;'>{html.escape(conf.colocated)}</a>"
        if len(conf.location) > 0:
            description += f"<br> held in {conf.location}"
        if len(conf.year) > 0:
            description += f" ({conf.year} edition)"

        self.card(conf.name, description)

        organisers_mod = organisers_df.copy(deep=True)
        if 'verified' in organisers_mod:
            organisers_mod.loc[organisers_mod['verified'] == True, 'Affiliation'] = organisers_mod['Affiliation'] + ' ✪'
            organisers_mod = organisers_mod.drop(columns=['verified'])

        conf_key = filename or getattr(conf, 'acronym', 'default') or 'default'
        audit_state_key = f"audit_results_{conf_key}"
        h_index_state_key = f"h_index_results_{conf_key}"
        if audit_state_key not in st.session_state:
            st.session_state[audit_state_key] = None
        if h_index_state_key not in st.session_state:
            st.session_state[h_index_state_key] = None

        h_index_dict = st.session_state[h_index_state_key]
        if h_index_dict is not None:
            def get_cached_h_index(row):
                existing = row.get("h-index") if "h-index" in row else None
                if pd.notnull(existing) and str(existing).strip() != "":
                    return existing
                name = str(row.get("Name", "")).strip()
                openalex = str(row.get("OpenAlex Profile", "")).strip().rstrip("/") if "OpenAlex Profile" in row else ""
                short_id = openalex.split("/")[-1] if openalex else ""
                val = h_index_dict.get(openalex)
                if val is None and short_id:
                    val = h_index_dict.get(short_id)
                if val is None:
                    val = h_index_dict.get(name)
                return val if val is not None else existing

            fetched_h_col = pd.to_numeric(organisers_mod.apply(get_cached_h_index, axis=1), errors="coerce")
            if fetched_h_col.notna().any():
                organisers_mod["h-index"] = fetched_h_col

        audit_dict = st.session_state[audit_state_key]
        if audit_dict is not None:
            # Map combined audit status to organisers_mod: [RW_emoji PB_emoji] with link to Audit_Researchers
            def get_rwpb_value(row):
                name = str(row.get("Name", "")).strip()
                openalex = str(row.get("OpenAlex Profile", "")).strip() if "OpenAlex Profile" in row else ""
                entry = audit_dict.get(openalex) or audit_dict.get(name)
                if not entry or not isinstance(entry, dict):
                    return "—"
                rw = entry.get("rw", "➖")
                pb = entry.get("pb", "➖")

                # If OpenAlex Profile is available, format as LinkColumn cell with fragment #emoji emoji 🔗
                if openalex and openalex.startswith("http"):
                    import urllib.parse
                    encoded_id = urllib.parse.quote(openalex, safe="")
                    # Deep-link to Audit_Researchers
                    target_url = f"Audit_Researchers?author_id={encoded_id}"
                    return f"{target_url}#{rw} {pb} 🔗"
                else:
                    return f"#{rw} {pb}"

            organisers_mod["RW-PB"] = organisers_mod.apply(get_rwpb_value, axis=1)

            # Dynamically populate h-index from live OpenAlex audit results (not persisted to DB)
            def get_audit_h_index(row):
                existing = row.get("h-index") if "h-index" in row else None
                if pd.notnull(existing) and str(existing).strip() != "":
                    return existing
                name = str(row.get("Name", "")).strip()
                openalex = str(row.get("OpenAlex Profile", "")).strip() if "OpenAlex Profile" in row else ""
                entry = audit_dict.get(openalex) or audit_dict.get(name)
                if entry and isinstance(entry, dict) and entry.get("h_index") is not None:
                    return entry["h_index"]
                return existing

            audit_h = pd.to_numeric(organisers_mod.apply(get_audit_h_index, axis=1), errors="coerce")
            if audit_h.notna().any():
                organisers_mod["h-index"] = audit_h

        head_col, toggle_col = st.columns([4, 1], vertical_alignment="bottom")
        with head_col:
            self.add_header("Organisers")
        with toggle_col:
            comprehensive_view = st.toggle("Comprehensive view", value=False, key=f"org_toggle_{conf_key}")

        if organisers_mod.empty:
            st.write("No organisers found.")
        else:
            country_series = (
                organisers_mod.get("Country", pd.Series(dtype=object))
                .dropna()
                .astype(str)
                .str.strip()
            )
            valid_countries = country_series[
                (country_series != "") & (~country_series.str.lower().isin(["none", "nan"]))
            ]
            country_counts = valid_countries.value_counts()
            sorted_countries = sorted(country_counts.items(), key=lambda x: (-x[1], x[0]))
            country_items = [f"{c} ({cnt})" for c, cnt in sorted_countries]

            num_orgs = len(organisers_mod)
            org_label = "organiser" if num_orgs == 1 else "organisers"

            if len(country_items) > 1:
                st.markdown(f"Found {num_orgs} {org_label} from different countries: {', '.join(country_items)}")
            elif len(country_items) == 1:
                st.markdown(f"Found {num_orgs} {org_label} from {country_items[0]}")
            else:
                st.markdown(f"Found {num_orgs} {org_label}")

            import urllib.parse

            def format_researcher_page_link(row):
                name = str(row.get("Name", "")).strip()
                orcid = str(row.get("ORCID", "")).strip() if "ORCID" in row and pd.notnull(row.get("ORCID")) else ""
                openalex = str(row.get("OpenAlex Profile", "")).strip() if "OpenAlex Profile" in row and pd.notnull(row.get("OpenAlex Profile")) else ""
                org_key = orcid or openalex or name.lower()
                encoded_key = urllib.parse.quote(org_key, safe="")
                return f"Search_Organiser?organiser_key={encoded_key}#{name}"

            def clean_openalex_url(val):
                if pd.notnull(val) and str(val).strip().startswith("http"):
                    return str(val).strip().rstrip("/")
                return ""

            if not comprehensive_view:
                # Simplified view (default): Name (links to Search_Organiser profile), Affiliation, Country, Track, OpenAlex, [h-index], [RW-PB]
                simple_df = organisers_mod.copy(deep=True)
                if "OpenAlex Profile" in simple_df.columns:
                    simple_df["OpenAlex"] = simple_df["OpenAlex Profile"].apply(clean_openalex_url)

                simple_cols = [c for c in ["Name", "Affiliation", "Country", "Track", "OpenAlex", "h-index", "RW-PB"] if c in simple_df.columns]
                df_to_show = simple_df[simple_cols].copy(deep=True)
                df_to_show["Name"] = simple_df.apply(format_researcher_page_link, axis=1)

                col_cfg = {
                    "Name": st.column_config.LinkColumn(
                        "Name",
                        help="Click to open organiser profile (organised events & researcher audit)",
                        display_text=r"#(.*)"
                    )
                }
                if "OpenAlex" in df_to_show.columns:
                    col_cfg["OpenAlex"] = st.column_config.LinkColumn(
                        "OpenAlex",
                        help="OpenAlex author ID (links to OpenAlex profile)",
                        display_text=r"https://openalex\.org/(.*)"
                    )
                if "h-index" in df_to_show.columns:
                    col_cfg["h-index"] = st.column_config.NumberColumn(
                        "h-index",
                        help="Author h-index from OpenAlex",
                        format="%d"
                    )
                if "RW-PB" in df_to_show.columns:
                    col_cfg["RW-PB"] = st.column_config.LinkColumn(
                        "RW-PB",
                        help="RetractionWatch & PubPeer audit. Click 🔗 to open full Researcher Audit profile.",
                        display_text=r"#(.*)"
                    )

                st.dataframe(
                    df_to_show,
                    column_config=col_cfg,
                    width=1920
                )
            else:
                # Comprehensive view: show all available columns from the full in-memory dataframe
                comp_df = organisers_mod.copy(deep=True)
                comp_df["Name"] = organisers_mod.apply(format_researcher_page_link, axis=1)
                if "OpenAlex Profile" in comp_df.columns:
                    comp_df["OpenAlex Profile"] = comp_df["OpenAlex Profile"].apply(clean_openalex_url)

                col_cfg = {
                    "Name": st.column_config.LinkColumn(
                        "Name",
                        help="Click to open organiser profile (organised events & researcher audit)",
                        display_text=r"#(.*)"
                    ),
                    "ROR": st.column_config.LinkColumn("ROR", display_text=r"https://ror\.org/(.*)"),
                    "OpenAlex Profile": st.column_config.LinkColumn("OpenAlex Profile", display_text=r"https://openalex\.org/(.*)"),
                    "ORCID": st.column_config.LinkColumn("ORCID", display_text=r"https://orcid\.org/(.*)"),
                }
                if "h-index" in comp_df.columns:
                    col_cfg["h-index"] = st.column_config.NumberColumn(
                        "h-index",
                        help="Author h-index from OpenAlex",
                        format="%d"
                    )
                if "RW-PB" in comp_df.columns:
                    col_cfg["RW-PB"] = st.column_config.LinkColumn(
                        "RW-PB",
                        help="RetractionWatch & PubPeer audit. Click 🔗 to open full Researcher Audit profile.",
                        display_text=r"#(.*)"
                    )

                st.dataframe(
                    comp_df,
                    column_config=col_cfg,
                    width=1920
                )

            # Get h-index action (before Audit Organisers)
            has_any_openalex = (
                "OpenAlex Profile" in organisers_mod.columns
                and organisers_mod["OpenAlex Profile"].dropna().astype(str).str.startswith("http").any()
            )
            all_h_loaded = False
            if has_any_openalex and "h-index" in organisers_mod.columns:
                oa_mask = organisers_mod["OpenAlex Profile"].dropna().astype(str).str.startswith("http")
                mapped_indices = oa_mask[oa_mask].index
                if len(mapped_indices) > 0 and organisers_mod.loc[mapped_indices, "h-index"].notna().all():
                    all_h_loaded = True

            # Action buttons (Get h-index & Audit Organisers) on the same line with info icon at the end
            h_help_text = (
                "Live **h-index** values retrieved from **OpenAlex** (not saved to the database; reused automatically if you run Audit Organisers)."
                if all_h_loaded
                else (
                    "Fetch live **h-index** values from **OpenAlex** for all mapped organisers (single batch request; not saved to the database)."
                    if has_any_openalex
                    else "No organisers are mapped to OpenAlex profiles for h-index lookup."
                )
            )
            audit_help_text = (
                "Audit complete (publication DOIs & h-index fetched from OpenAlex). **RW** (RetractionWatch: ✅ passed / ⚠️ retracted), **PB** (PubPeer: ✅ passed / 💬 comments found)."
                if audit_dict is not None
                else "Fetches publication DOIs (and live h-index if not already fetched) from OpenAlex for all mapped organisers and audits them against the RetractionWatch database and PubPeer post-publication peer review."
            )
            combined_info_md = f"**Get h-index:** {h_help_text}\n\n**Audit Organisers:** {audit_help_text}"

            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                run_get_h_index = st.button(
                    "Get h-index",
                    key=f"btn_get_h_index_{conf_key}",
                    type="primary",
                    width="content",
                    disabled=(not has_any_openalex) or all_h_loaded
                )
                run_audit = st.button(
                    "Audit Organisers",
                    key=f"btn_audit_orgs_{conf_key}",
                    type="primary",
                    width="content"
                )
                st.button(
                    "",
                    key=f"btn_org_actions_info_{conf_key}",
                    icon=":material/info:",
                    type="tertiary",
                    help=combined_info_md,
                    width="content"
                )

            if run_get_h_index:
                from classes.openalex_wrapper import OpenAlexWrapper
                openalex_api = st.session_state.get('config', {}).get('OPENALEX', 'openalex_api', fallback='') if 'config' in st.session_state else ''
                with st.spinner("Fetching live h-index values from OpenAlex..."):
                    temp_orgs = []
                    for _, row in organisers_mod.iterrows():
                        temp_orgs.append({
                            "organiser_name": str(row.get("Name", "")).strip(),
                            "openalex_page": str(row.get("OpenAlex Profile", "")).strip() if "OpenAlex Profile" in row and pd.notnull(row.get("OpenAlex Profile")) else "",
                            "h_index": row.get("h-index") if ("h-index" in row and pd.notnull(row.get("h-index"))) else None,
                        })
                    OpenAlexWrapper.populate_missing_h_indices(temp_orgs, openalex_api=openalex_api)
                    h_map = dict(h_index_dict) if isinstance(h_index_dict, dict) else {}
                    for o in temp_orgs:
                        if o.get("h_index") is not None:
                            oa_url = o["openalex_page"].rstrip("/")
                            if oa_url:
                                h_map[oa_url] = o["h_index"]
                                h_map[oa_url.split("/")[-1]] = o["h_index"]
                            if o["organiser_name"]:
                                h_map[o["organiser_name"]] = o["h_index"]
                    st.session_state[h_index_state_key] = h_map
                st.rerun()

            if run_audit:
                results_map = {}
                openalex_api = st.session_state.get('config', {}).get('OPENALEX', 'openalex_api', fallback='') if 'config' in st.session_state else ''
                pyalex.config.api_key = openalex_api

                progress_text = st.empty()
                progress_bar = st.progress(0)
                total_orgs = len(organisers_mod)

                for idx, (_, row) in enumerate(organisers_mod.iterrows()):
                    name = str(row.get("Name", "")).strip()
                    openalex_url = str(row.get("OpenAlex Profile", "")).strip() if "OpenAlex Profile" in row else ""
                    orcid = str(row.get("ORCID", "")).strip() if "ORCID" in row else ""

                    progress_text.text(f"Auditing organiser {idx + 1} of {total_orgs}: {name}...")

                    if not openalex_url or not openalex_url.startswith("http"):
                        status_entry = {"rw": "➖", "pb": "➖"}
                    else:
                        author_id = openalex_url.split("/")[-1].strip()
                        try:
                            # 0. Reuse already-collected h-index to avoid duplicate OpenAlex API cost
                            h_idx_val = None
                            if "h-index" in row and pd.notnull(row.get("h-index")):
                                h_idx_val = row.get("h-index")
                            elif isinstance(h_index_dict, dict):
                                h_idx_val = h_index_dict.get(openalex_url.rstrip("/"))
                                if h_idx_val is None:
                                    h_idx_val = h_index_dict.get(author_id)
                                if h_idx_val is None:
                                    h_idx_val = h_index_dict.get(name)

                            if h_idx_val is None:
                                try:
                                    author_obj = Authors()[author_id]
                                    stats = author_obj.get("summary_stats")
                                    h_idx_val = stats.get("h_index") if isinstance(stats, dict) else author_obj.get("h_index")
                                except Exception:
                                    pass

                            # 1. Fetch publications
                            works = []
                            pager = Works().filter(author={"id": author_id}).paginate(n_max=None)
                            for page in pager:
                                works.extend(page)

                            # Extract DOIs and normalized titles from researcher's publications
                            works_dois = set()
                            for w in works:
                                d = w.get("doi") or ""
                                if d:
                                    if d.startswith("https://doi.org/"):
                                        d = d.replace("https://doi.org/", "")
                                    works_dois.add(d.strip().lower())

                            # 2. RetractionWatch audit (paper level)
                            has_rw = any(w.get("is_retracted") for w in works)
                            if not has_rw and (works_dois or orcid):
                                crossref_url = "https://api.crossref.org/v1/works"
                                params = {"query.author": name, "filter": "update-type:retraction", "rows": 50}
                                if orcid:
                                    clean_orcid = orcid.split("orcid.org/")[-1].strip()
                                    params["filter"] = f"orcid:{clean_orcid},update-type:retraction"
                                try:
                                    r = requests.get(crossref_url, params=params, timeout=8)
                                    if r.status_code == 200:
                                        items = r.json().get("message", {}).get("items", [])
                                        # Verify at work (paper) level: matched DOI in author's works or matching verified ORCID
                                        for item in items:
                                            c_doi = (item.get("DOI") or "").strip().lower()
                                            if c_doi and c_doi in works_dois:
                                                has_rw = True
                                                break
                                            if orcid:
                                                # Check if author array in Crossref actually contains this person's ORCID
                                                for c_auth in item.get("author", []):
                                                    if clean_orcid in (c_auth.get("ORCID") or ""):
                                                        has_rw = True
                                                        break
                                                if has_rw:
                                                    break
                                except Exception:
                                    pass

                            rw_val = "⚠️" if has_rw else "✅"

                            # 3. PubPeer audit
                            has_pb = False
                            dois = list(works_dois)

                            if dois:
                                pubpeer_url = "https://pubpeer.com/v3/publications"
                                try:
                                    resp = requests.post(pubpeer_url, json={"dois": dois, "devkey": "Zotero"}, timeout=8)
                                    if resp.status_code == 200:
                                        feedbacks = resp.json().get("feedbacks", [])
                                        if feedbacks:
                                            has_pb = True
                                except Exception:
                                    pass

                            pb_val = "💬" if has_pb else "✅"
                            status_entry = {"rw": rw_val, "pb": pb_val, "h_index": h_idx_val}
                        except Exception:
                            status_entry = {"rw": "❓", "pb": "❓"}

                    results_map[name] = status_entry
                    if openalex_url:
                        results_map[openalex_url] = status_entry

                    progress_bar.progress((idx + 1) / total_orgs)

                progress_text.empty()
                progress_bar.empty()
                st.session_state[audit_state_key] = results_map
                st.rerun()

        self.add_header("Conference on External Indexes")
        dfColumns = st.columns(3)
        with dfColumns[0]:
            if conf.dblp:
                self.card_w_l("DBLP", f"Matched this conference with the {conf.dblp.get('name', '')} (id: <b>{conf.dblp.get('id', '')}</b>) instance on DBLP.", conf.dblp.get('url', ''), "Conference on DBLP")
            else:
                self.card_w_l("DBLP", "No information found on DBLP about this conference.")
        with dfColumns[1]:
            if conf.aida:
                self.card_w_l("AIDA Dashboard", f"Matched this conference with the {conf.aida.get('name', '')} (id: <b>{conf.aida.get('id', '')}</b>) instance on the AIDA Dashboard.", conf.aida.get('url', ''), "Conference on the AIDA Dashboard")
            else:
                self.card_w_l("AIDA Dashboard", "No information found on the AIDA Dashboard about this conference.")
        with dfColumns[2]:
            if conf.confident:
                self.card_w_l("ConfIDent", f"Matched this conference with the {conf.confident.get('name', '')} (id: <b>{conf.confident.get('id', '')}</b>) instance on the Conference ConfIDent.", conf.confident.get('url', ''), "Conference on ConfIDent")
            else:
                self.card_w_l("ConfIDent", "No information found on ConfIDent database about this conference.")

        self.display_topics(conf, filename, storage)

        st.divider()
        buffer = BytesIO()
        export_file = conf.name or "conference_data"

        # Prepare enhanced Organisers sheet
        export_orgs = organisers_df.copy(deep=True)
        # Rename or ensure clean columns
        if 'verified' in export_orgs.columns:
            export_orgs['Verified Affiliation'] = export_orgs['verified'].apply(lambda x: "Yes" if x is True else "No")
            export_orgs = export_orgs.drop(columns=['verified'])

        # If audit results exist in session state, add RetractionWatch and PubPeer columns
        if audit_dict is not None:
            rw_list = []
            pb_list = []
            for _, row in export_orgs.iterrows():
                name = str(row.get("Name", "")).strip()
                openalex = str(row.get("OpenAlex Profile", "")).strip() if "OpenAlex Profile" in row else ""
                entry = audit_dict.get(openalex) or audit_dict.get(name)
                if entry and isinstance(entry, dict):
                    rw_val = entry.get("rw", "➖")
                    pb_val = entry.get("pb", "➖")
                    rw_desc = "Retracted" if rw_val == "⚠️" else ("Clear" if rw_val == "✅" else "Not Audited")
                    pb_desc = "Comments Found" if pb_val == "💬" else ("Clear" if pb_val == "✅" else "Not Audited")
                    rw_list.append(rw_desc)
                    pb_list.append(pb_desc)
                else:
                    rw_list.append("Not Audited")
                    pb_list.append("Not Audited")
            export_orgs["RetractionWatch Status"] = rw_list
            export_orgs["PubPeer Status"] = pb_list

        # Prepare Topics sheet if available
        topics_rows = []
        if conf.topics and hasattr(conf.topics, "enhanced_topics") and conf.topics.enhanced_topics:
            for top, oa_list in conf.topics.enhanced_topics.items():
                if oa_list:
                    for item in oa_list:
                        if isinstance(item, dict):
                            topics_rows.append({
                                "Extracted Topic": top,
                                "OpenAlex Topic": item.get("topic", ""),
                                "Similarity Score": round(float(item.get("similarity", 0.0)), 2)
                            })
                        else:
                            topics_rows.append({
                                "Extracted Topic": top,
                                "OpenAlex Topic": str(item),
                                "Similarity Score": ""
                            })
                else:
                    topics_rows.append({
                        "Extracted Topic": top,
                        "OpenAlex Topic": "None",
                        "Similarity Score": ""
                    })
        elif conf.topics and hasattr(conf.topics, "topics_list") and conf.topics.topics_list:
            for top in conf.topics.topics_list:
                topics_rows.append({
                    "Extracted Topic": top,
                    "OpenAlex Topic": "",
                    "Similarity Score": ""
                })
        topics_df = pd.DataFrame(topics_rows)

        # Prepare Tracks sheet if tracks exist
        tracks_list = []
        if "Track" in organisers_df.columns:
            tracks_list = [t for t in organisers_df["Track"].dropna().unique() if str(t).strip()]
        tracks_df = pd.DataFrame({"Conference Track": tracks_list}) if tracks_list else pd.DataFrame()

        with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
            workbook = writer.book

            # Header formatting: Dark blue #183642 with white text
            header_format = workbook.add_format({
                'bold': True,
                'text_wrap': False,
                'valign': 'vcenter',
                'fg_color': '#183642',
                'font_color': '#FFFFFF',
                'border': 1
            })

            # Data cell format
            cell_format = workbook.add_format({
                'valign': 'vcenter'
            })

            # 1. Conference Summary Sheet
            conf_info_df.to_excel(writer, sheet_name='Conference Summary', index=False)
            ws_summary = writer.sheets['Conference Summary']
            ws_summary.set_row(0, 24, header_format)
            ws_summary.set_column('A:A', 25, cell_format)
            ws_summary.set_column('B:B', 60, cell_format)

            # 2. Organisers Sheet
            export_orgs.to_excel(writer, sheet_name='Organisers', index=False)
            ws_orgs = writer.sheets['Organisers']
            ws_orgs.set_row(0, 24, header_format)
            for idx, col in enumerate(export_orgs.columns):
                max_len = max(
                    export_orgs[col].astype(str).map(len).max() if not export_orgs.empty else 0,
                    len(str(col))
                ) + 4
                ws_orgs.set_column(idx, idx, max(max_len, 14), cell_format)

            # 3. Topics of Interest Sheet
            if not topics_df.empty:
                topics_df.to_excel(writer, sheet_name='Topics of Interest', index=False)
                ws_topics = writer.sheets['Topics of Interest']
                ws_topics.set_row(0, 24, header_format)
                for idx, col in enumerate(topics_df.columns):
                    max_len = max(
                        topics_df[col].astype(str).map(len).max() if not topics_df.empty else 0,
                        len(str(col))
                    ) + 4
                    ws_topics.set_column(idx, idx, max(max_len, 18), cell_format)

            # 4. Tracks Sheet
            if not tracks_df.empty:
                tracks_df.to_excel(writer, sheet_name='Tracks', index=False)
                ws_tracks = writer.sheets['Tracks']
                ws_tracks.set_row(0, 24, header_format)
                ws_tracks.set_column('A:A', 35, cell_format)

        st.download_button(
            label="Download data as Excel",
            data=buffer.getvalue(),
            file_name=f"{export_file}.xlsx",
            mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            type="primary"
        )

    @st.fragment
    def display_topics(self, conf: Conference, filename: str = None, storage = None) -> None:
        if conf.topics and conf.topics.enhanced_topics:
            st.divider()
            self.add_header("Topics of Interest")

            col1, col2 = st.columns([5, 1], vertical_alignment="bottom")
            with col1:
                new_threshold = st.slider("Similarity Threshold (higher is stricter)", min_value=0.0, max_value=1.0, value=conf.topics.preferred_threshold, step=0.05)

            with st.spinner("Recomputing topic matches..."):
                conf.topics.match_openalex_topics(sim_threshold=new_threshold)

            with col2:
                if st.button("Save this setting!", width="stretch"):
                    conf.topics.preferred_threshold = new_threshold
                    if filename and storage:
                        loaded_data = storage.load(filename)
                        storage.save(filename, conf.to_dict(), loaded_data.get("llm-output"))
                        st.toast("Settings saved successfully!", icon="✅")

            for topic, openalex_topics in conf.topics.enhanced_topics.items():
                line = f"* {topic}"
                if len(openalex_topics) > 0:
                    for oatopic in openalex_topics:
                        if isinstance(oatopic, dict):
                            sim_val = oatopic.get("similarity")
                            line += f" :blue-badge[📎 {oatopic['topic']} (sim: {sim_val:.2f})]"
                        else:
                            line += f" :blue-badge[📎 {oatopic}]"
                st.markdown(line)

    def display_cfp_tab(self, cfp_text: str, filename: str = "", storage = None, processed_at: str = None, all_cfps: list = None, all_filenames: list = None) -> None:
        """
        Renders the Call for Papers tab with processing timestamp metadata,
        an interactive in-place re-run button with processing mode options, and all merged CFP HTML documents.
        """
        from classes.call_for_paper import CallForPaper
        import datetime

        # Look up timestamp and all merged CFPs from storage if not explicitly provided
        timestamp_str = processed_at
        if filename and storage and (not timestamp_str or all_cfps is None):
            try:
                loaded = storage.load(filename)
                if not timestamp_str:
                    timestamp_str = loaded.get("processed_at") or loaded.get("created_at")
                if all_cfps is None and loaded.get("cfps"):
                    all_cfps = loaded.get("cfps")
                if all_filenames is None and loaded.get("filenames"):
                    all_filenames = loaded.get("filenames")
            except Exception:
                pass

        # Build aligned list of (source_name, text) pairs for all non-empty CFPs
        cfp_entries = []
        if isinstance(all_cfps, list) and any(str(t or "").strip() for t in all_cfps):
            fnames = all_filenames if isinstance(all_filenames, list) else []
            for i, text in enumerate(all_cfps):
                if str(text or "").strip():
                    src = fnames[i] if i < len(fnames) else (filename or f"CFP {i + 1}")
                    cfp_entries.append((src, str(text)))
        elif cfp_text and str(cfp_text).strip():
            cfp_entries.append((filename or "Call for Papers", str(cfp_text)))

        combined_cfp_text = "\n\n---\n\n".join(text for _, text in cfp_entries) if cfp_entries else ""

        formatted_time = "Not recorded (legacy record)"
        if timestamp_str:
            try:
                # Parse ISO timestamp
                dt = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
                formatted_time = dt.strftime("%b %d, %Y at %H:%M:%S UTC")
            except Exception:
                formatted_time = str(timestamp_str)

        # Header metadata banner
        col_meta, col_btn = st.columns([3, 1], vertical_alignment="center")
        with col_meta:
            if len(cfp_entries) > 1:
                names_html = ", ".join(f"<code>{html.escape(str(src))}</code>" for src, _ in cfp_entries)
                source_badge = f" &bull; 📄 <b>{len(cfp_entries)} merged CFPs:</b> {names_html}"
            elif cfp_entries:
                source_badge = f" &bull; 📄 <code>{html.escape(str(cfp_entries[0][0]))}</code>"
            elif filename:
                source_badge = f" &bull; 📄 <code>{html.escape(filename)}</code>"
            else:
                source_badge = ""
            st.markdown(
                f"<div style='font-size: 13px; color: #555; background-color: #f8f9fa; padding: 8px 14px; border-radius: 6px; border: 1px solid #e2e8f0; margin-bottom: 12px;'>"
                f"🕒 <b>Processed:</b> {formatted_time}{source_badge}"
                f"</div>",
                unsafe_allow_html=True
            )
        # Render Call for Papers content or apology notice
        has_cfp = bool(cfp_entries)

        with col_btn:
            with st.popover("🔄 Rerun Process", type="primary", width="stretch"):
                st.markdown("##### Rerun Event Processing")
                st.caption("Reprocess this call for papers to update structured event metadata, organisers, and topics.")

                uploaded_cfp_file = None
                pasted_cfp_text = ""
                if not has_cfp:
                    st.info("💡 Upload or paste a Call for Papers text below to process this event:")
                    uploaded_cfp_file = st.file_uploader("Upload CfP text file", type=["txt"], key=f"re_upload_{filename}")
                    pasted_cfp_text = st.text_area("Or paste CfP text here", height=120, key=f"re_paste_{filename}")

                rerun_mode = st.radio(
                    "Select Rerun Mode",
                    options=["Mild Force", "Force"],
                    index=0,
                    help="Mild Force: Reuses LLM-extracted entities and reruns dataset & OpenAlex matching.\nForce: Reprocesses everything from scratch using LLM."
                )

                multi_cfp_strategy = "Combine all CFPs into one call"
                if rerun_mode == "Force" and len(cfp_entries) > 1:
                    multi_cfp_strategy = st.radio(
                        f"Multi-CFP Strategy ({len(cfp_entries)} CFPs)",
                        options=[
                            "Process each CFP separately & merge",
                            "Combine all CFPs into one call",
                        ],
                        index=0,
                        help="Separately & merge avoids LLM output-token truncation on large multi-track events; Combine uses a single LLM call."
                    )

                run_btn = st.button("Start Processing", type="primary", width="stretch")

                if run_btn:
                    # Determine active cfp text (combines all merged CFPs if multiple exist)
                    active_cfp = combined_cfp_text
                    if not active_cfp and uploaded_cfp_file is not None:
                        try:
                            from classes.call_for_paper import CallForPaper
                            cfp_parsed = CallForPaper(uploaded_cfp_file)
                            active_cfp = cfp_parsed.text
                        except Exception as e:
                            st.error(f"Could not read uploaded file: {e}")
                    elif not active_cfp and pasted_cfp_text.strip():
                        active_cfp = pasted_cfp_text.strip()

                    if not active_cfp or not active_cfp.strip():
                        st.error("Please provide or upload a Call for Papers text to process.")
                    else:
                        with st.spinner("Processing event and updating database..."):
                            config = st.session_state.get('config')
                            if not config:
                                import configparser
                                config = configparser.ConfigParser()
                                config.read('config.ini')

                            api_url = config['DEFAULT']['api_url']
                            api_key = config['DEFAULT']['api_key']
                            referer = config['TEAM']['website']
                            title = config['TEAM']['description']
                            openalex_api = config['OPENALEX']['openalex_api']

                            from classes.orchestrator import Orchestrator
                            cached_llm_result = None
                            if rerun_mode == "Mild Force" and filename and storage:
                                try:
                                    loaded = storage.load(filename)
                                    cached_llm_result = loaded.get("llm-output")
                                except Exception:
                                    pass

                            progress_placeholder = st.empty()
                            logs = []

                            def update_progress(message: str):
                                logs.append(message)
                                logs_html = "<br>".join([f"&gt; {msg}" for msg in logs])
                                spinner_html = f'''
                                <div style="display: flex; align-items: flex-start; margin-bottom: 20px; background-color: #f4f6f9; padding: 15px; border-radius: 5px; border: 1px solid #ddd;">
                                    <img src="{self.render_image('assets/gifs/cooking.gif')}" width="60" height="60" style="margin-right: 15px; margin-top: 5px;" />
                                    <div style="font-size: 14px; font-family: monospace; color: #333;">
                                        {logs_html}
                                    </div>
                                </div>
                                '''
                                progress_placeholder.markdown(spinner_html, unsafe_allow_html=True)

                            from classes.openalex_wrapper import OpenAlexWrapper
                            orchestrator = Orchestrator(api_url, api_key, referer, title, openalex_api)

                            if rerun_mode == "Force" and len(cfp_entries) > 1 and multi_cfp_strategy == "Process each CFP separately & merge":
                                saved_proc = None
                                conf = None
                                collected_orgs = []
                                for idx_c, (src_name, single_text) in enumerate(cfp_entries, start=1):
                                    update_progress(f"--- Processing CFP {idx_c}/{len(cfp_entries)}: {src_name} ---")
                                    single_conf, single_llm = orchestrator.process(
                                        single_text,
                                        progress_callback=update_progress,
                                        cached_llm_result=None
                                    )
                                    if single_conf.organisers:
                                        collected_orgs.extend(single_conf.organisers.to_dict())
                                    if filename and storage:
                                        saved_proc = storage.save(filename, single_conf.to_dict(), single_llm, None)
                                    conf = single_conf
                                progress_placeholder.empty()

                                if isinstance(saved_proc, dict):
                                    merged_conf = Conference.from_dict(saved_proc)
                                    if merged_conf.organisers:
                                        OpenAlexWrapper.populate_missing_h_indices(
                                            merged_conf.organisers.to_dict(),
                                            openalex_api=openalex_api,
                                            source_organisers=collected_orgs
                                        )
                                    conf = merged_conf
                            else:
                                conf, llm_result = orchestrator.process(
                                    active_cfp,
                                    progress_callback=update_progress,
                                    cached_llm_result=cached_llm_result
                                )
                                progress_placeholder.empty()

                                if filename and storage:
                                    # Preserve individual merged CFPs when reprocessing a multi-CFP event
                                    cfp_to_save = None if len(cfp_entries) > 1 else active_cfp
                                    saved_proc = storage.save(filename, conf.to_dict(), llm_result, cfp_to_save)
                                    if isinstance(saved_proc, dict):
                                        merged_conf = Conference.from_dict(saved_proc)
                                        if merged_conf.organisers:
                                            OpenAlexWrapper.populate_missing_h_indices(
                                                merged_conf.organisers.to_dict(),
                                                openalex_api=openalex_api,
                                                source_organisers=conf.organisers.to_dict() if conf.organisers else None
                                            )
                                        conf = merged_conf

                            # Update session state if present
                            if 'processed_conf' in st.session_state:
                                st.session_state['processed_conf'] = conf
                            if 'processed_filename' in st.session_state:
                                st.session_state['processed_filename'] = filename
                            if 'processed_cfp_text' in st.session_state:
                                st.session_state['processed_cfp_text'] = active_cfp

                            st.toast("Reprocessing completed successfully!", icon="✅")
                            st.rerun()

        # Render CFP content (single or all merged CFPs) or the missing-text apology banner
        if has_cfp:
            if len(cfp_entries) == 1:
                cfp_obj = CallForPaper(cfp_entries[0][1])
                st.html(cfp_obj.get_rendered_html())
            else:
                for idx, (src_name, text) in enumerate(cfp_entries, start=1):
                    with st.expander(f"📄 Call for Papers {idx} of {len(cfp_entries)} — {src_name}", expanded=True):
                        cfp_obj = CallForPaper(text)
                        st.html(cfp_obj.get_rendered_html())
        else:
            st.markdown(
                """
                <div style='background-color: #fdfaf6; border: 1px solid #fae8d2; border-left: 5px solid #d97706; border-radius: 6px; padding: 20px 24px; margin-top: 15px; margin-bottom: 20px;'>
                    <h5 style='color: #92400e; margin-top: 0; margin-bottom: 8px;'>📄 Call for Papers text not available</h5>
                    <p style='color: #78350f; font-size: 14.5px; margin-bottom: 0; line-height: 1.6;'>
                        Apologies, no call for papers saved at the time it was processed. You may add one by reprocessing this event.
                    </p>
                </div>
                """,
                unsafe_allow_html=True
            )
