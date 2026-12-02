import json
import re
import configparser
from pathlib import Path
import pymongo
from rapidfuzz import fuzz


_ORDINAL_RE = re.compile(r"\b\d+(?:st|nd|rd|th)\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_PAREN_ACRONYM_OR_YEAR_RE = re.compile(r"\([^)]*\)")
_ROMAN_PREFIX_RE = re.compile(r"^\s*(?:x{0,3}(?:ix|iv|v?i{1,3}))\b\s*", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_NOISE_WORDS_RE = re.compile(r"\b(?:annual|edition|proceedings\s+of\s+the|the)\b", re.IGNORECASE)
_ONLINE_KEYWORDS = ("online", "virtual", "hybrid", "remote", "tbd", "tba", "to be announced", "to be determined", "zoom", "web", "unknown", "n/a")
_GENERIC_TRACKS = {"", "main", "other"}


def normalize_event_title(title: str) -> str:
    """Normalize an event name or series by stripping edition ordinals, years, parenthetical acronyms, and punctuation."""
    if not title or not isinstance(title, str):
        return ""
    s = _PAREN_ACRONYM_OR_YEAR_RE.sub(" ", title)
    s = _ORDINAL_RE.sub(" ", s)
    s = _YEAR_RE.sub(" ", s)
    s = _ROMAN_PREFIX_RE.sub(" ", s)
    s = _NOISE_WORDS_RE.sub(" ", s)
    s = _NON_ALNUM_RE.sub(" ", s.lower())
    return " ".join(s.split())


def is_workshop_event(data: dict) -> bool:
    """Return True if the event appears to be a workshop or co-located sub-event."""
    if not isinstance(data, dict):
        return False
    if str(data.get("colocated_with") or "").strip():
        return True
    name_l = str(data.get("event_name") or "").lower()
    series_l = str(data.get("conference_series") or "").lower()
    return "workshop" in name_l or "workshop" in series_l


def compare_locations(loc1: str, loc2: str) -> str:
    """Compare two event locations. Returns 'match', 'conflict', or 'neutral' (e.g., if either is online or missing)."""
    l1 = str(loc1 or "").strip().lower()
    l2 = str(loc2 or "").strip().lower()
    if not l1 or not l2:
        return "neutral"
    if any(k in l1 for k in _ONLINE_KEYWORDS) or any(k in l2 for k in _ONLINE_KEYWORDS):
        return "neutral"
    score = fuzz.token_set_ratio(l1, l2)
    return "match" if score >= 75 else "conflict"


def _strip_transient_fields(data: dict) -> dict:
    """Return a copy of event data without dynamic/transient fields (e.g. h_index) before persisting."""
    if not isinstance(data, dict):
        return data
    cleaned = dict(data)
    if "organisers" in cleaned and isinstance(cleaned["organisers"], list):
        cleaned["organisers"] = [
            {k: v for k, v in org.items() if k != "h_index"} if isinstance(org, dict) else org
            for org in cleaned["organisers"]
        ]
    return cleaned


class StorageToFile:
    def __init__(self, dest_folder: str):
        self.dest_folder = dest_folder
        self.last_saved_index = None

    def _get_path(self, filename: str) -> Path:
        cut_filename = Path(filename).stem
        return Path(self.dest_folder) / f"{cut_filename}.json"

    def is_processed(self, filename: str) -> bool:
        """Check if the conference file has already been processed."""
        return self._get_path(filename).is_file()

    def find_matching_events(self, conf_dict: dict, filename: str = None) -> dict:
        return {"exact": None, "candidates": []}

    def save(self, filename: str, conf_dict: dict, llm_output: dict, cfp_text: str = None, target_index: int = None, force_new: bool = False) -> None:
        """Save both the raw LLM output and the fully processed conference data, preserving/saving cfp_text."""
        import datetime
        path = self._get_path(filename)

        existing_cfp = None
        existing_created_at = None
        if path.is_file():
            try:
                with open(path, 'r') as f:
                    old_data = json.load(f)
                existing_cfp = old_data.get("cfp_text")
                existing_created_at = old_data.get("created_at")
            except Exception:
                pass

        final_cfp = cfp_text if cfp_text is not None else existing_cfp
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        data = {
            "llm-output": _strip_transient_fields(llm_output),
            "processed": _strip_transient_fields(conf_dict),
            "created_at": existing_created_at or now_iso,
            "processed_at": now_iso
        }
        if final_cfp is not None:
            data["cfp_text"] = final_cfp

        with open(path, 'w') as f:
            json.dump(data, f, indent=4)
        return data["processed"]

    def load(self, filename: str) -> dict:
        """
        Load the saved data. Provides backward compatibility for older JSON
        files that didn't have the "llm-output" and "processed" keys.
        """
        path = self._get_path(filename)
        with open(path, 'r') as f:
            data = json.load(f)

        # Backward compatibility for old JSON schema
        if "processed" not in data and "event_name" in data:
            return {
                "llm-output": data,
                "processed": data,
                "cfp_text": data.get("cfp_text", ""),
                "created_at": data.get("created_at"),
                "processed_at": data.get("processed_at")
            }

        return {
            "llm-output": data.get("llm-output", {}),
            "processed": data.get("processed", {}),
            "cfp_text": data.get("cfp_text", ""),
            "created_at": data.get("created_at"),
            "processed_at": data.get("processed_at")
        }


def merge_dict(existing_dict, new_dict):
    if not existing_dict:
        return new_dict or {}
    if not new_dict:
        return existing_dict or {}
    merged = dict(existing_dict)
    for k, v in new_dict.items():
        if not merged.get(k) and v:
            merged[k] = v
    return merged


def merge_organisers(existing_orgs, new_orgs):
    merged = list(existing_orgs)
    for new_org in new_orgs:
        name = new_org.get("organiser_name", "").strip()
        orcid = new_org.get("orcid", "")
        openalex_page = new_org.get("openalex_page", "")

        # Find if there is an existing matching organiser
        match_idx = -1
        for idx, ext_org in enumerate(merged):
            ext_name = ext_org.get("organiser_name", "").strip()
            ext_orcid = ext_org.get("orcid", "")
            ext_openalex = ext_org.get("openalex_page", "")

            # Check for match
            if orcid and ext_orcid and orcid == ext_orcid:
                match_idx = idx
                break
            if openalex_page and ext_openalex and openalex_page == ext_openalex:
                match_idx = idx
                break
            if name.lower() == ext_name.lower() and name:
                match_idx = idx
                break

        if match_idx >= 0:
            # Merge fields of the organiser (track-aware)
            ext_org = merged[match_idx]
            for key, val in new_org.items():
                if key == "track_name":
                    ext_track = str(ext_org.get("track_name") or "").strip()
                    new_track = str(val or "").strip()
                    if not new_track:
                        continue
                    if ext_track.lower() in _GENERIC_TRACKS and new_track.lower() not in _GENERIC_TRACKS:
                        ext_org["track_name"] = new_track
                    elif new_track.lower() not in _GENERIC_TRACKS:
                        existing_parts = [p.strip() for p in ext_track.split(";") if p.strip()]
                        existing_lower = {p.lower() for p in existing_parts}
                        new_parts = [p.strip() for p in new_track.split(";") if p.strip()]
                        for np in new_parts:
                            if np.lower() not in existing_lower:
                                existing_parts.append(np)
                                existing_lower.add(np.lower())
                        ext_org["track_name"] = "; ".join(existing_parts)
                elif key == "verified" and val is True:
                    ext_org["verified"] = True
                elif not ext_org.get(key) and val:
                    ext_org[key] = val
        else:
            merged.append(new_org)
    return merged


def merge_topics(existing_topics, new_topics):
    merged = list(existing_topics)
    existing_set = {t.lower().strip() for t in existing_topics if isinstance(t, str)}
    for t in new_topics:
        if not isinstance(t, str):
            continue
        t_clean = t.strip()
        if t_clean.lower() not in existing_set:
            merged.append(t)
            existing_set.add(t_clean.lower())
    return merged


def merge_enhanced_topics(existing_enhanced, new_enhanced):
    merged = dict(existing_enhanced)
    for topic, new_matches in new_enhanced.items():
        if topic not in merged:
            merged[topic] = new_matches
        else:
            # Merge the lists of topic matches (dicts)
            existing_matches = merged[topic]
            match_map = {m["topic"].lower(): m for m in existing_matches if isinstance(m, dict) and "topic" in m}
            for m in new_matches:
                if not isinstance(m, dict) or "topic" not in m:
                    continue
                topic_name_lower = m["topic"].lower()
                if topic_name_lower in match_map:
                    # Keep the one with higher similarity
                    existing_sim = match_map[topic_name_lower].get("similarity", 0)
                    new_sim = m.get("similarity", 0)
                    if new_sim > existing_sim:
                        match_map[topic_name_lower]["similarity"] = new_sim
                else:
                    existing_matches.append(m)
    return merged


def merge_event_data(existing_data: dict, new_data: dict) -> dict:
    merged = dict(existing_data)

    # Merge basic fields
    for key in ["event_name", "event_acronym", "conference_series", "colocated_with", "year", "location"]:
        ext_val = merged.get(key)
        new_val = new_data.get(key)
        if not ext_val and new_val:
            merged[key] = new_val

    for key in ["DBLP", "AIDA", "ConfIDent"]:
        merged[key] = merge_dict(merged.get(key), new_data.get(key))

    # Merge organisers
    merged["organisers"] = merge_organisers(merged.get("organisers", []), new_data.get("organisers", []))

    # Merge topics
    merged["topics"] = merge_topics(merged.get("topics", []), new_data.get("topics", []))

    # Merge enhanced_topics
    merged["enhanced_topics"] = merge_enhanced_topics(merged.get("enhanced_topics", {}), new_data.get("enhanced_topics", {}))

    # For any other fields not explicitly handled, if existing doesn't have it, copy from new
    for k, v in new_data.items():
        if k not in merged:
            merged[k] = v

    return merged


class StorageToMongo:
    def __init__(self, uri: str, db_name: str):
        self.uri = uri
        self.db_name = db_name
        self.client = pymongo.MongoClient(uri)
        self.db = self.client[db_name]
        self.events = self.db["events"]
        self.events_index = self.db["events_index"]
        self.last_saved_index = None

    def is_processed(self, filename: str) -> bool:
        """Check if the conference file has already been processed."""
        stem = Path(filename).stem
        return self.events.find_one({"filenames": stem}) is not None

    def load(self, filename: str) -> dict:
        """Load the saved data from the database."""
        stem = Path(filename).stem
        doc = self.events.find_one({"filenames": stem})
        if not doc:
            raise FileNotFoundError(f"No database record found for filename {filename}")

        filenames = doc.get("filenames", [])
        cfps = doc.get("cfps", [])

        cfp_text = ""
        try:
            idx = filenames.index(stem)
            if idx < len(cfps):
                cfp_text = cfps[idx]
        except ValueError:
            if cfps:
                cfp_text = cfps[0]

        # Construct standard dict with "index", "llm-output", "processed", "cfp_text", "filenames", "cfps", and timestamps
        return {
            "index": doc.get("index") or doc.get("_id"),
            "llm-output": doc.get("llm-output", {}),
            "processed": doc.get("processed", {}),
            "cfp_text": cfp_text,
            "filenames": filenames,
            "cfps": cfps if isinstance(cfps, list) else ([cfp_text] if cfp_text else []),
            "created_at": doc.get("created_at"),
            "processed_at": doc.get("processed_at")
        }

    def find_matching_events(self, conf_dict: dict, filename: str = None) -> dict:
        """
        Find existing events in MongoDB by existing filename stem first, then by same-year
        canonical name/series normalization and soft location checks.
        Returns {'exact': dict_or_none, 'candidates': list_of_dicts}.
        """
        # 0. Direct match if this filename stem is already part of a stored/merged event
        if filename:
            stem = Path(filename).stem
            existing_by_file = self.events.find_one(
                {"filenames": stem},
                {
                    "_id": 1,
                    "index": 1,
                    "processed.event_name": 1,
                    "processed.conference_series": 1,
                    "processed.year": 1,
                    "processed.location": 1,
                    "processed.organisers": 1,
                }
            )
            if existing_by_file:
                ext_proc = existing_by_file.get("processed", {})
                return {
                    "exact": {
                        "index": existing_by_file.get("index") or existing_by_file.get("_id"),
                        "event_name": str(ext_proc.get("event_name") or "").strip(),
                        "conference_series": str(ext_proc.get("conference_series") or "").strip(),
                        "year": str(ext_proc.get("year") or "").strip(),
                        "location": str(ext_proc.get("location") or "").strip(),
                        "loc_status": "match",
                        "similarity": 100.0,
                        "organisers_count": len(ext_proc.get("organisers", [])),
                    },
                    "candidates": [],
                }

        year_str = str(conf_dict.get("year") or "").strip()
        if not year_str:
            return {"exact": None, "candidates": []}

        new_name = str(conf_dict.get("event_name") or "").strip()
        new_series = str(conf_dict.get("conference_series") or "").strip()
        new_loc = str(conf_dict.get("location") or "").strip()
        norm_new_name = normalize_event_title(new_name)
        norm_new_series = normalize_event_title(new_series)
        new_is_ws = is_workshop_event(conf_dict)

        same_year_docs = list(self.events.find(
            {"processed.year": year_str},
            {
                "_id": 1,
                "index": 1,
                "processed.event_name": 1,
                "processed.conference_series": 1,
                "processed.year": 1,
                "processed.location": 1,
                "processed.colocated_with": 1,
                "processed.organisers": 1,
            }
        ))

        exact_match = None
        candidates = []

        for doc in same_year_docs:
            ext_proc = doc.get("processed", {})
            ext_idx = doc.get("index") or doc.get("_id")
            ext_name = str(ext_proc.get("event_name") or "").strip()
            ext_series = str(ext_proc.get("conference_series") or "").strip()
            ext_loc = str(ext_proc.get("location") or "").strip()

            # Workshop / co-location guard: never merge a workshop into a main conference
            ext_is_ws = is_workshop_event(ext_proc)
            if new_is_ws != ext_is_ws:
                continue

            norm_ext_name = normalize_event_title(ext_name)
            norm_ext_series = normalize_event_title(ext_series)
            loc_status = compare_locations(new_loc, ext_loc)

            is_exact_canonical = False
            if norm_new_name and norm_ext_name and norm_new_name == norm_ext_name:
                is_exact_canonical = True
            elif not new_is_ws and norm_new_series and norm_ext_series and norm_new_series == norm_ext_series:
                is_exact_canonical = True

            name_sim = fuzz.token_sort_ratio(norm_new_name, norm_ext_name) if (norm_new_name and norm_ext_name) else 0.0
            series_sim = fuzz.token_sort_ratio(norm_new_series, norm_ext_series) if (norm_new_series and norm_ext_series) else 0.0
            best_sim = max(name_sim, series_sim)

            cand_info = {
                "index": ext_idx,
                "event_name": ext_name,
                "conference_series": ext_series,
                "year": year_str,
                "location": ext_loc,
                "loc_status": loc_status,
                "similarity": 100.0 if is_exact_canonical else round(best_sim, 1),
                "organisers_count": len(ext_proc.get("organisers", [])),
            }

            if is_exact_canonical:
                exact_match = cand_info
                break
            elif best_sim >= 80.0:
                candidates.append(cand_info)

        candidates.sort(key=lambda c: (c["loc_status"] == "match", c["similarity"]), reverse=True)
        return {"exact": exact_match, "candidates": candidates}

    def save(self, filename: str, conf_dict: dict, llm_output: dict, cfp_text: str = None, target_index: int = None, force_new: bool = False) -> None:
        """Save both the raw LLM output and the fully processed conference data to MongoDB."""
        import datetime
        stem = Path(filename).stem
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

        conf_dict = _strip_transient_fields(conf_dict)
        llm_output = _strip_transient_fields(llm_output)

        # Extract event name, conference series, and year
        event_name = conf_dict.get("event_name") or llm_output.get("event_name", "")
        conference_series = conf_dict.get("conference_series") or llm_output.get("conference_series", "")
        year = conf_dict.get("year") or llm_output.get("year", "")

        event_name_str = str(event_name).strip()
        conference_series_str = str(conference_series).strip()
        year_str = str(year).strip()

        existing_idx_doc = None
        if target_index is not None:
            existing_idx_doc = self.events_index.find_one({"index": target_index})
        elif not force_new:
            # 0. Existing event already containing this filename stem
            existing_by_file = self.events.find_one({"filenames": stem}, {"index": 1, "_id": 1})
            if existing_by_file:
                existing_idx_doc = self.events_index.find_one({"index": existing_by_file.get("index") or existing_by_file.get("_id")})
            # 1. Exact (event_name, year) lookup in events_index
            if not existing_idx_doc:
                existing_idx_doc = self.events_index.find_one({
                    "event_name": event_name_str,
                    "year": year_str
                })
            # 2. Tier 1 canonical normalized name/series match
            if not existing_idx_doc:
                match_info = self.find_matching_events(conf_dict)
                if match_info["exact"]:
                    existing_idx_doc = self.events_index.find_one({"index": match_info["exact"]["index"]})

        if existing_idx_doc:
            idx = existing_idx_doc["index"]

            # Update conference_series in events_index if missing but now available
            if not existing_idx_doc.get("conference_series") and conference_series_str:
                self.events_index.update_one(
                    {"_id": existing_idx_doc["_id"]},
                    {"$set": {"conference_series": conference_series_str}}
                )

            # Retrieve from events (Table 1)
            existing_event = self.events.find_one({"_id": idx})

            if existing_event:
                # Merge the information
                merged_processed = merge_event_data(existing_event.get("processed", {}), conf_dict)
                merged_llm_output = merge_event_data(existing_event.get("llm-output", {}), llm_output)
                filenames = existing_event.get("filenames", [])

                # Fetch existing CFPs list and ensure length aligns
                cfps = existing_event.get("cfps", [])
                if not isinstance(cfps, list):
                    # Migration fallback if old structure was a dict
                    cfps = [cfps.get(f, "") for f in filenames] if isinstance(cfps, dict) else []

                while len(cfps) < len(filenames):
                    cfps.append("")

                if cfp_text is not None and str(cfp_text).strip():
                    norm_new_cfp = " ".join(str(cfp_text).split())
                    matched_cfp_idx = None
                    for i, existing_c in enumerate(cfps):
                        if " ".join(str(existing_c or "").split()) == norm_new_cfp:
                            matched_cfp_idx = i
                            break

                    if matched_cfp_idx is not None:
                        # Exact same CFP text already stored -> update in place
                        cfps[matched_cfp_idx] = cfp_text
                    elif stem in filenames and not str(cfps[filenames.index(stem)] or "").strip():
                        # Same filename had an empty/missing CFP -> fill it in
                        cfps[filenames.index(stem)] = cfp_text
                    else:
                        # Different/complementary CFP -> preserve all existing CFPs and append
                        unique_stem = stem
                        if unique_stem in filenames:
                            counter = 2
                            while f"{stem}_{counter}" in filenames:
                                counter += 1
                            unique_stem = f"{stem}_{counter}"
                        filenames.append(unique_stem)
                        cfps.append(cfp_text)
                elif stem not in filenames:
                    filenames.append(stem)
                    cfps.append("")

                created_at = existing_event.get("created_at") or now_iso

                self.events.replace_one(
                    {"_id": idx},
                    {
                        "_id": idx,
                        "index": idx,
                        "filenames": filenames,
                        "cfps": cfps,
                        "llm-output": merged_llm_output,
                        "processed": merged_processed,
                        "created_at": created_at,
                        "processed_at": now_iso
                    }
                )
                self.last_saved_index = idx
                return merged_processed
            else:
                # Fallback if events_index doc exists but events doc is missing
                cfps = [cfp_text if cfp_text is not None else ""]
                self.events.insert_one({
                    "_id": idx,
                    "index": idx,
                    "filenames": [stem],
                    "cfps": cfps,
                    "llm-output": llm_output,
                    "processed": conf_dict,
                    "created_at": now_iso,
                    "processed_at": now_iso
                })
                self.last_saved_index = idx
                return conf_dict
        else:
            # Generate new progressive index
            max_doc = self.events_index.find_one(sort=[("index", -1)])
            new_idx = (max_doc["index"] + 1) if max_doc else 1

            # Insert into events_index
            self.events_index.insert_one({
                "index": new_idx,
                "event_name": event_name_str,
                "conference_series": conference_series_str,
                "year": year_str
            })

            cfps = [cfp_text if cfp_text is not None else ""]

            # Insert into events
            self.events.insert_one({
                "_id": new_idx,
                "index": new_idx,
                "filenames": [stem],
                "cfps": cfps,
                "llm-output": llm_output,
                "processed": conf_dict,
                "created_at": now_iso,
                "processed_at": now_iso
            })
            self.last_saved_index = new_idx
            return conf_dict


class StorageToBoth:
    def __init__(self, dest_folder: str, uri: str, db_name: str):
        self.file_storage = StorageToFile(dest_folder)
        self.mongo_storage = StorageToMongo(uri, db_name)
        self.last_saved_index = None

    def is_processed(self, filename: str) -> bool:
        """Check if the conference file has already been processed in either file storage or MongoDB."""
        return self.file_storage.is_processed(filename) or self.mongo_storage.is_processed(filename)

    def load(self, filename: str) -> dict:
        """Load the saved data. Prefers MongoDB (which holds merged events & CFPs), falls back to file storage."""
        try:
            return self.mongo_storage.load(filename)
        except Exception:
            return self.file_storage.load(filename)

    def find_matching_events(self, conf_dict: dict, filename: str = None) -> dict:
        """Delegate canonical/fuzzy event matching to MongoDB."""
        return self.mongo_storage.find_matching_events(conf_dict, filename=filename)

    def save(self, filename: str, conf_dict: dict, llm_output: dict, cfp_text: str = None, target_index: int = None, force_new: bool = False):
        """Save both the raw LLM output and the fully processed conference data to both file storage and MongoDB."""
        self.file_storage.save(filename, conf_dict, llm_output, cfp_text, target_index=target_index, force_new=force_new)
        res = self.mongo_storage.save(filename, conf_dict, llm_output, cfp_text, target_index=target_index, force_new=force_new)
        self.last_saved_index = self.mongo_storage.last_saved_index
        return res


# Aliases as requested
storage_to_file = StorageToFile
storage_to_mongo = StorageToMongo
storage_to_both = StorageToBoth


class ConferenceStorage:
    def __new__(cls, dest_folder: str):
        config = configparser.ConfigParser()
        config.read('config.ini')
        storage_type = config.get('STORAGE', 'type', fallback='file')
        # Clean inline comments and whitespace
        storage_type = storage_type.split('#')[0].split(';')[0].strip()

        uri = config.get('MONGODB', 'uri', fallback='mongodb://localhost:27017/')
        db_name = config.get('MONGODB', 'db_name', fallback='coci')

        if storage_type == 'mongodb':
            return StorageToMongo(uri, db_name)
        elif storage_type == 'both':
            return StorageToBoth(dest_folder, uri, db_name)
        else:
            return StorageToFile(dest_folder)

