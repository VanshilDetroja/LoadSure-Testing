"""Pytest implementation of the Organization Gherkin scenarios (Super admin)."""
from __future__ import annotations

import os
import re
from datetime import datetime

import pytest
from playwright.sync_api import Browser, Page, expect

from pages.testdata import make_image
from pages.auth import attempt_login, login_super_admin, login_with_credentials, sign_out
from pages.organizations_page import (
    ADD_FIELDS,
    BASELINE_ORG,
    MANDATORY_FIELDS,
    OrganizationsPage,
    label_regex,
)

# --------------------------------------------------------------------------
# Test files for the logo scenarios (valid image headers padded to size).
# --------------------------------------------------------------------------
PDF_SAMPLE = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"

# Real images (random noise, so size is predictable): png/jpg/webp are well under
# 2 MB, big.png is about 2.4 MB, gif and pdf are unsupported types.
LOGO_FILES = {
    "logo.png": make_image("png", 300),
    "logo.jpg": make_image("jpeg", 300),
    "logo.webp": make_image("webp", 300),
    "logo.gif": make_image("gif", 100),
    "logo.pdf": (PDF_SAMPLE, "application/pdf"),
    "big.png": make_image("png", 900),
}


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def add_logo(orgs: OrganizationsPage, dialog) -> None:
    """The app rejects Create/Save without a logo ("Organization logo is required")."""
    payload, mime = LOGO_FILES["logo.png"]
    accepted = orgs.upload_logo("logo.png", payload, mime, dialog)
    assert accepted, 'The "Select the logo area" window did not appear after choosing a valid PNG'


def ensure_logo(orgs: OrganizationsPage, dialog) -> None:
    """In Edit, add a logo only if the organization has none (no "Change" button)."""
    if dialog.get_by_role("button", name="Change", exact=True).count() == 0:
        add_logo(orgs, dialog)


def fill_valid(
    orgs: OrganizationsPage, dialog, overrides: dict[str, str] | None = None, logo: bool = True
) -> None:
    if logo:
        add_logo(orgs, dialog)
    data = dict(BASELINE_ORG)
    data.update(overrides or {})
    orgs.fill_organization(data, dialog)


def require_env(*names: str) -> dict[str, str]:
    missing = [n for n in names if not os.getenv(n)]
    if missing:
        pytest.skip("Needs environment variables: " + ", ".join(missing))
    return {n: os.environ[n] for n in names}


def assert_login_success(page: Page) -> None:
    expect(page).not_to_have_url(re.compile(r"/login(?:/|$|\?)", re.I), timeout=10_000)


def toggle_status(orgs: OrganizationsPage, name: str) -> None:
    row = orgs.assert_row_visible(name)
    orgs.status_toggle(row).click(force=True)


ACTIVE_RE = re.compile(r"^\s*Active\s*$")
DISABLED_RE = re.compile(r"^\s*(Disabled|Inactive)\s*$")  # the app shows "Disabled"


# ==========================================================================
# ADD: UI
# ==========================================================================
def test_add_organization_modal_shows_all_expected_fields(organizations: OrganizationsPage):
    dialog = organizations.open_add_modal()
    expect(dialog.get_by_text("Add organization", exact=True).first).to_be_visible()
    for label in ADD_FIELDS:
        expect(organizations.field(label, dialog)).to_be_visible()
    for name in ("Upload", "Cancel", "Create organization"):
        expect(organizations.button(name, dialog)).to_be_visible()
    expect(dialog.get_by_text("PNG, JPEG or WebP, up to 2 MB", exact=True)).to_be_visible()
    expect(
        dialog.get_by_text(
            "The organization signs in with its email and this password (8+ characters, a letter and a number)",
            exact=True,
        )
    ).to_be_visible()


def test_mandatory_fields_have_asterisks_and_address_line_2_does_not(organizations: OrganizationsPage):
    dialog = organizations.open_add_modal()
    for label in MANDATORY_FIELDS:
        label_el = organizations.label_element(label, dialog)
        text = label_el.inner_text()
        assert "*" in text, f'Expected a required asterisk for "{label}"; got {text!r}'
        star = label_el.get_by_text("*", exact=True)
        if star.count():
            r, g, b = organizations.rgb_of(star.first)
            assert r > 150 and r > g + 60 and r > b + 60, (
                f'Expected a red asterisk for "{label}", got rgb({r}, {g}, {b})'
            )
    optional = organizations.label_element("Address line 2", dialog)
    assert "*" not in optional.inner_text()


