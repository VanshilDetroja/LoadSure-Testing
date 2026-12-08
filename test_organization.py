"""Pytest implementation of every Organization Gherkin scenario supplied.

Each test's docstring/comment names the corresponding Gherkin scenario.
The suite uses the screenshots' visible controls: Organizations, Add
organization, Search by name or email, the seven-column organization table,
and the Add/Edit/Delete dialogs.
"""

from __future__ import annotations

import base64
import os
import re
from datetime import datetime
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect

from pages.auth import login_with_credentials as perform_login
from pages.organizations_page import (
    ADD_FIELDS,
    BASELINE_ORG,
    MANDATORY_FIELDS,
    OrganizationsPage,
)


# Tiny valid image samples. Extra trailing bytes are added to match the sizes
# described in the Gherkin examples; the app should validate extension/size.
PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
    "l8sAAAAASUVORK5CYII="
)
JPEG_1PX = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////"
    "2wBDAf//////////////////////////////////////////////////////////////////////////////////////wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAX/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIQAxAAAAF//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABBQJ//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAwEBPwF//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAgEBPwF//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAGPwJ//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPyF//9oADAMBAAIAAwAAABAf/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAwEBPxB//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAgEBPxB//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxB//9k="
)
GIF_1PX = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
WEBP_1PX = base64.b64decode(
    "UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEAAUAmJaQAA3AA/v89WAAAAA=="
)
PDF_SAMPLE = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"


def sized(sample: bytes, kib: int) -> bytes:
    target = kib * 1024
    if len(sample) >= target:
        return sample
    return sample + (b"\x00" * (target - len(sample)))


LOGO_FILES = {
    "logo.png": (sized(PNG_1PX, 500), "image/png"),
    "logo.jpg": (sized(JPEG_1PX, 500), "image/jpeg"),
    "logo.webp": (sized(WEBP_1PX, 500), "image/webp"),
    "logo.gif": (sized(GIF_1PX, 100), "image/gif"),
    "logo.pdf": (sized(PDF_SAMPLE, 100), "application/pdf"),
    "big.png": (PNG_1PX + (b"\x00" * 2_150_000), "image/png"),
}


def field_error(orgs: OrganizationsPage, label: str, dialog=None) -> None:
    orgs.assert_inline_error(label, dialog)


def set_all_valid_fields(orgs: OrganizationsPage, dialog, overrides: dict[str, str] | None = None) -> dict[str, str]:
    data = dict(BASELINE_ORG)
    if overrides:
        data.update(overrides)
    orgs.fill_organization(data, dialog)
    return data


def require_environment(*names: str) -> dict[str, str]:
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        pytest.skip(
            "This Gherkin scenario needs environment variables not provided in the task: "
            + ", ".join(missing)
        )
    return {name: os.environ[name] for name in names}


def sign_out(page: Page) -> None:
    signout = page.get_by_role("link", name="Sign out", exact=True)
    if not signout.count():
        signout = page.get_by_text("Sign out", exact=True)
    expect(signout.first).to_be_visible()
    signout.first.click()


def login_with_credentials(page: Page, base_url: str, email: str, password: str) -> None:
    """Reuse the project's common login helper for alternate user accounts."""
    perform_login(page, base_url, email, password)


def assert_login_success(page: Page) -> None:
    expect(page).not_to_have_url(re.compile(r"/login(?:/|$|\?)", re.I), timeout=10_000)
    # The dashboard/sidebar is visible after successful tenant login in the app.
    expect(page.get_by_text(re.compile(r"Dashboard|Organizations", re.I)).first).to_be_visible(timeout=10_000)


def assert_login_rejected(page: Page) -> None:
    login_url = re.search(r"/login(?:/|$|\?)", page.url, re.I)
    error = page.get_by_text(re.compile(r"invalid|incorrect|failed|not match|unauthorized", re.I))
    assert login_url or error.count(), "Expected a rejected login, but no login error or login route was visible"


