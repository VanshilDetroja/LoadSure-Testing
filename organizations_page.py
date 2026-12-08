"""Page object for LoadSure's Super Admin > Organizations page.

Locators are intentionally based on visible labels, accessible roles, and the
form/table layout shown in the supplied screenshots. A small number of
fallbacks are included for icon-only buttons and custom modal markup.
"""

from __future__ import annotations

import re
from typing import Iterable

from playwright.sync_api import Locator, Page, expect


ADD_FIELDS = (
    "Organization name",
    "Email",
    "Mobile number",
    "Postal code",
    "Address line 1",
    "Address line 2",
    "City",
    "State",
    "Login password",
)

MANDATORY_FIELDS = (
    "Organization name",
    "Email",
    "Mobile number",
    "Postal code",
    "Address line 1",
    "City",
    "State",
    "Login password",
)

BASELINE_ORG = {
    "Organization name": "QA Org One",
    "Email": "qa.org1@example.com",
    "Mobile number": "9876543210",
    "Postal code": "363641",
    "Address line 1": "12 Industrial Area",
    "Address line 2": "Near Ceramic Zone",
    "City": "Morbi",
    "State": "Gujarat",
    "Login password": "Test@1234",
}


class OrganizationsPage:
    def __init__(self, page: Page, base_url: str):
        self.page = page
        self.base_url = base_url.rstrip("/")

    # ---------- Navigation and common locators ----------
    def goto(self) -> None:
        self.page.goto(f"{self.base_url}/organizations", wait_until="domcontentloaded")
        if re.search(r"/login(?:/|$|\?)", self.page.url, re.I):
            raise AssertionError(
                "The application redirected to login. Check SUPER_ADMIN_EMAIL, "
                "SUPER_ADMIN_PASSWORD, and LOGIN_PATH in the project's .env file."
            )
        expect(self.page.get_by_role("heading", name="Organizations")).to_be_visible()

    def button(self, name: str, scope: Locator | Page | None = None) -> Locator:
        root = scope or self.page
        by_role = root.get_by_role("button", name=name, exact=True)
        if by_role.count():
            return by_role.first
        by_text = root.get_by_text(name, exact=True)
        if by_text.count():
            return by_text.first
        raise AssertionError(f'Could not find button or control named "{name}"')

    def click_button(self, name: str, scope: Locator | Page | None = None) -> None:
        self.button(name, scope).click()

    def modal(self, title: str) -> Locator:
        """Find a modal by its visible title, with role and DOM-ancestor fallbacks."""
        role_dialogs = self.page.get_by_role("dialog")
        titled_dialog = role_dialogs.filter(has_text=title)
        if titled_dialog.count():
            return titled_dialog.first

        aria_dialogs = self.page.locator('[aria-modal="true"], [role="alertdialog"]')
        titled_aria_dialog = aria_dialogs.filter(has_text=title)
        if titled_aria_dialog.count():
            return titled_aria_dialog.first

        title_text = self.page.get_by_text(title, exact=True)
        if not title_text.count():
            # A non-matching locator makes expect(...).not_to_be_visible useful
            # after the dialog is dismissed.
            return self.page.locator(f'[data-testid="missing-modal-{re.sub(r"[^a-z0-9]+", "-", title.lower())}"]')

        min_buttons = 2 if title == "Delete organization" else 3
        min_inputs = 1 if title in {"Add organization", "Edit organization"} else 0
        for depth in range(1, 11):
            xpath = "xpath=" + "/".join([".."] * depth)
            ancestor = title_text.first.locator(xpath)
            if ancestor.locator("button").count() >= min_buttons and ancestor.locator("input").count() >= min_inputs:
                return ancestor

        # Last resort: the full-page container still permits text assertions.
        return self.page.locator("body")

    def field(self, label: str, scope: Locator | Page | None = None) -> Locator:
        root = scope or self.page
        by_label = root.get_by_label(label, exact=True)
        if by_label.count():
            return by_label.first

        # The screenshots show labels above their inputs. This handles markup
        # where the visible label is not associated with its input via for/id.
        label_loc = root.locator("label").filter(has_text=re.compile(rf"^{re.escape(label)}\s*\*?$"))
        if label_loc.count():
            candidate = label_loc.first.locator("input, textarea, select")
            if candidate.count():
                return candidate.first
            for selector in ("input", "textarea", "select"):
                candidate = label_loc.first.locator(f"xpath=following::{selector}[1]")
                if candidate.count():
                    return candidate.first

        visible_text = root.get_by_text(label, exact=True)
        if visible_text.count():
            for selector in ("input", "textarea", "select"):
                candidate = visible_text.first.locator(f"xpath=following::{selector}[1]")
                if candidate.count():
                    return candidate.first

        raise AssertionError(f'Could not find the "{label}" field')

    def fill_field(self, label: str, value: str, scope: Locator | Page | None = None) -> None:
        self.field(label, scope).fill(value)

    def clear_field(self, label: str, scope: Locator | Page | None = None) -> None:
        self.field(label, scope).fill("")

    def open_add_modal(self) -> Locator:
        self.click_button("Add organization")
        dialog = self.modal("Add organization")
        expect(dialog.get_by_text("Add organization", exact=True)).to_be_visible()
        return dialog

    def fill_organization(self, data: dict[str, str], scope: Locator | Page | None = None) -> None:
        for label, value in data.items():
            self.fill_field(label, value, scope)

    def create_organization(self, data: dict[str, str]) -> None:
        dialog = self.open_add_modal()
        self.fill_organization(data, dialog)
        self.click_button("Create organization", dialog)
        expect(dialog.get_by_text("Add organization", exact=True)).not_to_be_visible()

    # ---------- Logo upload ----------
    def upload_logo(self, filename: str, payload: bytes, mime_type: str, scope: Locator | Page | None = None) -> None:
        root = scope or self.modal("Add organization")
        upload_button = self.button("Upload", root)
        upload_button.click()
        file_input = root.locator('input[type="file"]').first
        expect(file_input).to_have_count(1)
        file_input.set_input_files({"name": filename, "mimeType": mime_type, "buffer": payload})

    def upload_edit_logo(self, filename: str, payload: bytes, mime_type: str, scope: Locator | Page) -> None:
        change = self.button("Change", scope)
        change.click()
        file_input = scope.locator('input[type="file"]').first
        expect(file_input).to_have_count(1)
        file_input.set_input_files({"name": filename, "mimeType": mime_type, "buffer": payload})

    # ---------- Organization table ----------
    def data_rows(self) -> Locator:
        rows = self.page.locator("table tbody tr")
        if rows.count():
            return rows
        return self.page.get_by_role("row").filter(has=self.page.locator("td"))

    def row(self, organization_name: str) -> Locator:
        rows = self.data_rows().filter(has_text=organization_name)
        return rows.first

    def assert_row_visible(self, organization_name: str) -> Locator:
        row = self.row(organization_name)
        expect(row).to_be_visible()
        return row

    def assert_total(self, total: int) -> None:
        expect(self.page.get_by_text(f"{total} total", exact=True)).to_be_visible()

    def total_from_footer(self) -> int:
        footer = self.page.get_by_text(re.compile(r"\b\d+\s+total\b", re.I)).first
        expect(footer).to_be_visible()
        match = re.search(r"(\d+)\s+total", footer.inner_text(), re.I)
        if not match:
            raise AssertionError("Could not parse the organization total from the table footer")
        return int(match.group(1))

    def row_action(self, organization_name: str, action: str) -> None:
        row = self.assert_row_visible(organization_name)
        # Try accessible names before relying on the screenshot's pencil/trash
        # icon order (Edit first, Delete second).
        names = {
            "edit": ("Edit", "Edit organization", "Edit organization " + organization_name),
            "delete": ("Delete", "Delete organization", "Delete organization " + organization_name),
        }[action]
        cells = row.locator("td")
        actions_cell = cells.last if cells.count() else row
        for accessible_name in names:
            candidate = actions_cell.get_by_role("button", name=re.compile(re.escape(accessible_name), re.I))
            if candidate.count():
                candidate.first.click()
                return
            candidate = actions_cell.get_by_label(accessible_name, exact=True)
            if candidate.count():
                candidate.first.click()
                return
        icon_buttons = actions_cell.locator("button")
        required = 1 if action == "edit" else 2
        if icon_buttons.count() >= required:
            icon_buttons.nth(0 if action == "edit" else 1).click()
            return
        raise AssertionError(f'Could not find the {action} action for organization "{organization_name}"')

    def open_edit(self, organization_name: str) -> Locator:
        self.row_action(organization_name, "edit")
        dialog = self.modal("Edit organization")
        expect(dialog.get_by_text("Edit organization", exact=True)).to_be_visible()
        return dialog

    def open_delete(self, organization_name: str) -> Locator:
        self.row_action(organization_name, "delete")
        dialog = self.modal("Delete organization")
        expect(dialog.get_by_text("Delete organization", exact=True)).to_be_visible()
        return dialog

    def assert_inline_error(self, label: str, scope: Locator | Page | None = None) -> None:
        root = scope or self.page
        field = self.field(label, root)
        # Native HTML validity is a supported browser-side validation outcome.
        invalid_by_native_validation = field.evaluate("el => !el.checkValidity()")
        invalid_by_aria = field.get_attribute("aria-invalid") == "true"
        if invalid_by_native_validation or invalid_by_aria:
            return

        # Custom validation implementations often render an error under the
        # field, in a role=alert, or in an aria-live region.
        local_parent = field.locator("xpath=ancestor::div[1]")
        error_locators = root.locator('[role="alert"], [aria-live], [class*="error"], [class*="invalid"]')
        if error_locators.count() and any(
            (error_locators.nth(i).is_visible() and error_locators.nth(i).inner_text().strip())
            for i in range(error_locators.count())
        ):
            return
        parent_text = local_parent.inner_text().strip() if local_parent.count() else ""
        assert re.search(r"required|invalid|valid|email|number|password|already|exists|unique", parent_text, re.I), (
            f'No inline/native validation error was detected for "{label}". '
            f"Nearby text: {parent_text!r}"
        )

    def is_dialog_open(self, title: str) -> bool:
        if self.page.get_by_role("dialog").filter(has_text=title).count():
            return self.page.get_by_role("dialog").filter(has_text=title).first.is_visible()
        title_loc = self.page.get_by_text(title, exact=True)
        return bool(title_loc.count() and title_loc.first.is_visible())

    def close_modal_if_open(self, title: str) -> None:
        if not self.is_dialog_open(title):
            return
        dialog = self.modal(title)
        cancel = dialog.get_by_role("button", name="Cancel", exact=True)
        if cancel.count() and cancel.first.is_visible():
            cancel.first.click()
            return
        close_button = dialog.get_by_role("button", name=re.compile("close", re.I))
        if close_button.count():
            close_button.first.click()

    # ---------- Search and dashboard ----------
    def search_field(self) -> Locator:
        return self.page.get_by_placeholder("Search by name or email", exact=True)

    def click_sidebar(self, name: str) -> None:
        candidate = self.page.get_by_role("link", name=name, exact=True)
        if not candidate.count():
            candidate = self.page.get_by_text(name, exact=True)
        candidate.first.click()

    def dashboard_card_value(self, card_name: str) -> str:
        label = self.page.get_by_text(card_name, exact=True).first
        expect(label).to_be_visible()
        for depth in range(1, 9):
            ancestor = label.locator("xpath=" + "/".join([".."] * depth))
            text = ancestor.inner_text()
            match = re.search(rf"{re.escape(card_name)}\s+(\d+)\b", text, re.I)
            if match:
                return match.group(1)
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if card_name in lines:
                for line in lines[lines.index(card_name) + 1 :]:
                    if line.isdigit():
                        return line
        raise AssertionError(f'Could not read the "{card_name}" dashboard card value')

    def assert_dashboard_card(self, card_name: str, value: int) -> None:
        assert self.dashboard_card_value(card_name) == str(value)

    def recent_organizations_panel(self) -> Locator:
        heading = self.page.get_by_text("Recent organizations", exact=True).first
        expect(heading).to_be_visible()
        known_names = (
            "BMQC",
            "Asian Quality Services",
            "Vision Asiano India",
            "Test Ord",
            "QA Org One",
        )
        for depth in range(1, 10):
            ancestor = heading.locator("xpath=" + "/".join([".."] * depth))
            panel_text = ancestor.inner_text()
            if any(name in panel_text for name in known_names):
                return ancestor
        return heading.locator("xpath=../..")

    # ---------- Pagination ----------
    def set_rows_per_page(self, value: str = "20") -> None:
        label = self.page.get_by_label("Rows per page", exact=True)
        if label.count():
            label.select_option(value)
            return
        text = self.page.get_by_text("Rows per page", exact=True)
        if text.count():
            select = text.locator("xpath=following::select[1]")
            if select.count():
                select.first.select_option(value)
                return
        selects = self.page.get_by_role("combobox")
        if selects.count():
            selects.last.select_option(value)
            return
        raise AssertionError('Could not find the "Rows per page" selector')

    def click_pagination(self, name: str) -> None:
        self.click_button(name)

    # ---------- Cleanup for reserved automation data ----------
    def cleanup_reserved_qa_data(self) -> None:
        """Remove only reserved QA records created by this suite.

        The test environment must reserve the names below for automation. The
        cleanup is deliberately limited to those names and the XSS payload.
        """
        self.close_modal_if_open("Add organization")
        self.close_modal_if_open("Edit organization")
        self.close_modal_if_open("Delete organization")
        if not self.page.url.rstrip("/").endswith("/organizations"):
            self.goto()

        for search_term in (
            "QA Org One",
            "QA Org Two",
            "PW Pagination",
            "<script>alert(1)</script>",
            "alert(1)",
        ):
            search = self.search_field()
            if not search.count():
                continue
            search.fill(search_term)
            while True:
                matching = self.data_rows().filter(has_text=search_term)
                if not matching.count():
                    break
                # Search narrows the result, and only reserved test names are removed.
                row = matching.first
                cells = row.locator("td")
                actions_cell = cells.last if cells.count() else row
                buttons = actions_cell.locator("button")
                if buttons.count() < 2:
                    # Accessible trash button may be exposed as a labelled icon button.
                    buttons = actions_cell.get_by_role("button", name=re.compile("delete", re.I))
                if not buttons.count():
                    break
                (buttons.nth(1) if buttons.count() >= 2 else buttons.first).click()
                dialog = self.modal("Delete organization")
                delete_button = dialog.get_by_role("button", name="Delete", exact=True)
                if not delete_button.count():
                    break
                delete_button.click()
                expect(dialog.get_by_text("Delete organization", exact=True)).not_to_be_visible()
                expect(row).not_to_be_visible()
            search.fill("")