def test_cancel_add_modal_does_not_create_organization(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    organizations.fill_field("Organization name", "QA Org One", dialog)
    organizations.click_button("Cancel", dialog)
    expect(dialog).to_be_hidden()
    organizations.assert_total(base)
    expect(organizations.data_rows().filter(has_text="QA Org One")).to_have_count(0)


# ==========================================================================
# ADD: positive
# ==========================================================================
def test_create_organization_with_mandatory_fields_only(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    data = {k: v for k, v in BASELINE_ORG.items() if k != "Address line 2"}
    dialog = organizations.open_add_modal()
    add_logo(organizations, dialog)
    organizations.fill_organization(data, dialog)
    organizations.click_button("Create organization", dialog)
    expect(dialog).to_be_hidden()
    organizations.assert_total(base + 1)
    row = organizations.assert_row_visible("QA Org One")
    expect(row).to_contain_text("qa.org1@example.com")
    expect(row).to_contain_text("Morbi, Gujarat")
    expect(organizations.cell(row, "clients")).to_have_text("0")
    expect(organizations.cell(row, "inspectors")).to_have_text("0")


def test_create_organization_with_all_fields_and_valid_logo(organizations: OrganizationsPage):
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {
        "Organization name": "QA Org Two",
        "Email": "qa.org2@example.com",
        "Mobile number": "9876543211",
    })
    organizations.click_button("Create organization", dialog)
    expect(dialog).to_be_hidden()
    row = organizations.assert_row_visible("QA Org Two")
    expect(row.locator("img").first).to_be_visible()


@pytest.mark.parametrize("field", MANDATORY_FIELDS)
def test_blank_mandatory_field_blocks_creation(organizations: OrganizationsPage, field: str):
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog)
    organizations.clear_field(field, dialog)
    organizations.click_button("Create organization", dialog)
    organizations.assert_inline_error(field, dialog)
    expect(dialog).to_be_visible()
    assert organizations.total_from_footer() == initial_total


def test_address_line_2_is_optional(organizations: OrganizationsPage):
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog)
    organizations.clear_field("Address line 2", dialog)
    organizations.click_button("Create organization", dialog)
    expect(dialog).to_be_hidden()
    organizations.assert_row_visible("QA Org One")


# ==========================================================================
# ADD: field validation
# ==========================================================================
@pytest.mark.parametrize("email", ["qa.org1example.com", "qa.org1@", "qa org@example.com", "@example.com"])
def test_invalid_email_format_is_rejected(organizations: OrganizationsPage, email: str):
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Email": email})
    organizations.click_button("Create organization", dialog)
    organizations.assert_inline_error("Email", dialog)
    assert organizations.total_from_footer() == initial_total


@pytest.mark.parametrize("mobile", ["98765abcde", "987654321", "0000000000000"])
def test_invalid_mobile_number_is_rejected(organizations: OrganizationsPage, mobile: str):
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Mobile number": mobile})
    organizations.click_button("Create organization", dialog)
    organizations.assert_inline_error("Mobile number", dialog)


@pytest.mark.parametrize("postal", ["36364", "3636411", "ABC123", "000000"])
def test_invalid_postal_code_is_rejected(organizations: OrganizationsPage, postal: str):
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Postal code": postal})
    organizations.click_button("Create organization", dialog)
    organizations.assert_inline_error("Postal code", dialog)


@pytest.mark.parametrize(
    ("password", "outcome"),
    [
        ("Abcde12", "rejected"),
        ("Abcdefgh", "rejected"),
        ("12345678", "rejected"),
        ("Abcdefg1", "accepted"),
        ("Pass@123!", "accepted"),
    ],
)
def test_login_password_rules_are_enforced(organizations: OrganizationsPage, password: str, outcome: str):
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Login password": password})
    organizations.click_button("Create organization", dialog)
    if outcome == "accepted":
        expect(dialog).to_be_hidden()
        organizations.assert_row_visible("QA Org One")
    else:
        organizations.assert_inline_error("Login password", dialog)
        expect(dialog).to_be_visible()