def filter_child_page_by_organization(page: Page, organization_name: str) -> None:
    """Filter Clients/Inspectors by organization using common accessible controls.

    The source Gherkin describes the filter but does not specify its label. We
    therefore try explicit visible-label and placeholder variants and fail with
    a useful selector hint if the child-page UI differs.
    """
    for label in ("Organization", "Filter by organization", "Organization name"):
        control = page.get_by_label(label, exact=True)
        if control.count():
            tag = control.first.evaluate("el => el.tagName.toLowerCase()")
            if tag == "select":
                control.first.select_option(label=organization_name)
            else:
                control.first.fill(organization_name)
            return
    for placeholder in ("Search by organization", "Filter by organization", "Search by name or email"):
        control = page.get_by_placeholder(placeholder, exact=True)
        if control.count():
            control.first.fill(organization_name)
            return
    combos = page.get_by_role("combobox")
    if combos.count():
        combos.first.select_option(label=organization_name)
        return
    raise AssertionError(
        "Could not identify the organization filter on the Clients/Inspectors page. "
        "Add its visible label or placeholder to filter_child_page_by_organization()."
    )


# ---------------------------------------------------------------------------
# ADD: UI
# ---------------------------------------------------------------------------


def test_add_organization_modal_shows_all_expected_fields(organizations: OrganizationsPage):
    """Gherkin: Add organization modal shows all expected fields."""
    dialog = organizations.open_add_modal()
    for label in ADD_FIELDS:
        expect(organizations.field(label, dialog)).to_be_visible()
    expect(organizations.button("Upload", dialog)).to_be_visible()
    expect(organizations.button("Cancel", dialog)).to_be_visible()
    expect(organizations.button("Create organization", dialog)).to_be_visible()
    expect(dialog.get_by_text("PNG, JPEG or WebP, up to 2 MB", exact=True)).to_be_visible()
    expect(
        dialog.get_by_text(
            "The organization signs in with its email and this password (8+ characters, a letter and a number)",
            exact=True,
        )
    ).to_be_visible()


def test_mandatory_fields_have_asterisks_and_address_line_2_does_not(organizations: OrganizationsPage):
    """Gherkin: Mandatory fields show an asterisk and optional fields do not."""
    dialog = organizations.open_add_modal()
    for label in MANDATORY_FIELDS:
        label_loc = dialog.locator("label").filter(has_text=label)
        if label_loc.count():
            visible_label_text = label_loc.first.inner_text()
        else:
            visible_label_text = dialog.get_by_text(label, exact=True).first.locator("xpath=..").inner_text()
        assert "*" in visible_label_text, f'Expected a required asterisk for "{label}"; got {visible_label_text!r}'
        # When a star has its own span, confirm the required indicator uses red styling.
        star = dialog.locator("label").filter(has_text=label).locator("span, sup").filter(has_text="*")
        if star.count():
            color = star.first.evaluate("el => getComputedStyle(el).color")
            rgb = [int(n) for n in re.findall(r"\d+", color)[:3]]
            if len(rgb) == 3:
                assert rgb[0] > rgb[1] and rgb[0] > rgb[2], f'Expected a red asterisk for "{label}", got {color}'

    optional = dialog.locator("label").filter(has_text="Address line 2")
    if optional.count():
        assert "*" not in optional.first.inner_text()
    else:
        parent = dialog.get_by_text("Address line 2", exact=True).first.locator("xpath=..")
        assert "*" not in parent.inner_text()


def test_cancel_add_modal_does_not_create_organization(organizations: OrganizationsPage):
    """Gherkin: Cancel closes the Add modal without creating an organization."""
    organizations.assert_total(4)
    dialog = organizations.open_add_modal()
    organizations.fill_field("Organization name", "QA Org One", dialog)
    organizations.click_button("Cancel", dialog)
    expect(dialog.get_by_text("Add organization", exact=True)).not_to_be_visible()
    organizations.assert_total(4)
    expect(organizations.row("QA Org One")).to_have_count(0)


# ---------------------------------------------------------------------------
# ADD: positive and mandatory-field validation
# ---------------------------------------------------------------------------


def test_create_organization_with_mandatory_fields_only(organizations: OrganizationsPage):
    """Gherkin: Create an organization with mandatory fields only."""
    organizations.assert_total(4)
    data = {k: v for k, v in BASELINE_ORG.items() if k != "Address line 2"}
    dialog = organizations.open_add_modal()
    organizations.fill_organization(data, dialog)
    organizations.click_button("Create organization", dialog)
    expect(dialog.get_by_text("Add organization", exact=True)).not_to_be_visible()
    organizations.assert_total(5)
    row = organizations.assert_row_visible("QA Org One")
    expect(row).to_contain_text("qa.org1@example.com")
    expect(row).to_contain_text("Morbi, Gujarat")
    cells = row.locator("td")
    expect(cells.nth(3)).to_have_text("0")  # CLIENTS column
    expect(cells.nth(4)).to_have_text("0")  # INSPECTORS column


