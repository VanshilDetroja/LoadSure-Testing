"""Page object for LoadSure's Super Admin > Organizations page."""
from __future__ import annotations

import re
import warnings

from playwright.sync_api import Locator, Page, expect

from pages.testdata import make_image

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

# Names created by the suite; only these are removed by cleanup.
RESERVED_NAME_RE = re.compile(r"^(QA Org (One|Two)|PW Pagination \d+|<script>alert\(1\)</script>)$")

Scope = Locator | Page


def label_regex(label: str) -> re.Pattern[str]:
    """Match a form label with or without the trailing required asterisk."""
    return re.compile(rf"^\s*{re.escape(label)}\s*\*?\s*$")


class OrganizationsPage:
    def __init__(self, page: Page, base_url: str):
        self.page = page
        self.base_url = base_url.rstrip("/")

    # ------------------------------------------------------------------ nav
    def goto(self) -> None:
        self.page.goto(f"{self.base_url}/organizations", wait_until="domcontentloaded")
        if re.search(r"/login(?:/|$|\?)", self.page.url, re.I):
            raise AssertionError("Redirected to login. Check the Super Admin credentials in .env.")
        expect(self.page.get_by_role("heading", name="Organizations").first).to_be_visible()
        self.wait_for_list_ready()

    def click_sidebar(self, name: str) -> None:
        link = self.page.get_by_role("link", name=name, exact=True).or_(
            self.page.get_by_text(name, exact=True)
        )
        link.first.click()

    # -------------------------------------------------------------- generic
    def button(self, name: str, scope: Scope | None = None) -> Locator:
        root = scope or self.page
        return root.get_by_role("button", name=name, exact=True).or_(
            root.get_by_text(name, exact=True)
        ).first

    def click_button(self, name: str, scope: Scope | None = None) -> None:
        self.button(name, scope).click()

    def modal(self, title: str) -> Locator:
        """Locator for the open modal with this title (lazy, so it can assert 'hidden' later)."""
        aria = self.page.locator('[role="dialog"], [role="alertdialog"], [aria-modal="true"]').filter(
            has_text=title
        )
        by_heading = self.page.locator(
            f'xpath=//*[self::h1 or self::h2 or self::h3 or self::h4 or self::h5]'
            f'[normalize-space()="{title}"]'
            f'/ancestor::div[.//button[normalize-space()="Cancel"]][1]'
        )
        aria.or_(by_heading).first.wait_for(state="visible", timeout=10_000)
        return aria.first if aria.count() else by_heading.first

    def field(self, label: str, scope: Scope | None = None) -> Locator:
        root = scope or self.page
        # 1) exact label (with optional asterisk), 2) label that merely contains the text
        for pattern in (label_regex(label), re.compile(re.escape(label), re.I)):
            by_label = root.get_by_label(pattern)
            if by_label.count():
                return by_label.first
        # 3) <label> not associated with its input: take the next input in the DOM
        label_el = root.locator("label").filter(has_text=re.compile(re.escape(label), re.I))
        if label_el.count():
            following = label_el.first.locator("xpath=following::input[1] | following::textarea[1]")
            if following.count():
                return following.first
        # 4) password fields: the dialog has exactly one password input
        if "password" in label.lower():
            pwd = root.locator('input[type="password"], input[name*="password" i]')
            if pwd.count():
                return pwd.first
        raise AssertionError(f'Could not find the "{label}" field')

    def label_element(self, label: str, scope: Scope) -> Locator:
        return scope.locator("label").filter(has_text=re.compile(rf"^\s*{re.escape(label)}")).first

    @staticmethod
    def rgb_of(locator: Locator) -> tuple[int, int, int]:
        """Computed text colour as sRGB (handles oklch()/lab() via a canvas)."""
        r, g, b = locator.evaluate(
            """el => {
                const c = document.createElement('canvas'); c.width = c.height = 1;
                const x = c.getContext('2d');
                x.fillStyle = '#000'; x.fillStyle = getComputedStyle(el).color;
                x.fillRect(0, 0, 1, 1);
                const d = x.getImageData(0, 0, 1, 1).data;
                return [d[0], d[1], d[2]];
            }"""
        )
        return int(r), int(g), int(b)

    def fill_field(self, label: str, value: str, scope: Scope | None = None) -> None:
        self.field(label, scope).fill(value)

    def clear_field(self, label: str, scope: Scope | None = None) -> None:
        self.field(label, scope).fill("")

    def fill_organization(self, data: dict[str, str], scope: Scope | None = None) -> None:
        for label, value in data.items():
            self.fill_field(label, value, scope)

    # ---------------------------------------------------------- add / edit
    def open_add_modal(self) -> Locator:
        self.page.get_by_role("button", name="Add organization", exact=True).click()
        return self.modal("Add organization")

    def create_organization(self, data: dict[str, str]) -> None:
        dialog = self.open_add_modal()
        payload, mime = make_image("png")
        self.upload_logo("logo.png", payload, mime, dialog)
        self.fill_organization(data, dialog)
        self.click_button("Create organization", dialog)
        expect(dialog).to_be_hidden()

    def upload_logo(self, filename: str, payload: bytes, mime_type: str, scope: Scope) -> bool:
        """Pick a logo file. Returns True if the app accepted it, i.e. it opened the
        "Select the logo area" crop window, which is then confirmed with "Use this area"."""
        file = {"name": filename, "mimeType": mime_type, "buffer": payload}
        trigger = None
        for name in ("Upload", "Change"):
            candidate = scope.get_by_role("button", name=name, exact=True)
            if candidate.count():
                trigger = candidate.first
                break
        picked = False
        if trigger is not None:
            try:
                with self.page.expect_file_chooser(timeout=3_000) as chooser:
                    trigger.click()
                chooser.value.set_files(file)
                picked = True
            except Exception:
                pass
        if not picked:
            scope.locator('input[type="file"]').first.set_input_files(file)
        return self.confirm_crop_if_shown()

    def confirm_crop_if_shown(self, timeout_ms: int = 4_000) -> bool:
        """Click "Use this area" in the logo crop window. False if the window never appeared."""
        use_area = self.page.get_by_role("button", name="Use this area", exact=True)
        try:
            use_area.first.wait_for(state="visible", timeout=timeout_ms)
        except Exception:
            return False
        use_area.first.click()
        expect(use_area).to_have_count(0)
        return True

    # ---------------------------------------------------------------- table
    def data_rows(self) -> Locator:
        return self.page.locator("table tbody tr")

    def org_rows(self) -> Locator:
        """Real data rows only (an empty-state row has a single cell)."""
        return self.data_rows().filter(has=self.page.locator("td + td"))

    def status_text(self, name: str) -> Locator:
        return self.cell(self.row(name), "status")

    def row(self, organization_name: str) -> Locator:
        return self.data_rows().filter(has_text=organization_name).first

    def assert_row_visible(self, organization_name: str) -> Locator:
        row = self.row(organization_name)
        try:
            expect(row).to_be_visible(timeout=7_000)
        except AssertionError:
            # The list sometimes does not refresh after a change. Reload once; if the
            # row appears only after a reload, report it instead of hiding it.
            alerts = [t.strip() for t in self.page.get_by_role("alert").all_inner_texts() if t.strip()]
            self.page.reload(wait_until="domcontentloaded")
            self.wait_for_list_ready()
            try:
                expect(row).to_be_visible(timeout=7_000)
            except AssertionError as exc:
                raise AssertionError(
                    f'Row "{organization_name}" not found even after a reload. App alerts: {alerts}'
                ) from exc
            warnings.warn(
                f'Row "{organization_name}" only appeared after a page reload (list did not refresh). '
                f"App alerts: {alerts}"
            )
        return row

    def cell(self, row: Locator, header: str) -> Locator:
        headers = [h.strip().lower() for h in self.page.locator("table thead th").all_inner_texts()]
        for index, text in enumerate(headers):
            if header.lower() in text:
                return row.locator("td").nth(index)
        raise AssertionError(f'Table column "{header}" not found. Columns: {headers}')

    def assert_total(self, total: int) -> None:
        expect(self.page.get_by_text(re.compile(rf"\b{total} total\b")).first).to_be_visible()

    def _read_total(self) -> int:
        footer = self.page.get_by_text(re.compile(r"\b\d+\s+total\b", re.I)).first
        match = re.search(r"(\d+)\s+total", footer.inner_text(timeout=5_000), re.I)
        if not match:
            raise AssertionError("Could not parse the organization total from the footer")
        return int(match.group(1))

    def wait_for_list_ready(self, timeout_ms: int = 20_000) -> int:
        """Wait until the list has finished loading and the footer total is stable.

        While loading, the page shows "No organizations yet" and "0 total", which
        must never be mistaken for the real count.
        """
        waited, last, stable = 0, None, 0
        while waited < timeout_ms:
            try:
                state = (self._read_total(), self.org_rows().count())
            except Exception:
                state = None
            if state and state[0] > 0 and state[1] > 0 and state == last:
                stable += 1
                if stable >= 3:
                    return state[0]
            else:
                stable = 0
            last = state
            self.page.wait_for_timeout(400)
            waited += 400
        return last[0] if last else 0

    def total_from_footer(self) -> int:
        return self.wait_for_list_ready()

    def _action_button(self, row: Locator, action: str) -> Locator:
        cell = self.cell(row, "actions")
        named = cell.get_by_role("button", name=re.compile(action, re.I)).or_(
            cell.locator(f'[aria-label*="{action}" i], [title*="{action}" i]')
        )
        if named.count():
            return named.first
        buttons = cell.locator("button, a")
        index = 0 if action == "edit" else 1  # pencil first, trash second
        if buttons.count() <= index:
            raise AssertionError(f"Could not find the {action} control in the ACTIONS column")
        return buttons.nth(index)

    def open_edit(self, organization_name: str) -> Locator:
        self._action_button(self.assert_row_visible(organization_name), "edit").click()
        return self.modal("Edit organization")

    def open_delete(self, organization_name: str) -> Locator:
        self._action_button(self.assert_row_visible(organization_name), "delete").click()
        return self.modal("Delete organization")

    def status_toggle(self, row: Locator) -> Locator:
        cell = self.cell(row, "status")
        return (
            cell.get_by_role("switch")
            .or_(cell.locator('input[type="checkbox"]'))
            .or_(cell.locator("button"))
            .first
        )

    # ----------------------------------------------------------- validation
    def assert_inline_error(self, label: str, scope: Scope | None = None) -> None:
        root = scope or self.page
        field = self.field(label, root)
        if field.evaluate("el => !el.checkValidity()") or field.get_attribute("aria-invalid") == "true":
            return
        errors = root.locator('[role="alert"], [aria-live], [class*="error" i], [class*="invalid" i], [class*="text-red" i]')
        for i in range(errors.count()):
            item = errors.nth(i)
            if item.is_visible() and item.inner_text().strip():
                return
        parent_text = field.locator("xpath=ancestor::div[1]").inner_text().strip()
        assert re.search(r"required|invalid|valid|email|number|password|already|exists|unique|must", parent_text, re.I), (
            f'No validation error detected for "{label}". Nearby text: {parent_text!r}'
        )

    # ------------------------------------------------------ search / paging
    def search_field(self) -> Locator:
        return self.page.get_by_placeholder("Search by name or email", exact=True)

    def set_rows_per_page(self, value: str = "20") -> None:
        by_label = self.page.get_by_label("Rows per page")
        if by_label.count():
            by_label.first.select_option(value)
            return
        select = self.page.get_by_text("Rows per page").first.locator("xpath=following::select[1]")
        select.select_option(value)

    # ------------------------------------------------------------ dashboard
    def dashboard_card_value(self, card_name: str) -> str:
        # Scope to <main>: the sidebar link is also called "Organizations".
        label = self.page.get_by_role("main").get_by_text(card_name, exact=True).first
        expect(label).to_be_visible()
        for depth in range(1, 7):
            ancestor = label.locator("xpath=" + "/".join([".."] * depth))
            try:
                text = ancestor.inner_text(timeout=2_000)
            except Exception:
                break
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if card_name in lines:
                for line in lines[lines.index(card_name) + 1:]:
                    if line.isdigit():
                        return line
        raise AssertionError(f'Could not read the "{card_name}" dashboard card value')

    def assert_dashboard_card(self, card_name: str, value: int, timeout_s: int = 15) -> None:
        """Compare the card with the expected number, reloading a few times in case it is stale."""
        actual = None
        for _ in range(max(1, timeout_s // 3)):
            actual = self.dashboard_card_value(card_name)
            if actual == str(value):
                return
            self.page.wait_for_timeout(2_000)
            self.page.reload(wait_until="domcontentloaded")
        raise AssertionError(
            f'"{card_name}" card shows {actual} but the list says {value}, '
            "and it did not change after reloading. This looks like a real dashboard count bug."
        )

    def recent_organizations_panel(self) -> Locator:
        heading = self.page.get_by_text("Recent organizations", exact=True).first
        expect(heading).to_be_visible()
        for depth in range(1, 8):
            ancestor = heading.locator("xpath=" + "/".join([".."] * depth))
            if len(ancestor.inner_text().splitlines()) > 3:
                return ancestor
        return heading.locator("xpath=../..")

    # -------------------------------------------------------------- cleanup
    def cleanup_reserved_qa_data(self) -> None:
        """Delete only the organizations created by this suite (matched by exact name).

        Works from the full list (no search box), so it never races with a debounced search.
        """
        for title in ("Add organization", "Edit organization", "Delete organization"):
            cancel = self.page.get_by_role("dialog").filter(has_text=title).get_by_role(
                "button", name="Cancel", exact=True
            )
            if cancel.count() and cancel.first.is_visible():
                cancel.first.click()
        self.goto()
        try:
            self.set_rows_per_page("100")
        except Exception:
            pass

        for _ in range(80):  # safety cap
            self.wait_for_list_ready()
            target = None
            rows = self.org_rows()
            for i in range(rows.count()):
                name_el = rows.nth(i).locator("td").first.locator("p").first
                if name_el.count() and RESERVED_NAME_RE.match(name_el.inner_text().strip()):
                    target = rows.nth(i)
                    break
            if target is None:
                return
            self._action_button(target, "delete").click()
            dialog = self.modal("Delete organization")
            self.click_button("Delete", dialog)
            expect(dialog).to_be_hidden()
            self.page.wait_for_timeout(500)
