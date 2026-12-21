#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import time
import requests


def mask_key(key: str) -> str:
    if not key or "ADD HERE" in key.upper():
        return "Not configured"
    k = key.strip()
    if len(k) <= 8:
        return "••••"
    return f"{k[:4]}••••{k[-4:]}"


def format_seconds(seconds) -> str:
    try:
        secs = int(float(seconds))
        if secs < 0:
            return "Soon"
        hrs, rem = divmod(secs, 3600)
        mins, _ = divmod(rem, 60)
        if hrs > 0:
            return f"{hrs}h {mins}m"
        return f"{mins}m"
    except Exception:
        return "—"


def check_openalex(cfg) -> dict:
    api_key = cfg.get('OPENALEX', 'openalex_api', fallback='').strip()
    has_key = bool(api_key) and "ADD HERE" not in api_key.upper()
    email = cfg.get('TEAM', 'email', fallback='').strip()

    result = {
        "name": "OpenAlex API",
        "status": "unknown",
        "latency_ms": None,
        "details": "",
        "has_key": has_key,
        "masked_key": mask_key(api_key),
        "credits_limit": None,
        "credits_used": None,
        "credits_remaining": None,
        "reset_seconds": None,
        "raw_rate_limit": None,
    }

    headers = {"User-Agent": f"COCI/2.0 (mailto:{email})" if email else "COCI/2.0"}
    t0 = time.perf_counter()
    try:
        # 1. Query dedicated /rate-limit endpoint if API key is configured
        params = {"api_key": api_key} if has_key else {}
        resp = requests.get("https://api.openalex.org/rate-limit", params=params, headers=headers, timeout=8)
        latency = round((time.perf_counter() - t0) * 1000)
        result["latency_ms"] = latency

        if resp.status_code == 200:
            result["status"] = "online"
            data = resp.json() if resp.content else {}
            result["raw_rate_limit"] = data

            # OpenAlex /rate-limit may nest fields under "rate_limit" or at top level
            rl = data.get("rate_limit", data) if isinstance(data, dict) else {}

            def pick_num(d, *keys):
                for k in keys:
                    if isinstance(d, dict) and d.get(k) is not None:
                        try:
                            return float(d[k])
                        except Exception:
                            pass
                return None

            # Check USD budget fields first (e.g. $1.000 daily budget, $0.934 remaining)
            is_usd = False
            limit = pick_num(rl, "daily_budget_usd")
            used = pick_num(rl, "daily_used_usd")
            remaining = pick_num(rl, "daily_remaining_usd")
            if limit is not None or remaining is not None:
                is_usd = True
            else:
                limit = pick_num(rl, "credits_limit", "daily_limit", "limit")
                used = pick_num(rl, "credits_used", "daily_used", "used")
                remaining = pick_num(rl, "credits_remaining", "daily_remaining", "remaining")

            reset_raw = pick_num(rl, "resets_in_seconds", "reset_in_seconds", "reset")
            reset_s = int(reset_raw) if reset_raw is not None else None

            # Fallback to HTTP rate-limit headers
            if limit is None and resp.headers.get("X-RateLimit-Limit"):
                try:
                    limit = float(resp.headers["X-RateLimit-Limit"])
                except Exception:
                    pass
            if remaining is None and resp.headers.get("X-RateLimit-Remaining"):
                try:
                    remaining = float(resp.headers["X-RateLimit-Remaining"])
                except Exception:
                    pass
            if reset_s is None and resp.headers.get("X-RateLimit-Reset"):
                try:
                    reset_s = int(float(resp.headers["X-RateLimit-Reset"]))
                except Exception:
                    pass

            if limit is not None and remaining is not None and used is None:
                used = max(0.0, limit - remaining)
            elif limit is not None and used is not None and remaining is None:
                remaining = max(0.0, limit - used)

            result["credits_limit"] = limit
            result["credits_used"] = used
            result["credits_remaining"] = remaining
            result["is_usd"] = is_usd
            result["reset_seconds"] = reset_s
            result["details"] = "OpenAlex API is operational."
        else:
            # Fallback ping to /authors?per-page=1 in case /rate-limit requires a key
            resp2 = requests.get(
                "https://api.openalex.org/authors",
                params={**params, "per-page": 1},
                headers=headers,
                timeout=8,
            )
            result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
            if resp2.status_code == 200:
                result["status"] = "online"
                if resp2.headers.get("X-RateLimit-Limit"):
                    result["credits_limit"] = float(resp2.headers["X-RateLimit-Limit"])
                if resp2.headers.get("X-RateLimit-Remaining"):
                    result["credits_remaining"] = float(resp2.headers["X-RateLimit-Remaining"])
                if resp2.headers.get("X-RateLimit-Reset"):
                    result["reset_seconds"] = int(float(resp2.headers["X-RateLimit-Reset"]))
                if result["credits_limit"] is not None and result["credits_remaining"] is not None:
                    result["credits_used"] = max(0, result["credits_limit"] - result["credits_remaining"])
                result["details"] = "OpenAlex API is operational (via authors endpoint)."
            elif resp2.status_code == 429:
                result["status"] = "degraded"
                result["details"] = "Rate limit / daily quota reached (HTTP 429)."
            elif resp2.status_code in (401, 403):
                result["status"] = "offline"
                result["details"] = f"Authentication error (HTTP {resp2.status_code}). Check openalex_api in config.ini."
            else:
                result["status"] = "offline"
                result["details"] = f"Unexpected response (HTTP {resp2.status_code})."
    except Exception as e:
        result["status"] = "offline"
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        result["details"] = f"Request failed: {e}"

    return result


