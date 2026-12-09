# LoadSure Organizations - Playwright (Python) tests

Setup (Windows PowerShell):
    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    playwright install chromium
    copy .env.example .env      # then fill in the credentials

Run:
    python -m pytest tests/test_organization.py::test_add_organization_modal_shows_all_expected_fields --headed --slowmo 300
    python -m pytest -m "not destructive"        # everything except the real delete
    python -m pytest                             # full suite (69 cases)