@pytest.mark.parametrize("name", ["BMQC", "bmqc", "  BMQC  "])
def test_duplicate_organization_name_is_rejected(organizations: OrganizationsPage, name: str):
    organizations.assert_row_visible("BMQC")
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Organization name": name})
    organizations.click_button("Create organization", dialog)
    organizations.assert_inline_error("Organization name", dialog)
    assert organizations.total_from_footer() == initial_total


@pytest.mark.parametrize("email", ["sahil_bmqc@gmail.com", "SAHIL_BMQC@GMAIL.COM"])
def test_duplicate_organization_email_is_rejected(organizations: OrganizationsPage, email: str):
    expect(organizations.row("BMQC")).to_contain_text("sahil_bmqc@gmail.com")
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Email": email})
    organizations.click_button("Create organization", dialog)
    organizations.assert_inline_error("Email", dialog)
    assert organizations.total_from_footer() == initial_total


def test_script_content_in_organization_name_is_not_executed(organizations: OrganizationsPage):
    payload = "<script>alert(1)</script>"
    dialogs: list[str] = []

    def on_dialog(d):
        dialogs.append(d.message)
        d.dismiss()

    organizations.page.on("dialog", on_dialog)
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog, {"Organization name": payload})
    organizations.click_button("Create organization", dialog)
    organizations.page.wait_for_timeout(1_000)
    assert dialogs == [], f"Unexpected JavaScript dialog(s): {dialogs}"

    row = organizations.data_rows().filter(has_text="alert(1)")
    if row.count():
        # If saved, it must be rendered as text, not parsed as a script element.
        assert organizations.page.locator("table script").count() == 0


@pytest.mark.parametrize(
    ("filename", "result"),
    [
        ("logo.png", "accepted"),
        ("logo.jpg", "accepted"),
        ("logo.webp", "accepted"),
        ("logo.gif", "rejected"),
        ("logo.pdf", "rejected"),
        ("big.png", "rejected"),
    ],
)
def test_logo_file_type_and_size_rules_are_enforced(organizations: OrganizationsPage, filename: str, result: str):
    dialog = organizations.open_add_modal()
    payload, mime = LOGO_FILES[filename]
    # A supported file opens the "Select the logo area" window; a rejected one must not.
    crop_opened = organizations.upload_logo(filename, payload, mime, dialog)
    if result == "accepted":
        assert crop_opened, f"{filename} should be accepted but the logo crop window did not open"
    else:
        assert not crop_opened, f"{filename} should be rejected but the logo crop window opened"


def test_double_clicking_create_makes_only_one_organization(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    fill_valid(organizations, dialog)
    organizations.button("Create organization", dialog).dblclick()
    organizations.assert_total(base + 1)
    organizations.assert_row_visible("QA Org One")
    expect(organizations.data_rows().filter(has_text="QA Org One")).to_have_count(1)


# ==========================================================================
# EDIT
# ==========================================================================
def test_edit_modal_opens_prefilled_with_current_values(organizations: OrganizationsPage):
    dialog = organizations.open_edit("BMQC")
    expect(organizations.field("Organization name", dialog)).to_have_value("BMQC")
    expect(organizations.field("Email", dialog)).to_have_value("sahil_bmqc@gmail.com")
    expect(organizations.field("New password", dialog)).to_have_value("")
    expect(dialog.get_by_text("Leave blank to keep the current password", exact=True)).to_be_visible()
    if dialog.get_by_role("button", name="Change", exact=True).count():
        expect(dialog.get_by_role("button", name="Remove", exact=True)).to_be_visible()


def test_update_organization_name(organizations: OrganizationsPage):
    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    try:
        organizations.fill_field("Organization name", "BMQC Updated", dialog)
        organizations.click_button("Save changes", dialog)
        expect(dialog).to_be_hidden()
        organizations.assert_row_visible("BMQC Updated")
    finally:
        if organizations.data_rows().filter(has_text="BMQC Updated").count():
            restore = organizations.open_edit("BMQC Updated")
            ensure_logo(organizations, restore)
            organizations.fill_field("Organization name", "BMQC", restore)
            organizations.click_button("Save changes", restore)
            expect(restore).to_be_hidden()
    organizations.assert_row_visible("BMQC")
    expect(organizations.data_rows().filter(has_text="BMQC Updated")).to_have_count(0)


def test_saving_without_changes_raises_no_uniqueness_error(organizations: OrganizationsPage):
    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    organizations.click_button("Save changes", dialog)
    expect(dialog).to_be_hidden()
    organizations.assert_row_visible("BMQC")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Organization name", "Asian Quality Services"),
        ("Email", "aqs_india@gmail.com"),
    ],
)
def test_editing_to_another_organizations_unique_value_is_rejected(
    organizations: OrganizationsPage, field: str, value: str
):
    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    organizations.fill_field(field, value, dialog)
    organizations.click_button("Save changes", dialog)
    organizations.assert_inline_error(field, dialog)
    expect(dialog).to_be_visible()