def check_llm_api(cfg) -> dict:
    api_url = cfg.get('DEFAULT', 'api_url', fallback='https://openrouter.ai/api/v1').strip().rstrip("/")
    api_key = cfg.get('DEFAULT', 'api_key', fallback='').strip()
    model = cfg.get('DEFAULT', 'model', fallback='openai/gpt-4o').strip()
    has_key = bool(api_key) and "ADD HERE" not in api_key.upper()
    is_openrouter = "openrouter.ai" in api_url.lower()
    provider = "OpenRouter" if is_openrouter else ("OpenAI" if "openai.com" in api_url.lower() else "Custom OpenAI-Compatible")

    result = {
        "name": f"LLM API ({provider})",
        "provider": provider,
        "api_url": api_url,
        "model": model,
        "has_key": has_key,
        "masked_key": mask_key(api_key),
        "status": "unknown",
        "latency_ms": None,
        "details": "",
        "usage": None,
        "limit": None,
        "limit_remaining": None,
        "total_credits": None,
        "total_usage": None,
        "account_remaining": None,
        "key_label": None,
        "is_free_tier": None,
    }

    if not has_key:
        result["status"] = "offline"
        result["details"] = "API key is not configured in config.ini."
        return result

    headers = {"Authorization": f"Bearer {api_key}"}
    t0 = time.perf_counter()
    try:
        if is_openrouter:
            # 1. Standard key info endpoint (works with any OpenRouter API key)
            resp = requests.get(f"{api_url}/key", headers=headers, timeout=8)
            result["latency_ms"] = round((time.perf_counter() - t0) * 1000)

            if resp.status_code == 200:
                result["status"] = "online"
                data = resp.json().get("data", {})
                result["key_label"] = data.get("label")
                result["usage"] = data.get("usage")
                result["limit"] = data.get("limit")
                result["limit_remaining"] = data.get("limit_remaining")
                result["is_free_tier"] = data.get("is_free_tier")
                result["details"] = "OpenRouter API key is valid and active."

                # 2. Try account-level credits endpoint (returns total_credits & total_usage if permitted)
                try:
                    c_resp = requests.get(f"{api_url}/credits", headers=headers, timeout=6)
                    if c_resp.status_code == 200:
                        c_data = c_resp.json().get("data", {})
                        tot_c = c_data.get("total_credits")
                        tot_u = c_data.get("total_usage")
                        if tot_c is not None and tot_u is not None:
                            result["total_credits"] = float(tot_c)
                            result["total_usage"] = float(tot_u)
                            result["account_remaining"] = max(0.0, float(tot_c) - float(tot_u))
                except Exception:
                    pass
            elif resp.status_code in (401, 403):
                result["status"] = "offline"
                result["details"] = f"Invalid or unauthorized API key (HTTP {resp.status_code})."
            else:
                result["status"] = "degraded"
                result["details"] = f"Unexpected response (HTTP {resp.status_code})."
        else:
            # OpenAI or compatible provider: ping /models to verify auth and connectivity
            resp = requests.get(f"{api_url}/models", headers=headers, timeout=8)
            result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
            if resp.status_code == 200:
                result["status"] = "online"
                result["details"] = f"{provider} API is reachable and key is valid. (Billing balance is managed in the provider dashboard.)"
            elif resp.status_code in (401, 403):
                result["status"] = "offline"
                result["details"] = f"Authentication failed (HTTP {resp.status_code}). Check api_key in config.ini."
            elif resp.status_code == 429:
                result["status"] = "degraded"
                result["details"] = "Rate limit or quota exceeded (HTTP 429)."
            else:
                result["status"] = "offline"
                result["details"] = f"Unexpected response (HTTP {resp.status_code})."
    except Exception as e:
        result["status"] = "offline"
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        result["details"] = f"Request failed: {e}"

    return result
