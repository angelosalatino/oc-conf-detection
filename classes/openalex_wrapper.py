import pyalex
from pyalex import Authors, Institutions
from rapidfuzz.distance import Levenshtein
from rapidfuzz import fuzz
import country_converter as coco



class OpenAlexWrapper:
    def __init__(self, debug=False, openalex_api=""):
        self.debug = debug
        self.priority_types = {
            "education": 0, "company": 1, "facility": 2, 
            "healthcare": 3, "funder": 4, "government": 5, 
            "archive": 6, "other": 7
        }
        
        pyalex.config.api_key = openalex_api

    @staticmethod
    def populate_missing_h_indices(organisers_list: list, openalex_api: str = "", source_organisers: list = None) -> list:
        """
        Restore known in-memory h-index values from source_organisers and batch-fetch missing
        h-indices from OpenAlex (up to 50 author IDs per request) without persisting to DB.
        """
        if not organisers_list:
            return organisers_list

        h_map = {}
        if source_organisers:
            for o in source_organisers:
                if isinstance(o, dict) and o.get("h_index") is not None:
                    for k in (o.get("orcid"), o.get("openalex_page"), (o.get("organiser_name") or "").strip().lower()):
                        if k:
                            h_map[k] = o["h_index"]

        missing_oa_ids = []
        for o in organisers_list:
            if not isinstance(o, dict):
                continue
            if o.get("h_index") is None and h_map:
                for k in (o.get("orcid"), o.get("openalex_page"), (o.get("organiser_name") or "").strip().lower()):
                    if k and k in h_map:
                        o["h_index"] = h_map[k]
                        break
            if o.get("h_index") is None:
                oa_url = str(o.get("openalex_page") or "").strip()
                if oa_url.startswith("http"):
                    short_id = oa_url.rstrip("/").split("/")[-1]
                    if short_id and short_id not in missing_oa_ids:
                        missing_oa_ids.append(short_id)

        if missing_oa_ids:
            try:
                import requests
                api_key = str(openalex_api or "").strip()
                fetched_h = {}
                for i in range(0, len(missing_oa_ids), 50):
                    batch = missing_oa_ids[i:i + 50]
                    params = {
                        "filter": f"openalex:{'|'.join(batch)}",
                        "select": "id,summary_stats",
                        "per-page": len(batch),
                    }
                    if api_key and "ADD HERE" not in api_key.upper():
                        params["api_key"] = api_key
                    resp = requests.get("https://api.openalex.org/authors", params=params, timeout=8)
                    if resp.status_code == 200:
                        for auth in resp.json().get("results", []):
                            aid = str(auth.get("id") or "").rstrip("/")
                            stats = auth.get("summary_stats") or {}
                            h_val = stats.get("h_index") if isinstance(stats, dict) else auth.get("h_index")
                            if aid and h_val is not None:
                                fetched_h[aid] = h_val
                                fetched_h[aid.split("/")[-1]] = h_val

                if fetched_h:
                    for o in organisers_list:
                        if isinstance(o, dict) and o.get("h_index") is None:
                            oa_url = str(o.get("openalex_page") or "").strip().rstrip("/")
                            short_id = oa_url.split("/")[-1] if oa_url else ""
                            if oa_url in fetched_h:
                                o["h_index"] = fetched_h[oa_url]
                            elif short_id in fetched_h:
                                o["h_index"] = fetched_h[short_id]
            except Exception:
                pass

        return organisers_list

    @staticmethod
    def standardize_country(country_val) -> str:
        if not country_val or not str(country_val).strip():
            return ""
        val = str(country_val).strip()
        try:
            converted = coco.convert(names=val, to='name_short', not_found=None)
            if converted and str(converted).strip() and str(converted).lower() != "not found":
                return str(converted).strip()
        except Exception:
            pass
        return val

    def enrich_organisers(self, organisers: list, year: str) -> list:
        if year is None: 
            year_int = 2026
        else: 
            year_int = int(year)
        
        to_clean = False
        list_of_institutions = []
        for organiser in organisers:
            list_of_institutions.append(organiser.get("organiser_affiliation", ""))
        
        if len(list_of_institutions) >= len(set(list_of_institutions)) * 4 and len(list_of_institutions) > 0:
            to_clean = True
            
        if to_clean:
            for organiser in organisers:
                organiser["organiser_affiliation"] = ""
                organiser["organiser_country"] = ""
                organiser["affiliation_ror"] = ""
                organiser["affiliation_provenance"] = ""
                
        for organiser in organisers:
            if organiser.get("affiliation_provenance") == "OA":
                organiser["organiser_affiliation"] = ""
                organiser["organiser_country"] = ""
                
            organiser["openalex_name"] = ""
            organiser["openalex_page"] = ""
            organiser["orcid"] = ""
            organiser["affiliation_ror"] = ""
            organiser["affiliation_provenance"] = ""
            organiser["verified"] = False

            if self.debug:
                print("+++++++++++++++++++++++++++++++++++++++++++++++++++++++")
                print(organiser)
            
            find_author_with_less_info = False
            openalex_matched_organiser = dict()
            
            # Attempt 1: Search using Institution + Author Name
            if len(organiser.get("organiser_affiliation", "")) > 0:
                if self.debug: print(f"Found {len(organiser['organiser_affiliation'])} affiliations")
                insts = Institutions().search(organiser["organiser_affiliation"]).get()
                if len(insts) > 0:
                    inst_id = insts[0]["id"].replace("https://openalex.org/", "")
                    auths = Authors().search(organiser["organiser_name"]).filter(affiliations={"institution":{"id": inst_id}}).get()
                    if len(auths) > 0:        
                        if self.debug: print(f"{len(auths)} search results found for the author")
                        openalex_matched_organiser = auths[0]
                    else:
                        find_author_with_less_info = True
                        if self.debug: print(f"For {organiser['organiser_name']} I could not find a record")
                else:
                    find_author_with_less_info = True
                    if self.debug: print(f"For {organiser['organiser_name']} I could not find a record of their institution")
            else:
                find_author_with_less_info = True
                if self.debug: print(f"For {organiser['organiser_name']} there is no affiliation")
        
            # Attempt 2: Search for authors without institution info
            if find_author_with_less_info:
                auths = Authors().search(organiser['organiser_name']).get()
                if len(auths) == 1:
                    openalex_matched_organiser = auths[0]
                elif len(auths) == 0:
                    if self.debug: print(f"For {organiser['organiser_name']} I could not find a record, AGAIN")
                else:
                    if self.debug: print(f"Found multiple records for {organiser['organiser_name']}")
                    new_auths = sorted(auths, key=lambda item: item['works_count'], reverse=True)
        
                    max_similarity = 0
                    final_position = -1
                    for author_position, new_auth in enumerate(new_auths):
                        all_alternative_names = new_auth["display_name_alternatives"]
                        for alternative_name in all_alternative_names:
                            author_similarity = Levenshtein.normalized_similarity(alternative_name, organiser['organiser_name'])
                            if author_similarity > max_similarity:
                                if self.debug: print(f"{alternative_name}; {author_position}; {author_similarity}")
                                max_similarity = author_similarity
                                final_position = author_position
                    if final_position != -1:
                        openalex_matched_organiser = new_auths[final_position]
                    
            if len(openalex_matched_organiser) > 0:
                organiser["openalex_name"] = openalex_matched_organiser["display_name"]
                organiser["openalex_page"] = openalex_matched_organiser["id"]
                organiser["orcid"] = ""
                
                if openalex_matched_organiser.get("orcid") is not None:
                    organiser["orcid"] = openalex_matched_organiser["orcid"]
                else:
                    if "orcid" in openalex_matched_organiser.get("ids", {}) and openalex_matched_organiser["ids"]["orcid"] is not None:
                        organiser["orcid"] = openalex_matched_organiser["ids"]["orcid"]

                # Attach h-index in memory for display (stripped before saving to DB/files)
                stats = openalex_matched_organiser.get("summary_stats")
                h_idx = stats.get("h_index") if isinstance(stats, dict) else None
                if h_idx is None:
                    h_idx = openalex_matched_organiser.get("h_index")
                if h_idx is not None:
                    organiser["h_index"] = h_idx
                
                # Case A: No valid affiliation from LLM
                if organiser.get("organiser_affiliation", "") == "": 
                    affiliations = openalex_matched_organiser.get("affiliations", [])
                    if self.debug: print(f"Found {len(affiliations)} affiliations (FOR THIS AUTHOR I DON'T HAVE CLEAR AFFILIATION)")
                    if affiliations and len(affiliations) > 0:
                        affiliations_dict = dict()
                        for institution_position, affiliation in enumerate(affiliations):
                            affiliations_dict[institution_position] = {
                                "pos": institution_position, 
                                "display_name": affiliation["institution"]["display_name"],
                                "type_priority": self.priority_types[affiliation["institution"]["type"]] if affiliation["institution"]["type"] in self.priority_types else 99, 
                                "min_years": min([abs(year_int - i) for i in affiliation["years"]]),
                                "activity": len(affiliation["years"])
                            }
                            
                        sorted_affiliation_history = sorted(affiliations_dict, key=lambda k: (affiliations_dict[k]["min_years"], affiliations_dict[k]["type_priority"]))
                        
                        if affiliations_dict[sorted_affiliation_history[0]]["min_years"] <= 10:
                            most_appropriate_affiliation = affiliations[sorted_affiliation_history[0]]
                            organiser["organiser_affiliation"] = most_appropriate_affiliation["institution"]["display_name"]
                            organiser["affiliation_ror"] = most_appropriate_affiliation["institution"].get("ror", "")
                            organiser["affiliation_provenance"] = "OA"
                            if not str(organiser.get("organiser_country") or "").strip():
                                oa_country_code = most_appropriate_affiliation["institution"].get("country_code", "")
                                if oa_country_code:
                                    organiser["organiser_country"] = self.standardize_country(oa_country_code)
                
                # Case B: Affiliation exists (from LLM)
                elif len(organiser.get("organiser_affiliation", "")) > 0: 
                    if organiser.get("affiliation_ror", "") == "":
                        max_similarity = 0
                        final_position = -1
                        affiliations = openalex_matched_organiser.get("affiliations", [])
                        if self.debug: print(f"Found {len(affiliations)} affiliations (FOR THIS AUTHOR I ALREADY HOLD INFO ABOUT AFFILIATION)")
                        
                        for institution_position, affiliation in enumerate(affiliations):
                            institution_similarity = fuzz.token_set_ratio(affiliation["institution"]["display_name"], organiser["organiser_affiliation"])
                            if self.debug: print(f'{affiliation["institution"]["display_name"]}; {institution_position}; {institution_similarity}')
                            if institution_similarity > max_similarity:
                                max_similarity = institution_similarity
                                final_position = institution_position
                        
                        if max_similarity >= 40 and final_position != -1:        
                            organiser_institution_from_OA = affiliations[final_position]["institution"]
                            organiser["affiliation_ror"] = organiser_institution_from_OA.get("ror", "")
                            organiser["verified"] = True
                            # Only fall back to OpenAlex country if CFP/LLM did not provide one
                            if not str(organiser.get("organiser_country") or "").strip():
                                oa_country_code = organiser_institution_from_OA.get("country_code", "")
                                if oa_country_code:
                                    organiser["organiser_country"] = self.standardize_country(oa_country_code)

            # Ensure any organiser country (from OpenAlex or LLM) is standardized to full form
            if organiser.get("organiser_country"):
                organiser["organiser_country"] = self.standardize_country(organiser["organiser_country"])
                    
        if self.debug: print("---------FINISHED ORGANISERS----------------")
        return organisers