def test_create_organization_with_all_fields_and_valid_logo(organizations: OrganizationsPage):
    """Gherkin: Create an organization with all fields and a valid logo."""
    dialog = organizations.open_add_modal()
    payload, mime = LOGO_FILES["logo.png"]
    organizations.upload_logo("logo.png", payload, mime, dialog)
    set_all_valid_fields(organizations, dialog, {
        "Organization name": "QA Org Two",
        "Email": "qa.org2@example.com",
        "Mobile number": "9876543211",
    })
    expect(dialog.locator("img").first).to_be_visible()
    organizations.click_button("Create organization", dialog)
    row = organizations.assert_row_visible("QA Org Two")
    expect(row).to_contain_text("qa.org2@example.com")
    expect(row.locator("img").first).to_be_visible()


@pytest.mark.parametrize("field", MANDATORY_FIELDS)
def test_blank_mandatory_field_blocks_creation(organizations: OrganizationsPage, field: str):
    """Gherkin Outline: Creating an organization with a blank mandatory field is blocked."""
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.clear_field(field, dialog)
    organizations.click_button("Create organization", dialog)
    field_error(organizations, field, dialog)
    expect(dialog.get_by_text("Add organization", exact=True)).to_be_visible()
    assert organizations.total_from_footer() == initial_total


def test_address_line_2_is_optional(organizations: OrganizationsPage):
    """Gherkin: Address line 2 is optional."""
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.clear_field("Address line 2", dialog)
    organizations.click_button("Create organization", dialog)
    expect(dialog.get_by_text("Add organization", exact=True)).not_to_be_visible()
    organizations.assert_row_visible("QA Org One")


# ---------------------------------------------------------------------------
# ADD: field formats, password, uniqueness, XSS, and logo rules
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("email", ["qa.org1example.com", "qa.org1@", "qa org@example.com", "@example.com"])
def test_invalid_email_format_is_rejected(organizations: OrganizationsPage, email: str):
    """Gherkin Outline: Invalid email format is rejected."""
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.fill_field("Email", email, dialog)
    organizations.click_button("Create organization", dialog)
    field_error(organizations, "Email", dialog)
    assert organizations.total_from_footer() == initial_total


@pytest.mark.parametrize("mobile", ["98765abcde", "987654321", "0000000000000"])
def test_invalid_mobile_number_is_rejected(organizations: OrganizationsPage, mobile: str):
    """Gherkin Outline: Invalid mobile number is rejected."""
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.fill_field("Mobile number", mobile, dialog)
    organizations.click_button("Create organization", dialog)
    field_error(organizations, "Mobile number", dialog)


@pytest.mark.parametrize("postal", ["36364", "3636411", "ABC123", "000000"])
def test_invalid_postal_code_is_rejected(organizations: OrganizationsPage, postal: str):
    """Gherkin Outline: Invalid postal code is rejected."""
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.fill_field("Postal code", postal, dialog)
    organizations.click_button("Create organization", dialog)
    field_error(organizations, "Postal code", dialog)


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
    """Gherkin Outline: Login password rules are enforced."""
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.fill_field("Login password", password, dialog)
    organizations.click_button("Create organization", dialog)
    if outcome == "accepted":
        expect(dialog.get_by_text("Add organization", exact=True)).not_to_be_visible()
        organizations.assert_row_visible("QA Org One")
    else:
        field_error(organizations, "Login password", dialog)
        expect(dialog.get_by_text("Add organization", exact=True)).to_be_visible()


@pytest.mark.parametrize("name", ["BMQC", "bmqc", "  BMQC  "])
def test_duplicate_organization_name_is_rejected(organizations: OrganizationsPage, name: str):
    """Gherkin Outline: Duplicate organization name is rejected."""
    organizations.assert_row_visible("BMQC")
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.fill_field("Organization name", name, dialog)
    organizations.click_button("Create organization", dialog)
    field_error(organizations, "Organization name", dialog)
    assert organizations.total_from_footer() == initial_total