def test_clearing_mandatory_field_in_edit_is_blocked(organizations: OrganizationsPage):
    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    organizations.clear_field("Organization name", dialog)
    organizations.click_button("Save changes", dialog)
    organizations.assert_inline_error("Organization name", dialog)
    expect(dialog).to_be_visible()


def test_blank_new_password_keeps_current_password(organizations: OrganizationsPage, base_url: str):
    old_password = require_env("BMQC_OLD_PASSWORD")["BMQC_OLD_PASSWORD"]
    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    organizations.field("New password", dialog).fill("")
    organizations.click_button("Save changes", dialog)
    expect(dialog).to_be_hidden()
    assert sign_out(organizations.page), "Sign out control not found"
    login_with_credentials(
        organizations.page, base_url, "sahil_bmqc@gmail.com", old_password, expect_dashboard=False
    )
    assert_login_success(organizations.page)


def test_valid_new_password_replaces_old_password_and_old_password_is_rejected(
    organizations: OrganizationsPage, base_url: str
):
    env = require_env("BMQC_OLD_PASSWORD")
    old_password = env["BMQC_OLD_PASSWORD"]
    new_password = "NewPass@123"
    page = organizations.page
    bmqc_email = "sahil_bmqc@gmail.com"

    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    organizations.fill_field("New password", new_password, dialog)
    organizations.click_button("Save changes", dialog)
    expect(dialog).to_be_hidden()
    assert sign_out(page), "Sign out control not found"

    try:
        login_with_credentials(page, base_url, bmqc_email, new_password, expect_dashboard=False)
        assert_login_success(page)
        sign_out(page)

        rejected = attempt_login(page, base_url, bmqc_email, old_password, expect_dashboard=False)
        assert not rejected.ok, "The old password was still accepted after the password change"
    finally:
        # Always restore the seeded password so later runs stay repeatable.
        sign_out(page)
        login_super_admin(page, base_url)
        restore_orgs = OrganizationsPage(page, base_url)
        restore_orgs.goto()
        restore = restore_orgs.open_edit("BMQC")
        ensure_logo(restore_orgs, restore)
        restore_orgs.fill_field("New password", old_password, restore)
        restore_orgs.click_button("Save changes", restore)
        expect(restore).to_be_hidden()


def test_weak_new_password_is_rejected(organizations: OrganizationsPage):
    dialog = organizations.open_edit("BMQC")
    ensure_logo(organizations, dialog)
    organizations.fill_field("New password", "abc123", dialog)
    organizations.click_button("Save changes", dialog)
    organizations.assert_inline_error("New password", dialog)
    expect(dialog).to_be_visible()


def test_removing_logo_shows_letter_avatar_and_restores_logo(organizations: OrganizationsPage):
    row = organizations.assert_row_visible("Test Ord")
    logo = row.locator("img").first
    expect(logo).to_be_visible()
    original_logo = logo.screenshot()

    dialog = organizations.open_edit("Test Ord")
    remove = dialog.get_by_role("button", name=re.compile(r"^\s*remove", re.I))
    if remove.count() == 0:
        pytest.skip("The Edit dialog has no Remove-logo button (the app treats the logo as required).")
    remove.first.click()
    organizations.click_button("Save changes", dialog)
    expect(dialog).to_be_hidden()
    updated = organizations.assert_row_visible("Test Ord")
    try:
        expect(updated.get_by_text("T", exact=True)).to_be_visible()
    finally:
        restore = organizations.open_edit("Test Ord")
        organizations.upload_logo("restored_logo.png", original_logo, "image/png", restore)
        organizations.click_button("Save changes", restore)
        expect(restore).to_be_hidden()


def test_cancel_edit_discards_changes(organizations: OrganizationsPage):
    dialog = organizations.open_edit("BMQC")
    organizations.fill_field("Organization name", "Discarded Name", dialog)
    organizations.click_button("Cancel", dialog)
    expect(dialog).to_be_hidden()
    organizations.assert_row_visible("BMQC")
    expect(organizations.data_rows().filter(has_text="Discarded Name")).to_have_count(0)


