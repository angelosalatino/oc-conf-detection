#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import time
import hmac
import hashlib
import streamlit as st
import streamlit.components.v1 as components

ADMIN_COOKIE_NAME = "coci_admin_session"


def _make_admin_token(password: str, expires_ts: int) -> str:
    payload = str(expires_ts)
    sig = hmac.new(password.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def _verify_admin_token(token: str, password: str) -> int | None:
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    payload, sig = parts
    try:
        expires_ts = int(payload)
    except ValueError:
        return None
    if expires_ts <= int(time.time()):
        return None
    expected_sig = hmac.new(password.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected_sig):
        return expires_ts
    return None


def require_admin_auth(config, vis, unconfigured_title: str = "🛠️ COCI Admin", login_title: str = "🔒 COCI Admin Login", form_key: str = "admin_login_form") -> None:
    """Enforce password + persistent HMAC cookie authentication for protected COCI pages.

    Stops page execution via `st.stop()` if the user is not authenticated.
    Signing in on any protected page (Curate or Admin) authenticates the shared session cookie.
    """
    admin_password = config.get('ADMIN', 'password', fallback='').strip()
    try:
        _raw_hours = config.get('ADMIN', 'session_hours', fallback='24').split('#')[0].split(';')[0].strip()
        admin_session_hours = float(_raw_hours)
        if admin_session_hours <= 0:
            admin_session_hours = 24.0
    except Exception:
        admin_session_hours = 24.0
    admin_session_seconds = int(admin_session_hours * 3600)

    if not admin_password or admin_password == 'CHANGE_ME_ADMIN_PASSWORD':
        st.title(unconfigured_title)
        st.warning(
            "⚠️ **Admin access is not configured yet.**\n\n"
            "Add an `[ADMIN]` section to your `config.ini` file with a strong password:\n"
            "```ini\n"
            "[ADMIN]\n"
            "password = your_strong_password_here\n"
            "service_name = coci.service\n"
            "session_hours = 24\n"
            "```"
        )
        vis.render_footer()
        st.stop()

    if 'admin_authenticated' not in st.session_state:
        st.session_state['admin_authenticated'] = False

    # Expire in-memory session if its deadline has passed
    if st.session_state.get('admin_authenticated'):
        _exp = st.session_state.get('admin_session_expires', 0)
        if _exp and _exp <= int(time.time()):
            st.session_state['admin_authenticated'] = False
            st.session_state.pop('admin_session_expires', None)

    # Check persistent signed cookie if not yet authenticated in this WebSocket session
    _just_logged_out = st.session_state.pop('_admin_clear_cookie', False)
    if not st.session_state['admin_authenticated'] and not _just_logged_out:
        try:
            _cookie_val = st.context.cookies.get(ADMIN_COOKIE_NAME, "")
        except Exception:
            _cookie_val = ""
        _valid_exp = _verify_admin_token(_cookie_val, admin_password)
        if _valid_exp is not None:
            st.session_state['admin_authenticated'] = True
            st.session_state['admin_session_expires'] = _valid_exp

    if not st.session_state['admin_authenticated']:
        if _just_logged_out:
            components.html(
                f"""<script>
                try {{
                    window.parent.document.cookie = "{ADMIN_COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax";
                }} catch (e) {{}}
                </script>""",
                height=0,
            )
        st.title(login_title)
        col_l, col_m, col_r = st.columns([1, 2, 1])
        with col_m:
            with st.form(form_key):
                entered_pw = st.text_input("Admin Password", type="password", placeholder="Enter admin password")
                login_btn = st.form_submit_button("Sign In", type="primary", width="stretch")
            if login_btn:
                if hmac.compare_digest(entered_pw, admin_password):
                    _exp_ts = int(time.time()) + admin_session_seconds
                    st.session_state['admin_authenticated'] = True
                    st.session_state['admin_session_expires'] = _exp_ts
                    st.session_state['_admin_set_cookie'] = _make_admin_token(admin_password, _exp_ts)
                    st.rerun()
                else:
                    st.error("❌ Incorrect password.")
        vis.render_footer()
        st.stop()

    # Persist signed session cookie in browser after successful sign-in
    _pending_cookie = st.session_state.pop('_admin_set_cookie', None)
    if _pending_cookie:
        components.html(
            f"""<script>
            try {{
                const secure = window.parent.location.protocol === 'https:' ? '; Secure' : '';
                window.parent.document.cookie = "{ADMIN_COOKIE_NAME}={_pending_cookie}; path=/; max-age={admin_session_seconds}; SameSite=Lax" + secure;
            }} catch (e) {{}}
            </script>""",
            height=0,
        )


def trigger_admin_logout() -> None:
    """Clear in-memory authentication and expire the persistent browser cookie."""
    st.session_state['admin_authenticated'] = False
    st.session_state.pop('admin_session_expires', None)
    st.session_state['_admin_clear_cookie'] = True
    st.rerun()
