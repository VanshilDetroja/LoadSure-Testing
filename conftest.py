from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv
from playwright.sync_api import Page

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env", override=False)

from pages.auth import login_super_admin, sign_out  # noqa: E402
from pages.organizations_page import OrganizationsPage  # noqa: E402

BASE_URL = (os.getenv("BASE_URL") or "http://189.72.191.228:6002").rstrip("/")


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1440, "height": 900}, "ignore_https_errors": True}


@pytest.fixture(autouse=True)
def optional_test_data_reset():
    """Run an optional QA database reset command before each test."""
    command = os.getenv("TEST_DATA_RESET_COMMAND", "").strip()
    if command:
        done = subprocess.run(shlex.split(command), check=False, capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"TEST_DATA_RESET_COMMAND failed.\nstdout:\n{done.stdout}\nstderr:\n{done.stderr}")
    yield


@pytest.fixture
def organizations(page: Page) -> OrganizationsPage:
    """Log in as Super admin, open Organizations, clean QA data, and always sign out.

    The app allows one active session per account, so signing out after every
    test is required for the next test to be able to log in.
    """
    page.set_default_timeout(15_000)
    login_super_admin(page, BASE_URL)
    orgs = OrganizationsPage(page, BASE_URL)
    orgs.goto()
    orgs.cleanup_reserved_qa_data()
    yield orgs
    try:
        orgs.cleanup_reserved_qa_data()
    except Exception as exc:  # noqa: BLE001 - never hide the real test result
        print(f"WARNING: QA data cleanup did not complete: {exc}")
    finally:
        if not sign_out(page):
            print("WARNING: Sign out control not visible; the server session may remain active.")