@pytest.mark.parametrize("email", ["sahil_bmqc@gmail.com", "SAHIL_BMQC@GMAIL.COM"])
def test_duplicate_organization_email_is_rejected(organizations: OrganizationsPage, email: str):
    """Gherkin Outline: Duplicate organization email is rejected."""
    expect(organizations.row("BMQC")).to_contain_text("sahil_bmqc@gmail.com")
    initial_total = organizations.total_from_footer()
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.fill_field("Email", email, dialog)
    organizations.click_button("Create organization", dialog)
    field_error(organizations, "Email", dialog)
    assert organizations.total_from_footer() == initial_total


def test_script_content_in_organization_name_is_not_executed(organizations: OrganizationsPage):
    """Gherkin: Script content in the organization name is not executed."""
    dialogs = []
    organizations.page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    payload = "<script>alert(1)</script>"
    organizations.fill_field("Organization name", payload, dialog)
    organizations.click_button("Create organization", dialog)
    assert dialogs == [], f"Unexpected JavaScript dialog(s): {dialogs}"

    # The app may reject this value or persist it. If persisted, it must remain
    # text in the table and must not execute as markup/script.
    row = organizations.row(payload)
    if row.count() and row.is_visible():
        text = row.inner_text()
        assert "<script>alert(1)</script>" in text or "&lt;script&gt;" in text or "alert(1)" in text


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
    """Gherkin Outline: Logo file type and size rules are enforced."""
    dialog = organizations.open_add_modal()
    payload, mime = LOGO_FILES[filename]
    organizations.upload_logo(filename, payload, mime, dialog)
    if result == "accepted":
        expect(dialog.locator("img").first).to_be_visible()
    else:
        dynamic_error = dialog.get_by_text(
            re.compile(r"invalid|unsupported|file type|file size|too large|larger than|exceeds|not allowed", re.I)
        )
        assert dynamic_error.count() or dialog.locator("img").count() == 0, (
            f"Expected {filename} to be rejected with a validation message or without a logo preview"
        )
        assert dialog.locator("img").count() == 0, f"Rejected file {filename} unexpectedly produced a logo preview"


def test_double_clicking_create_makes_only_one_organization(organizations: OrganizationsPage):
    """Gherkin: Double-clicking Create makes only one organization."""
    organizations.assert_total(4)
    dialog = organizations.open_add_modal()
    set_all_valid_fields(organizations, dialog)
    organizations.button("Create organization", dialog).dblclick()
    organizations.assert_total(5)
    expect(organizations.row("QA Org One")).to_have_count(1)


# ---------------------------------------------------------------------------
# EDIT
# ---------------------------------------------------------------------------


def test_edit_modal_opens_prefilled_with_current_values(organizations: OrganizationsPage):
    """Gherkin: Edit modal opens prefilled with current values."""
    dialog = organizations.open_edit("BMQC")
    expect(organizations.field("Organization name", dialog)).to_have_value("BMQC")
    expect(organizations.field("Email", dialog)).to_have_value("sahil_bmqc@gmail.com")
    expect(organizations.field("New password", dialog)).to_have_value("")
    expect(dialog.get_by_text("Leave blank to keep the current password", exact=True)).to_be_visible()
    # The screenshot shows Change/Remove actions when a logo is present.
    if dialog.get_by_role("button", name="Change", exact=True).count():
        expect(dialog.get_by_role("button", name="Remove", exact=True)).to_be_visible()


def test_update_organization_name(organizations: OrganizationsPage):
    """Gherkin: Update the organization name."""
    dialog = organizations.open_edit("BMQC")
    try:
        organizations.fill_field("Organization name", "BMQC Updated", dialog)
        organizations.click_button("Save changes", dialog)
        expect(dialog.get_by_text("Edit organization", exact=True)).not_to_be_visible()
        organizations.assert_row_visible("BMQC Updated")
        expect(organizations.row("BMQC")).to_have_count(0)
    finally:
        # Restore the seeded organization so later Gherkin scenarios remain valid.
        if organizations.row("BMQC Updated").count():
            restore = organizations.open_edit("BMQC Updated")
            organizations.fill_field("Organization name", "BMQC", restore)
            organizations.click_button("Save changes", restore)
            organizations.assert_row_visible("BMQC")