# ==========================================================================
# DELETE (non-destructive ones; the real delete is the last test in the file)
# ==========================================================================
def test_delete_confirmation_dialog_content(organizations: OrganizationsPage):
    dialog = organizations.open_delete("Asian Quality Services")
    expect(dialog).to_contain_text("Delete Asian Quality Services? This cannot be undone.")
    expect(dialog.get_by_role("button", name="Cancel", exact=True)).to_be_visible()
    expect(dialog.get_by_role("button", name="Delete", exact=True)).to_be_visible()
    organizations.click_button("Cancel", dialog)


def test_cancel_delete_keeps_organization(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    dialog = organizations.open_delete("Asian Quality Services")
    organizations.click_button("Cancel", dialog)
    expect(dialog).to_be_hidden()
    organizations.assert_row_visible("Asian Quality Services")
    organizations.assert_total(base)


# ==========================================================================
# STATUS
# ==========================================================================
def test_status_toggle_to_inactive_persists_after_refresh(organizations: OrganizationsPage):
    organizations.assert_row_visible("BMQC")
    switch = organizations.status_toggle(organizations.row("BMQC"))
    if not switch.is_checked():  # recover from an earlier interrupted run
        switch.click(force=True)
    expect(switch).to_be_checked()
    expect(organizations.status_text("BMQC")).to_have_text(ACTIVE_RE)
    toggle_status(organizations, "BMQC")
    try:
        expect(switch).not_to_be_checked()
        expect(organizations.status_text("BMQC")).to_have_text(DISABLED_RE)
        organizations.page.reload(wait_until="domcontentloaded")
        organizations.wait_for_list_ready()
        expect(switch).not_to_be_checked()
        expect(organizations.status_text("BMQC")).to_have_text(DISABLED_RE)
    finally:
        # Always put BMQC back to Active, whatever happened above.
        current = organizations.status_toggle(organizations.row("BMQC"))
        if not current.is_checked():
            current.click(force=True)
        expect(current).to_be_checked()


# ==========================================================================
# SEARCH
# ==========================================================================
@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("BMQC", "BMQC"),
        ("bmqc", "BMQC"),
        ("Asian", "Asian Quality Services"),
        ("aqs_india@gmail.com", "Asian Quality Services"),
    ],
)
def test_search_by_name_or_email_filters_list(organizations: OrganizationsPage, term: str, expected: str):
    organizations.search_field().fill(term)
    organizations.assert_row_visible(expected)
    # Wait for the filter to apply: no visible row may lack the search term.
    expect(organizations.org_rows().filter(has_not_text=term)).to_have_count(0, timeout=15_000)


