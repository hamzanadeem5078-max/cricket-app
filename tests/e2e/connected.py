"""Run directly with Python from the project root. Requires Edge and Playwright."""

import os
import socket
import subprocess
import sys
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


@contextmanager
def running(db):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "run.py"],
        env={
            **os.environ,
            "CRICKET_DB": db,
            "CRICKET_API_PORT": "0",
            "CRICKET_UI_PORT": str(port),
        },
    )
    try:
        deadline = monotonic() + 15
        while True:
            try:
                with urlopen(url, timeout=2):
                    break
            except URLError:
                if proc.poll() is not None or monotonic() > deadline:
                    raise
                sleep(0.15)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


with TemporaryDirectory() as folder, sync_playwright() as pw:
    db = os.path.join(folder, "qa.sqlite3")
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    path = "/players/1/matches/1"
    with running(db) as url:
        page.goto(url + path)
        assert page.locator("[name=simulate_failure]").count() == 0
        page.fill("#runs", "-1")
        page.click("[data-submit]")
        expect(page.locator("#runs")).to_have_attribute("aria-invalid", "true")
        page.fill("#runs", "42")
        page.fill("#wickets", "4")
        page.click("[data-submit]")
        expect(page.get_by_role("status")).to_be_visible()
        page.get_by_text("Season leaderboard", exact=False).click()
        expect(page.locator("tbody tr").first).to_contain_text("72")
        for width in [390, 768, 1440]:
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.goto(url + path)
        page.click("summary")
        page.check("[name=confirm]")
        page.get_by_text("Confirm finalization").click()
        page.wait_for_url("**/leaderboards?season=2026")
    with running(db) as url:
        page.goto(url + path)
        expect(page.locator(".notice")).to_contain_text("locked")
        expect(page.locator(".stats")).to_contain_text("42")
        page.goto(url + "/seasons")
        page.get_by_text("+ Add match").click()
        page.fill("#name", "Spring Cup")
        page.fill("#date", "2027-03-02")
        page.get_by_role("button", name="Add match").click()
        expect(page.get_by_text("Spring Cup", exact=True)).to_be_visible()
        page.goto(url + "/players/1")
        expect(page.get_by_text("Enter score")).to_be_visible()
    assert not errors, errors
    browser.close()
print("Connected browser workflow passed, including restart and viewport checks.")