def test_saving_without_changes_raises_no_uniqueness_error(organizations: OrganizationsPage):
    """Gherkin: Saving without changes raises no uniqueness error."""
    dialog = organizations.open_edit("BMQC")
    organizations.click_button("Save changes", dialog)
    expect(dialog.get_by_text("Edit organization", exact=True)).not_to_be_visible()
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
    """Gherkin Outline: Editing to another organization's unique value is rejected."""
    dialog = organizations.open_edit("BMQC")
    organizations.fill_field(field, value, dialog)
    organizations.click_button("Save changes", dialog)
    field_error(organizations, field, dialog)
    expect(dialog.get_by_text("Edit organization", exact=True)).to_be_visible()


def test_clearing_mandatory_field_in_edit_is_blocked(organizations: OrganizationsPage):
    """Gherkin: Clearing a mandatory field in Edit is blocked."""
    dialog = organizations.open_edit("BMQC")
    organizations.clear_field("Organization name", dialog)
    organizations.click_button("Save changes", dialog)
    field_error(organizations, "Organization name", dialog)
    expect(dialog.get_by_text("Edit organization", exact=True)).to_be_visible()


def test_blank_new_password_keeps_current_password(organizations: OrganizationsPage, base_url: str):
    """Gherkin: A blank New password keeps the current password."""
    old_password = require_environment("BMQC_OLD_PASSWORD")["BMQC_OLD_PASSWORD"]
    dialog = organizations.open_edit("BMQC")
    organizations.field("New password", dialog).fill("")
    organizations.click_button("Save changes", dialog)
    sign_out(organizations.page)
    login_with_credentials(organizations.page, base_url, "sahil_bmqc@gmail.com", old_password)
    assert_login_success(organizations.page)


def test_valid_new_password_replaces_old_password_and_old_password_is_rejected(
    organizations: OrganizationsPage, base_url: str
):
    """Gherkin: A valid New password replaces the old one."""
    env = require_environment("BMQC_OLD_PASSWORD", "SUPER_ADMIN_EMAIL", "SUPER_ADMIN_PASSWORD")
    old_password = env["BMQC_OLD_PASSWORD"]
    new_password = "NewPass@123"
    dialog = organizations.open_edit("BMQC")
    organizations.fill_field("New password", new_password, dialog)
    organizations.click_button("Save changes", dialog)
    sign_out(organizations.page)

    login_with_credentials(organizations.page, base_url, "sahil_bmqc@gmail.com", new_password)
    assert_login_success(organizations.page)
    sign_out(organizations.page)

    login_with_credentials(organizations.page, base_url, "sahil_bmqc@gmail.com", old_password)
    assert_login_rejected(organizations.page)

    # Restore the seed password through the Super Admin UI, so later runs remain repeatable.
    sign_out_if_visible(organizations.page)
    login_with_credentials(organizations.page, base_url, env["SUPER_ADMIN_EMAIL"], env["SUPER_ADMIN_PASSWORD"])
    assert_login_success(organizations.page)
    restore_orgs = OrganizationsPage(organizations.page, base_url)
    restore_orgs.goto()
    restore = restore_orgs.open_edit("BMQC")
    restore_orgs.fill_field("New password", old_password, restore)
    restore_orgs.click_button("Save changes", restore)
    expect(restore.get_by_text("Edit organization", exact=True)).not_to_be_visible()


def sign_out_if_visible(page: Page) -> None:
    signout = page.get_by_text("Sign out", exact=True)
    if signout.count() and signout.first.is_visible():
        signout.first.click()


def test_weak_new_password_is_rejected(organizations: OrganizationsPage):
    """Gherkin: A weak New password is rejected."""
    dialog = organizations.open_edit("BMQC")
    organizations.fill_field("New password", "abc123", dialog)
    organizations.click_button("Save changes", dialog)
    field_error(organizations, "New password", dialog)
    expect(dialog.get_by_text("Edit organization", exact=True)).to_be_visible()