def test_search_with_no_match_shows_empty_list_and_clear_restores_rows(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    search = organizations.search_field()
    search.fill("zzzzz")
    expect(organizations.org_rows()).to_have_count(0)
    search.fill("")
    expect(organizations.org_rows()).to_have_count(base, timeout=15_000)


# ==========================================================================
# PAGINATION
# ==========================================================================
def test_pagination_with_more_than_20_organizations(organizations: OrganizationsPage):
    total = organizations.total_from_footer()
    if total > 21:
        pytest.fail(f"Expected at most 21 organizations; found {total}. Reset the test dataset.")

    index = 1
    while total < 21:
        data = dict(BASELINE_ORG)
        data.update({
            "Organization name": f"PW Pagination {index:03d}",
            "Email": f"pw.pagination{index:03d}@example.com",
            "Mobile number": f"98765{index:05d}",
        })
        organizations.create_organization(data)
        total = organizations.total_from_footer()
        index += 1

    organizations.set_rows_per_page("20")
    organizations.button("Next").click()
    expect(organizations.page.get_by_text(re.compile(r"Page 2 of 2"))).to_be_visible()
    expect(organizations.data_rows()).to_have_count(1)
    expect(organizations.button("Previous")).to_be_enabled()


# ==========================================================================
# DASHBOARD SYNC
# ==========================================================================
def test_dashboard_organizations_card_matches_list_total(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", base)
    panel = organizations.recent_organizations_panel()
    dates = [
        datetime.strptime(re.sub(r"\s+", " ", value), "%b %d, %Y")
        for value in re.findall(r"[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4}", panel.inner_text())
    ]
    if len(dates) > 1:
        assert dates == sorted(dates, reverse=True), "Recent organizations are not ordered newest first"


def test_creating_organization_increments_dashboard_count(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", base)
    organizations.goto()
    organizations.create_organization(dict(BASELINE_ORG))
    organizations.assert_row_visible("QA Org One")
    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", base + 1)
    panel = organizations.recent_organizations_panel()
    expect(panel.get_by_text("QA Org One", exact=True).first).to_be_visible()
    text = panel.inner_text()
    assert text.index("QA Org One") < text.index("BMQC"), "QA Org One is not first in Recent organizations"


def _rows_for_organization(page: Page, organization_name: str):
    """Rows on a Clients/Inspectors page that belong to the organization.

    Each row shows its parent organization, so count the rows containing the
    name instead of depending on an undocumented filter control.
    """
    rows_per_page = page.get_by_label("Rows per page")
    if rows_per_page.count():
        rows_per_page.first.select_option("100")
    return page.locator("table tbody tr").filter(has=page.locator("td + td")).filter(has_text=organization_name)


def test_client_and_inspector_counts_match_child_pages(organizations: OrganizationsPage):
    row = organizations.assert_row_visible("BMQC")
    expected_clients = organizations.cell(row, "clients").inner_text().strip()
    expected_inspectors = organizations.cell(row, "inspectors").inner_text().strip()

    organizations.click_sidebar("Clients")
    expect(organizations.page.get_by_role("heading", name="Clients").first).to_be_visible()
    expect(_rows_for_organization(organizations.page, "BMQC")).to_have_count(int(expected_clients))

    organizations.click_sidebar("Inspectors")
    expect(organizations.page.get_by_role("heading", name="Inspectors").first).to_be_visible()
    expect(_rows_for_organization(organizations.page, "BMQC")).to_have_count(int(expected_inspectors))


# ==========================================================================
# ACCESS CONTROL
# ==========================================================================
SEEDED_ORGS = ("BMQC", "Asian Quality Services", "Vision Asiano India", "Test Ord")


def test_unauthenticated_user_is_redirected_to_login(browser: Browser, base_url: str):
    context = browser.new_context()
    page = context.new_page()
    try:
        page.goto(f"{base_url.rstrip('/')}/organizations", wait_until="domcontentloaded")
        page.wait_for_timeout(2_000)
        exposed = [n for n in SEEDED_ORGS if page.get_by_text(n, exact=True).count() > 0]
        assert not exposed, f"Unauthenticated user can see organization data: {exposed}"
        redirected = bool(re.search(r"/login(?:/|$|\?)", page.url, re.I))
        login_form = page.locator('input[type="password"]').count() > 0
        assert redirected or login_form, f"Expected a redirect to login; URL is {page.url!r}"
    finally:
        context.close()


def test_organization_level_user_cannot_open_organizations_page(browser: Browser, base_url: str):
    env = require_env("ORG_USER_EMAIL", "ORG_USER_PASSWORD")
    context = browser.new_context()
    page = context.new_page()
    try:
        login_with_credentials(page, base_url, env["ORG_USER_EMAIL"], env["ORG_USER_PASSWORD"], expect_dashboard=False)
        page.goto(f"{base_url.rstrip('/')}/organizations", wait_until="domcontentloaded")
        page.wait_for_timeout(2_000)
        for name in SEEDED_ORGS:
            expect(page.get_by_text(name, exact=True)).to_have_count(0)
    finally:
        sign_out(page)
        context.close()


# ==========================================================================
# Final irreversible scenario - keep it LAST.
# ==========================================================================
@pytest.mark.destructive
def test_confirming_delete_removes_organization_and_updates_dashboard(organizations: OrganizationsPage):
    base = organizations.total_from_footer()
    row = organizations.assert_row_visible("Asian Quality Services")
    expect(organizations.cell(row, "clients")).to_have_text("0")

    dialog = organizations.open_delete("Asian Quality Services")
    organizations.click_button("Delete", dialog)
    expect(dialog).to_be_hidden()
    expect(organizations.data_rows().filter(has_text="Asian Quality Services")).to_have_count(0)
    organizations.assert_total(base - 1)

    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", base - 1)
    panel = organizations.recent_organizations_panel()
    expect(panel.get_by_text("Asian Quality Services", exact=True)).to_have_count(0)
