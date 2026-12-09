"""Login / logout helpers for the LoadSure UI.

`attempt_login` never raises for a rejected login; it returns a LoginResult
with a readable reason (page message, login API status, screenshot path).
`login_with_credentials` wraps it and raises RuntimeError on failure.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import NamedTuple

from playwright.sync_api import Locator, Page, expect

LOGIN_URL_RE = re.compile(r"/login(?:/|$|\?)", re.I)
ARTIFACT_DIR = Path("test-artifacts")

EMAIL_SELECTOR = 'input[type="email"], input[autocomplete="username"], input[name*="email" i]'
PASSWORD_SELECTOR = 'input[type="password"]'
ERROR_WORDS_RE = re.compile(
    r"invalid|incorrect|wrong|failed|not match|unauthori[sz]ed|already|another device|"
    r"active session|too many|locked|inactive|disabled|not found|error",
    re.I,
)


class LoginResult(NamedTuple):
    ok: bool
    detail: str = ""


def _is_visible(locator: Locator) -> bool:
    try:
        return locator.first.is_visible()
    except Exception:
        return False


def _open_login_form(page: Page, base_url: str) -> bool:
    """Go to the login screen and wait for the email + password inputs."""
    root = base_url.rstrip("/")
    login_path = (os.getenv("LOGIN_PATH") or "/login").strip() or "/login"
    for path in ("/dashboard", login_path):
        page.goto(f"{root}/{path.lstrip('/')}", wait_until="domcontentloaded")
        try:
            page.locator(EMAIL_SELECTOR).first.wait_for(state="visible", timeout=8_000)
            page.locator(PASSWORD_SELECTOR).first.wait_for(state="visible", timeout=2_000)
            return True
        except Exception:
            continue
    return False


def _visible_message(page: Page) -> str:
    """Collect any visible alert / toast / red text shown by the app."""
    pieces: list[str] = []
    selectors = (
        '[role="alert"]',
        '[role="status"]',
        "[aria-live]",
        '[class*="error" i]',
        '[class*="toast" i]',
        '[class*="text-red" i]',
        '[class*="bg-red" i]',
        '[class*="rose" i]',
    )
    for selector in selectors:
        try:
            loc = page.locator(selector)
            for i in range(min(loc.count(), 10)):
                item = loc.nth(i)
                if item.is_visible():
                    text = item.inner_text().strip()
                    if text and text not in pieces:
                        pieces.append(text)
        except Exception:
            continue
    if not pieces:
        try:
            lines = page.locator("body").inner_text().splitlines()
            pieces = [ln.strip() for ln in lines if ERROR_WORDS_RE.search(ln) and len(ln) < 300]
        except Exception:
            pass
    return " | ".join(pieces)


def attempt_login(
    page: Page,
    base_url: str,
    email_value: str,
    password_value: str,
    *,
    expect_dashboard: bool = True,
) -> LoginResult:
    """Try to sign in. Returns LoginResult(ok, detail) and never raises for a rejected login."""
    if not _open_login_form(page, base_url):
        return LoginResult(False, f"Login form not found at {page.url!r}. Check BASE_URL and LOGIN_PATH.")

    email = page.locator(EMAIL_SELECTOR).first
    password = page.locator(PASSWORD_SELECTOR).first
    email.fill(email_value)
    password.fill(password_value)

    submit = page.locator('button[type="submit"]').first
    if not _is_visible(submit):
        submit = page.get_by_role("button", name=re.compile(r"log\s*in|login|sign\s*in|continue", re.I)).first

    api_note = ""
    try:
        # Let the app finish its own login request before doing anything else.
        with page.expect_response(
            lambda r: r.request.method in {"POST", "PUT"} and r.request.resource_type in {"fetch", "xhr"},
            timeout=15_000,
        ) as response_info:
            submit.click()
        response = response_info.value
        try:
            body = response.text()[:300]
        except Exception:
            body = "<unreadable>"
        api_note = f" Login API: {response.request.method} {response.url} -> {response.status} {body!r}."
    except Exception:
        # No XHR seen (form may post normally); fall through to the UI checks.
        pass

    try:
        page.wait_for_url(lambda url: not LOGIN_URL_RE.search(url), timeout=15_000)
    except Exception:
        ARTIFACT_DIR.mkdir(exist_ok=True)
        shot = ARTIFACT_DIR / "login_failure.png"
        try:
            page.screenshot(path=str(shot), full_page=True)
        except Exception:
            pass
        message = _visible_message(page) or "none found on page"
        return LoginResult(
            False,
            f"Still on {page.url!r}. Page message: {message}.{api_note} Screenshot: {shot}",
        )

    if expect_dashboard:
        if not page.url.rstrip("/").endswith("/dashboard"):
            page.goto(f"{base_url.rstrip('/')}/dashboard", wait_until="domcontentloaded")
        if LOGIN_URL_RE.search(page.url):
            return LoginResult(False, "Redirected back to login after sign-in (session not retained).")
        try:
            expect(page.get_by_role("heading", name=re.compile(r"dashboard", re.I)).first).to_be_visible(
                timeout=15_000
            )
        except AssertionError:
            return LoginResult(False, f"Dashboard heading not visible at {page.url!r}.")
    return LoginResult(True, "")


def login_with_credentials(
    page: Page,
    base_url: str,
    email_value: str,
    password_value: str,
    *,
    expect_dashboard: bool = True,
) -> None:
    result = attempt_login(page, base_url, email_value, password_value, expect_dashboard=expect_dashboard)
    if not result.ok:
        raise RuntimeError(
            f"Sign-in failed for {email_value!r}. {result.detail} "
            "If the message mentions another device/session, sign out of that account "
            "everywhere (including other browsers) and rerun."
        )


def login_super_admin(page: Page, base_url: str) -> None:
    email = os.getenv("SUPER_ADMIN_EMAIL", "").strip()
    password = os.getenv("SUPER_ADMIN_PASSWORD", "")
    if not email or not password:
        raise RuntimeError("Set SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASSWORD in the .env file.")
    login_with_credentials(page, base_url, email, password)


def sign_out(page: Page) -> bool:
    """Click the app's Sign out / Log out control if it is visible. Returns True if clicked."""
    if page.is_closed():
        return False
    pattern = re.compile(r"^\s*(sign out|log out|logout)\s*$", re.I)
    candidates = (
        page.get_by_role("link", name=pattern),
        page.get_by_role("button", name=pattern),
        page.get_by_text(pattern),
    )
    for locator in candidates:
        try:
            for index in range(locator.count()):
                item = locator.nth(index)
                if item.is_visible():
                    item.click(timeout=5_000)
                    page.wait_for_load_state("domcontentloaded")
                    return True
        except Exception:
            continue
    return False