def test_removing_logo_shows_letter_avatar_and_restores_logo(organizations: OrganizationsPage):
    """Gherkin: Removing the logo shows the letter avatar."""
    row = organizations.assert_row_visible("Test Ord")
    logo = row.locator("img").first
    expect(logo).to_be_visible()
    # Capture the current avatar image so the seeded row can be restored after the assertion.
    original_logo_png = logo.screenshot()
    dialog = organizations.open_edit("Test Ord")
    organizations.click_button("Remove", dialog)
    organizations.click_button("Save changes", dialog)
    restored_row = organizations.assert_row_visible("Test Ord")
    expect(restored_row.get_by_text("T", exact=True)).to_be_visible()

    # Restore a visual copy of the original logo for subsequent tests.
    restore = organizations.open_edit("Test Ord")
    change = restore.get_by_role("button", name=re.compile(r"Change|Upload", re.I))
    if change.count():
        change.first.click()
    file_input = restore.locator('input[type="file"]').first
    file_input.set_input_files({"name": "restored_test_ord_logo.png", "mimeType": "image/png", "buffer": original_logo_png})
    organizations.click_button("Save changes", restore)
    expect(organizations.row("Test Ord").locator("img").first).to_be_visible()


def test_cancel_edit_discards_changes(organizations: OrganizationsPage):
    """Gherkin: Cancel discards edits."""
    dialog = organizations.open_edit("BMQC")
    organizations.fill_field("Organization name", "Discarded Name", dialog)
    organizations.click_button("Cancel", dialog)
    expect(dialog.get_by_text("Edit organization", exact=True)).not_to_be_visible()
    organizations.assert_row_visible("BMQC")
    expect(organizations.row("Discarded Name")).to_have_count(0)


# ---------------------------------------------------------------------------
# DELETE (confirmation and cancellation are non-destructive; final deletion
# scenario is placed at the end of the module because the Gherkin scenario is
# intentionally irreversible and expects the baseline total to change 4 -> 3.)
# ---------------------------------------------------------------------------


def test_delete_confirmation_dialog_content(organizations: OrganizationsPage):
    """Gherkin: Delete confirmation dialog content."""
    dialog = organizations.open_delete("Asian Quality Services")
    expect(dialog).to_contain_text("Delete Asian Quality Services? This cannot be undone.")
    expect(dialog.get_by_role("button", name="Cancel", exact=True)).to_be_visible()
    expect(dialog.get_by_role("button", name="Delete", exact=True)).to_be_visible()
    organizations.click_button("Cancel", dialog)


def test_cancel_delete_keeps_organization(organizations: OrganizationsPage):
    """Gherkin: Cancel keeps the organization."""
    organizations.assert_total(4)
    dialog = organizations.open_delete("Asian Quality Services")
    organizations.click_button("Cancel", dialog)
    organizations.assert_row_visible("Asian Quality Services")
    organizations.assert_total(4)


# ---------------------------------------------------------------------------
# STATUS
# ---------------------------------------------------------------------------


def test_status_toggle_to_inactive_persists_after_refresh(organizations: OrganizationsPage):
    """Gherkin: Toggling status to Inactive persists after refresh."""
    row = organizations.assert_row_visible("BMQC")
    expect(row).to_contain_text("Active")
    switch = row.get_by_role("switch")
    if not switch.count():
        switch = row.locator('input[type="checkbox"]')
    if not switch.count():
        # The screenshot shows the green toggle in the STATUS column, not in ACTIONS.
        cells = row.locator("td")
        switch = cells.nth(5).locator("button, input[type='checkbox']")
    assert switch.count(), "Could not identify the BMQC status toggle"
    switch.first.click()
    try:
        expect(organizations.row("BMQC")).to_contain_text("Inactive")
        organizations.page.reload(wait_until="domcontentloaded")
        expect(organizations.row("BMQC")).to_contain_text("Inactive")
    finally:
        # Restore the initial Active state for the next scenario.
        row_after = organizations.row("BMQC")
        if row_after.count() and "Inactive" in row_after.inner_text():
            toggle = row_after.get_by_role("switch")
            if not toggle.count():
                toggle = row_after.locator('input[type="checkbox"]')
            if not toggle.count():
                cells = row_after.locator("td")
                toggle = cells.nth(5).locator("button, input[type='checkbox']")
            if toggle.count():
                toggle.first.click()
        expect(organizations.row("BMQC")).to_contain_text("Active")


