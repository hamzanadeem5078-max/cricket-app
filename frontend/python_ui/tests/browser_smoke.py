from pathlib import Path

from playwright.sync_api import sync_playwright

out = Path("frontend/python_ui/qa")
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto("http://127.0.0.1:8000")
    page.get_by_role("link", name="02 Players").click()
    page.get_by_label("Search players").fill("Ayaan")
    page.get_by_role("button", name="Search").click()
    page.get_by_role("link", name="Edit score").click()
    page.get_by_label("Runs", exact=True).fill("-1")
    page.get_by_role("button", name="Save score").click()
    assert page.locator("#runs").get_attribute("aria-invalid") == "true"
    page.get_by_label("Runs", exact=True).fill("42")
    page.get_by_label("Wickets", exact=True).fill("4")
    page.get_by_label("Simulate a failed save").check()
    page.get_by_role("button", name="Save score").click()
    assert page.get_by_role("alert").is_visible()
    assert page.locator("#runs").input_value() == "42"
    page.get_by_role("button", name="Save score").click()
    assert page.get_by_role("status").is_visible()
    page.get_by_role("link", name="Season leaderboard").click()
    assert "72" in page.locator("tbody tr").first.inner_text()
    page.get_by_label("Leaderboard type").select_option("wickets")
    page.get_by_role("button", name="View leaderboard").click()
    assert "5" in page.locator("tbody tr").first.inner_text()
    for width in (390, 768, 1440):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(out / f"leaderboard-{width}.png"), full_page=True)
    page.goto("http://127.0.0.1:8000/players/1/matches/2")
    assert page.get_by_text("Editing is locked", exact=False).is_visible()
    assert page.get_by_role("button", name="Save score").count() == 0
    browser.close()
print("Browser workflow and viewport checks passed")
