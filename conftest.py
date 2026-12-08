from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv
from playwright.sync_api import Page
import re


PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Load local credentials automatically. The .env file is ignored by git.
load_dotenv(PROJECT_ROOT / ".env", override=False)

from pages.auth import login_super_admin
from pages.organizations_page import OrganizationsPage

BASE_URL = os.getenv("BASE_URL", "http://189.72.191.228:6002").rstrip("/")


@pytest.fixture(autouse=True)
def optional_test_data_reset():
    """Run an optional user-supplied QA database reset command before each test."""
    command = os.getenv("TEST_DATA_RESET_COMMAND", "").strip()
    if command:
        completed = subprocess.run(shlex.split(command), check=False, capture_output=True, text=True)
        if completed.returncode != 0:
            raise RuntimeError(
                "TEST_DATA_RESET_COMMAND failed.\n"
                f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
            )
    yield


def _sign_out_if_visible(page: Page) -> None:
    """End the server-side session so the next test can sign in cleanly.

    The LoadSure login page reports that an account may only be active on one
    device at a time. Closing a Playwright context does not necessarily send a
    logout request, so explicitly click the application's Sign out control.
    """
    if page.is_closed():
        return

    candidates = (
        page.get_by_role("link", name=re.compile(r"sign out|log out", re.I)),
        page.get_by_role("button", name=re.compile(r"sign out|log out", re.I)),
        page.get_by_text(re.compile(r"^\s*(sign out|log out)\s*$", re.I)),
    )
    for locator in candidates:
        try:
            for index in range(locator.count()):
                item = locator.nth(index)
                if item.is_visible():
                    item.click(timeout=3_000)
                    # A logout may navigate to /login or clear the sidebar in-place.
                    return
        except Exception as exc:  # noqa: BLE001 - do not mask the test result.
            print(f"WARNING: Could not complete application logout: {exc}")
            return

    print("WARNING: Sign out control was not visible; the server session may remain active.")


@pytest.fixture
def organizations(page: Page) -> OrganizationsPage:
    """Log in, execute one test, clean QA data, and explicitly log out.

    Explicit logout is important because the application rejects a new login
    while the same account still has a session active on another device/context.
    """
    login_super_admin(page, BASE_URL)
    orgs = OrganizationsPage(page, BASE_URL)
    orgs.goto()
    orgs.cleanup_reserved_qa_data()
    yield orgs
    try:
        orgs.cleanup_reserved_qa_data()
    except Exception as exc:  # noqa: BLE001 - keep the original test result intact.
        print(f"WARNING: QA data cleanup did not complete: {exc}")
    finally:
        _sign_out_if_visible(page)


@pytest.fixture(scope="session")
def base_url() -> str:
    """Share the target URL for the session-scoped pytest-playwright fixtures."""
    return BASE_URL