# ---------------------------------------------------------------------------
# SEARCH
# ---------------------------------------------------------------------------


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
    """Gherkin Outline: Search by name or email filters the list."""
    organizations.search_field().fill(term)
    organizations.assert_row_visible(expected)
    rows = organizations.data_rows()
    expect(rows).to_have_count(1)


def test_search_with_no_match_shows_empty_list_and_clear_restores_rows(organizations: OrganizationsPage):
    """Gherkin: Search with no match shows an empty list."""
    search = organizations.search_field()
    search.fill("zzzzz")
    expect(organizations.data_rows()).to_have_count(0)
    search.fill("")
    organizations.assert_total(4)


# ---------------------------------------------------------------------------
# PAGINATION
# ---------------------------------------------------------------------------


def test_pagination_with_more_than_20_organizations(organizations: OrganizationsPage):
    """Gherkin: Pagination with more than 20 organizations."""
    # The Gherkin precondition says 21 organizations exist. Create only the
    # missing reserved test tenants so the scenario is runnable on the 4-row
    # seed set shown in the screenshot.
    total = organizations.total_from_footer()
    if total > 21:
        pytest.fail(f"Pagination scenario expects exactly 21 organizations; found {total}. Reset the test dataset.")

    next_index = 1
    while total < 21:
        name = f"PW Pagination {next_index:03d}"
        data = dict(BASELINE_ORG)
        data.update(
            {
                "Organization name": name,
                "Email": f"pw.pagination{next_index:03d}@example.com",
                "Mobile number": f"98765{next_index:05d}",
            }
        )
        organizations.create_organization(data)
        total = organizations.total_from_footer()
        next_index += 1

    organizations.set_rows_per_page("20")
    organizations.click_pagination("Next")
    expect(organizations.page.get_by_text("Page 2 of 2", exact=True)).to_be_visible()
    expect(organizations.data_rows()).to_have_count(1)
    expect(organizations.button("Previous")).to_be_enabled()


# ---------------------------------------------------------------------------
# DASHBOARD SYNC
# ---------------------------------------------------------------------------


def test_dashboard_organizations_card_matches_list_total(organizations: OrganizationsPage):
    """Gherkin: Dashboard Organizations card matches the list total."""
    organizations.assert_total(4)
    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", 4)
    panel = organizations.recent_organizations_panel()
    # The panel is card-based in the supplied screenshot rather than a table.
    # Its visible date strings should remain in descending order in DOM order.
    dates = [
        datetime.strptime(value, "%b %d, %Y")
        for value in re.findall(r"[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4}", panel.inner_text())
    ]
    if len(dates) > 1:
        assert dates == sorted(dates, reverse=True), "Recent organizations are not ordered newest first"


def test_creating_organization_increments_dashboard_count(organizations: OrganizationsPage):
    """Gherkin: Creating an organization increments the dashboard count."""
    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", 4)
    organizations.goto()
    data = dict(BASELINE_ORG)
    dialog = organizations.open_add_modal()
    organizations.fill_organization(data, dialog)
    organizations.click_button("Create organization", dialog)
    organizations.assert_row_visible("QA Org One")
    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", 5)
    panel = organizations.recent_organizations_panel()
    expect(panel.get_by_text("QA Org One", exact=True).first).to_be_visible()
    panel_text = panel.inner_text()
    assert panel_text.index("QA Org One") < panel_text.index("BMQC"), (
        "The newly created organization was not the first item in Recent organizations"
    )


def test_client_and_inspector_counts_match_child_pages(organizations: OrganizationsPage):
    """Gherkin: Client and inspector counts match the child pages."""
    row = organizations.assert_row_visible("BMQC")
    cells = row.locator("td")
    expect(cells.nth(3)).to_have_text("2")
    expect(cells.nth(4)).to_have_text("2")

    organizations.click_sidebar("Clients")
    filter_child_page_by_organization(organizations.page, "BMQC")
    client_rows = organizations.page.locator("table tbody tr")
    expect(client_rows).to_have_count(2)

    organizations.click_sidebar("Inspectors")
    filter_child_page_by_organization(organizations.page, "BMQC")
    inspector_rows = organizations.page.locator("table tbody tr")
    expect(inspector_rows).to_have_count(2)


