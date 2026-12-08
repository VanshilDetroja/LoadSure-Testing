"""Label-first login helpers for the LoadSure UI.

The login form must be allowed to finish its own request/navigation before the
helper navigates to another page. This is important for React/Vue forms that
submit asynchronously.
"""
from __future__ import annotations

import os
import re
from typing import Iterable

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, expect


LOGIN_URL_RE = re.compile(r"/login(?:/|$|\?)", re.I)


def _first_visible(candidates: Iterable[Locator]) -> Locator | None:
    for candidate in candidates:
        try:
            if candidate.count() and candidate.first.is_visible():
                return candidate.first
        except Exception:  # A selector may become stale during a redirect.
            continue
    return None


def _email_input(page: Page) -> Locator | None:
    return _first_visible(
        [
            page.get_by_label(re.compile(r"email|username", re.I)),
            page.get_by_role("textbox", name=re.compile(r"email|username", re.I)),
            page.locator('input[type="email"]'),
            page.locator('input[autocomplete="username"]'),
            page.locator('input[name*="email" i]'),
            page.locator('input[placeholder*="email" i]'),
            page.locator('input[placeholder*="username" i]'),
        ]
    )


def _password_input(page: Page) -> Locator | None:
    return _first_visible(
        [
            page.get_by_label(re.compile(r"password", re.I)),
            page.get_by_role("textbox", name=re.compile(r"password", re.I)),
            page.locator('input[type="password"]'),
            page.locator('input[name*="password" i]'),
            page.locator('input[placeholder*="password" i]'),
        ]
    )


def _open_login_screen(page: Page, base_url: str) -> tuple[Locator, Locator]:
    """Open dashboard; the app normally redirects unauthenticated users to /login."""
    root = base_url.rstrip("/")
    page.goto(f"{root}/dashboard", wait_until="domcontentloaded")

    email = _email_input(page)
    password = _password_input(page)

    if not email or not password:
        login_path = os.getenv("LOGIN_PATH", "/login").strip() or "/login"
        page.goto(f"{root}/{login_path.lstrip('/')}", wait_until="domcontentloaded")
        email = _email_input(page)
        password = _password_input(page)

    if not email or not password:
        raise AssertionError(
            "Could not detect the login form. Expected visible Email and Password "
            "fields. Check LOGIN_PATH and the selectors in pages/auth.py."
        )
    return email, password


def _login_error_text(page: Page) -> str:
    """Return a visible application alert, if the login page reports one."""
    for locator in (page.get_by_role("alert"), page.locator('[role="alert"]'), page.locator(".alert, .error, .invalid-feedback")):
        try:
            if locator.count():
                pieces = [value.strip() for value in locator.all_inner_texts() if value.strip()]
                if pieces:
                    return " | ".join(pieces)
        except Exception:
            continue
    return ""


def login_with_credentials(page: Page, base_url: str, email_value: str, password_value: str) -> None:
    """Submit credentials, wait for the login UI to disappear, then open Dashboard.

    Do not navigate to /dashboard immediately after clicking Sign in: doing so
    can cancel an asynchronous login request before the app stores its session.
    """
    email, password = _open_login_screen(page, base_url)
    email.fill(email_value)
    password.fill(password_value)

    submit = _first_visible(
        [
            page.get_by_role("button", name=re.compile(r"log\s*in|login|sign\s*in|continue", re.I)),
            page.locator('button[type="submit"]'),
            page.locator('input[type="submit"]'),
        ]
    )
    if submit:
        submit.click()
    else:
        password.press("Enter")

    # Wait for the login form to be dismissed by the application itself.
    # This lets its fetch/XHR request and client-side session update complete.
    try:
        expect(email).not_to_be_visible(timeout=20_000)
    except AssertionError as exc:
        error_text = _login_error_text(page)
        detail = f" Application message: {error_text}" if error_text else " No readable error message was displayed."
        raise RuntimeError(
            "Sign-in did not complete: the login form is still visible at "
            f"{page.url!r}.{detail} Check the credentials in .env and confirm "
            "that this account has Super Admin access."
        ) from exc

    # Only navigate after the login form has disappeared (successful login UI transition).
    dashboard_url = f"{base_url.rstrip('/')}/dashboard"
    if not page.url.rstrip("/").endswith("/dashboard"):
        page.goto(dashboard_url, wait_until="domcontentloaded")

    # If the application silently redirects back to login, authentication was not retained.
    if LOGIN_URL_RE.search(page.url):
        error_text = _login_error_text(page)
        detail = f" Application message: {error_text}" if error_text else ""
        raise RuntimeError(
            "The application redirected back to the login page after sign-in. "
            f"{detail} Verify the account role and session/cookie settings."
        )

    expect(page.get_by_role("heading", name=re.compile(r"dashboard", re.I))).to_be_visible(timeout=15_000)


def login_super_admin(page: Page, base_url: str) -> None:
    """Log in using SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASSWORD from .env."""
    email = os.getenv("SUPER_ADMIN_EMAIL", "").strip()
    password = os.getenv("SUPER_ADMIN_PASSWORD", "")
    if not email or not password:
        raise RuntimeError(
            "Super Admin login credentials are missing. Create a .env file in the "
            "project folder and set SUPER_ADMIN_EMAIL and SUPER_ADMIN_PASSWORD."
        )
    login_with_credentials(page, base_url, email, password)