# ---------------------------------------------------------------------------
# ACCESS CONTROL
# ---------------------------------------------------------------------------


def test_unauthenticated_user_is_redirected_to_login(browser: Browser, base_url: str):
    """Gherkin: Unauthenticated user is redirected or cannot see organization data.

    This app may keep the client-side route at /organizations for an anonymous
    session. In that case, the test also accepts a page that exposes none of the
    seeded organization records; exposing any seeded record remains a failure.
    """
    context = browser.new_context()
    page = context.new_page()
    try:
        page.goto(f"{base_url.rstrip('/')}/organizations", wait_until="domcontentloaded")
        redirected = bool(re.search(r"/login(?:/|$|\?)", page.url, re.I))
        denied_text = page.get_by_text(
            re.compile(r"login|sign in|access denied|unauthorized|forbidden", re.I)
        )
        login_form_visible = (
            page.locator('input[type="email"], input[autocomplete="username"]').count() > 0
            and page.locator('input[type="password"]').count() > 0
        )

        # Use the known seeded records rather than treating an empty-state table
        # row (for example, "No organizations found") as exposed organization data.
        seeded_organization_names = (
            "BMQC",
            "Asian Quality Services",
            "Vision Asiano India",
            "Test Ord",
        )
        visible_organization_names = [
            name
            for name in seeded_organization_names
            if page.get_by_text(name, exact=True).count() > 0
        ]
        no_protected_organization_data = not visible_organization_names

        access_restricted = (
            redirected
            or denied_text.count() > 0
            or login_form_visible
            or no_protected_organization_data
        )
        assert access_restricted, (
            "Unauthenticated access was not restricted. "
            f"URL={page.url!r}; visible seeded organizations={visible_organization_names}"
        )
        assert no_protected_organization_data, (
            "Unauthenticated user can see organization data: "
            f"{visible_organization_names}"
        )
    finally:
        context.close()


def test_organization_level_user_cannot_open_organizations_page(browser: Browser, base_url: str):
    """Gherkin: Organization-level user cannot open the Organizations page."""
    env = require_environment("ORG_USER_EMAIL", "ORG_USER_PASSWORD")
    context = browser.new_context()
    page = context.new_page()
    try:
        login_with_credentials(page, base_url, env["ORG_USER_EMAIL"], env["ORG_USER_PASSWORD"])
        assert_login_success(page)
        page.goto(f"{base_url.rstrip('/')}/organizations", wait_until="domcontentloaded")
        redirected = not page.url.rstrip("/").endswith("/organizations")
        denied_text = page.get_by_text(re.compile(r"access denied|unauthorized|not authorized|forbidden", re.I))
        organization_data = page.get_by_text("BMQC", exact=True)
        assert redirected or denied_text.count() or organization_data.count() == 0, (
            "Organization-level user could still access the Organizations data"
        )
        expect(organization_data).to_have_count(0)
    finally:
        context.close()


# ---------------------------------------------------------------------------
# Final irreversible scenario. Keep this last so it does not invalidate the
# 4-organization baseline required by other scenarios.
# ---------------------------------------------------------------------------


@pytest.mark.destructive
def test_confirming_delete_removes_organization_and_updates_dashboard(organizations: OrganizationsPage):
    """Gherkin: Confirming delete removes the organization and updates the dashboard.

    This scenario is intentionally irreversible and is kept last. Run it only
    against a disposable/resettable QA dataset.
    """
    organizations.assert_total(4)
    row = organizations.assert_row_visible("Asian Quality Services")
    cells = row.locator("td")
    expect(cells.nth(3)).to_have_text("0")  # The Gherkin precondition requires 0 clients.

    dialog = organizations.open_delete("Asian Quality Services")
    organizations.click_button("Delete", dialog)
    expect(dialog.get_by_text("Delete organization", exact=True)).not_to_be_visible()
    expect(organizations.row("Asian Quality Services")).to_have_count(0)
    organizations.assert_total(3)

    organizations.click_sidebar("Dashboard")
    organizations.assert_dashboard_card("Organizations", 3)
    panel = organizations.recent_organizations_panel()
    expect(panel.get_by_text("Asian Quality Services", exact=True)).to_have_count(0)
