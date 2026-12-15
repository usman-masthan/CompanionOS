"""Local Chromium audit with outbound browser requests blocked."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import tempfile
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright

from harness import OWNER_TOKEN, ROOT, server


def configure_network(page, origin, *, oauth=False):
    allowed = urlsplit(origin)
    blocked = []

    def route_request(route):
        target = urlsplit(route.request.url)
        if target.scheme == allowed.scheme and target.netloc == allowed.netloc:
            route.continue_()
            return
        if oauth and target.hostname == "accounts.google.com" and target.path == "/o/oauth2/v2/auth":
            query = parse_qs(target.query)
            assert query["code_challenge_method"] == ["S256"]
            assert query["redirect_uri"] == [f"{origin}/v1/google/callback"]
            parameters = urlencode({"code": "browser-audit", "state": query["state"][0]})
            route.fulfill(status=302, headers={"Location": f"{origin}/v1/google/callback?{parameters}"})
            return
        blocked.append(target.hostname)
        route.abort()

    page.route("**/*", route_request)
    return blocked


def sign_in(page, url):
    page.goto(url)
    expect(page.get_by_role("heading", name="Sign in to CompanionOS")).to_be_visible()
    page.get_by_label("Owner access token").fill(OWNER_TOKEN)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()


def navigation(page, target):
    if page.viewport_size["width"] < 700:
        page.get_by_role("button", name="Open navigation").click()
    page.locator(f'nav a[data-page="{target}"]').click()


def desktop(browser, url):
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    blocked = configure_network(page, url, oauth=True)
    assert page.request.get(f"{url}/v1/dashboard").status == 401
    sign_in(page, url)

    page.keyboard.press("Control+k")
    search = page.get_by_role("searchbox")
    expect(search).to_be_focused()
    search.fill("Proof of Concept")
    expect(page.get_by_role("button", name="Proof of Concept Milestone")).to_be_visible()
    page.keyboard.press("Escape")
    if page.locator("dialog").is_visible():
        expect(search).to_have_value("")
        print("OBSERVED: on desktop, the first Escape clears a filled workspace search; the second closes it.", flush=True)
        page.keyboard.press("Escape")
    expect(page.locator("dialog")).not_to_be_visible()

    navigation(page, "tasks")
    page.get_by_role("button", name="New task", exact=True).click()
    expect(page.get_by_label("Task title")).to_be_focused()
    page.get_by_label("Task title").fill("Audit milestone <draft>")
    page.get_by_label("Category", exact=True).select_option("research")
    page.get_by_label("Due date").fill("2026-01-01")
    page.get_by_role("button", name="Create task").click()
    expect(page.get_by_role("button", name="Audit milestone <draft>", exact=True)).to_be_visible()
    page.get_by_role("button", name="Due today", exact=True).click()
    expect(page.get_by_role("button", name="Audit milestone <draft>", exact=True)).to_be_visible()
    page.get_by_role("button", name="Complete Audit milestone <draft>").click()
    expect(page.get_by_role("button", name="Audit milestone <draft>", exact=True)).not_to_be_visible()
    page.get_by_role("button", name="Completed", exact=True).click()
    page.get_by_role("button", name="Reopen Audit milestone <draft>").click()
    page.get_by_role("button", name="All tasks", exact=True).click()
    expect(page.get_by_role("button", name="Complete Audit milestone <draft>")).to_be_visible()

    navigation(page, "research")
    page.get_by_role("button", name="New milestone").click()
    page.get_by_label("Milestone title").fill("Audit submission")
    page.get_by_role("button", name="Create milestone").click()
    expect(page.get_by_role("button", name="Audit submission", exact=True)).to_be_visible()
    page.get_by_role("button", name="Add note").click()
    page.get_by_label("Research note").fill("Audit diary entry")
    page.get_by_role("button", name="Save entry").click()
    expect(page.get_by_text("Audit diary entry", exact=True)).to_be_visible()

    navigation(page, "learning")
    page.get_by_role("button", name="Log progress").click()
    page.get_by_label("Programme", exact=True).select_option("mlops")
    page.get_by_label("Challenge day").fill("87")
    page.get_by_label("Status", exact=True).select_option("attempted")
    page.get_by_role("button", name="Save progress").click()
    expect(page.get_by_text("MLOps · Day 87", exact=True)).to_be_visible()

    for path, button, label, title in (
        ("ibadah", "Log habit", "Habit", "Audit habit"),
        ("fitness", "Log workout", "Workout", "Audit workout"),
    ):
        navigation(page, path)
        page.locator(".page-heading").get_by_role("button", name=button, exact=True).click()
        page.get_by_label(label, exact=True).fill(title)
        page.get_by_role("button", name="Save entry").click()
        expect(page.get_by_text(title, exact=True)).to_be_visible()

    navigation(page, "connections")
    expect(page.get_by_text("Phone number unverified")).to_be_visible()
    page.get_by_role("button", name="Verify phone number").click()
    expect(page.get_by_text("Business Cloud API connected")).to_be_visible()
    page.get_by_role("button", name="Connect Google").first.click()
    expect(page.get_by_text("browser-audit@example.test", exact=True)).to_be_visible(timeout=12000)
    page.get_by_role("button", name="Gmail", exact=True).click()
    page.get_by_role("button", name="Audit message audit-old", exact=True).click()
    expect(page.get_by_text("Audit fixture mail body.", exact=True)).to_be_visible()
    page.get_by_role("button", name="Save as important").click()
    page.get_by_role("button", name="Important mail", exact=True).click()
    expect(page.get_by_role("button", name="Audit message audit-old", exact=True)).to_be_visible()
    page.get_by_role("button", name="Drive", exact=True).click()
    expect(page.get_by_role("link", name="Audit research draft")).to_have_attribute(
        "href", "https://docs.google.com/document/d/audit-file/edit",
    )
    page.get_by_role("button", name="Calendar", exact=True).click()
    expect(page.get_by_text("Research review", exact=True)).to_have_count(2)

    navigation(page, "settings")
    page.get_by_label("Time zone").fill("Bad/Fixture")
    page.get_by_role("button", name="Save preferences").click()
    expect(page.get_by_role("alert")).to_contain_text("IANA timezone")
    page.get_by_label("Time zone").fill("Europe/London")
    page.get_by_role("button", name="Save preferences").click()
    expect(page.get_by_text("Preferences saved.")).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("link", name="Export records").click()
    payload = json.loads(Path(download.value.path()).read_text())
    assert any(row["title"] == "Audit milestone <draft>" for row in payload["tasks"])
    assert "google_saved_mail" not in payload and "whatsapp_jobs" not in payload

    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in to CompanionOS")).to_be_visible()
    assert page.request.get(f"{url}/v1/dashboard").status == 401
    assert not errors and not blocked, (errors, blocked)
    page.close()
    print("PASS desktop owner journey: auth, search keyboard, task create/filter/reopen, milestones, notes, progress, personal logs, mocked OAuth, Gmail save, Drive, Calendar, validation, export, and sign-out.")
    print("OBSERVED: the 'Due today' UI includes an explicitly overdue task; current JSON export omits provider records.")


def pagination(browser, url):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    blocked = configure_network(page, url)
    sign_in(page, url)
    for index in range(26):
        result = page.request.post(f"{url}/v1/tasks", headers={"X-LifeOS-Request": "1"}, data={
            "title": f"Pagination fixture {index:02}", "category": "personal", "due": "2027-01-01",
        })
        assert result.status == 201
    navigation(page, "tasks")
    page.get_by_label("Task category").select_option("personal")
    last = page.get_by_role("button", name="Pagination fixture 25", exact=True)
    page.get_by_role("button", name="Next", exact=True).click()
    expect(last).to_be_visible()
    expect(page.locator("[data-pagination=tasks]")).to_be_focused()
    page.get_by_role("button", name="Previous", exact=True).click()
    expect(page.get_by_role("button", name="Pagination fixture 00", exact=True)).to_be_visible()
    expect(last).to_have_count(0)
    page.keyboard.press("Control+k")
    page.get_by_role("searchbox").fill("Pagination fixture 25")
    page.get_by_role("button", name="Pagination fixture 25 Task").click()
    expect(page.get_by_label("Task title")).to_have_value("Pagination fixture 25")
    assert not blocked
    page.close()
    print("PASS dashboard pagination: bounded task pages, pagination focus, cross-page search and edit.")



def mobile(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 755}, is_mobile=True, has_touch=True,
                            reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    blocked = configure_network(page, url)
    sign_in(page, url)
    nav_button = page.get_by_role("button", name="Open navigation")
    expect(nav_button).to_have_attribute("aria-expanded", "false")
    nav_button.click()
    expect(nav_button).to_have_attribute("aria-expanded", "true")
    expect(page.locator('nav a[data-page="overview"]')).to_be_focused()
    page.keyboard.press("Escape")
    expect(nav_button).to_have_attribute("aria-expanded", "false")
    expect(nav_button).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    navigation(page, "tasks")
    page.get_by_role("button", name="New task", exact=True).click()
    title = page.get_by_label("Task title")
    expect(title).to_be_focused()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    assert dialog.evaluate("(el) => el.getBoundingClientRect().width <= innerWidth")
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    navigation(page, "connections")
    expect(page.get_by_role("heading", name="Google accounts")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not errors and not blocked, (errors, blocked)
    page.close()
    print(f"PASS mobile {width}px: nav, keyboard focus/Escape, form sizing and Connections without horizontal overflow.")


def coach_flow(browser, url):
    page = browser.new_page(viewport={"width": 1350, "height": 850})
    blocked = configure_network(page, url)
    sign_in(page, url)
    navigation(page, "coach")
    page.get_by_role("button", name="Goal", exact=True).click()
    page.get_by_label("Who do you want to be in 30 days?").fill("Build a reliable sample routine")
    page.get_by_role("button", name="Start goal").click()
    questions = (
        "What routine would make this goal easier to work on?",
        "What usually gets in the way?",
        "How much time can you realistically set aside?",
        "What would tell you the 30 days went well?",
    )
    for index, question in enumerate(questions):
        page.get_by_label(question, exact=True).fill(f"Synthetic response {index + 1}")
        page.get_by_role("button", name="Save answer").click()
    expect(page.get_by_role("heading", name="30-day plan")).to_be_visible()
    page.get_by_role("button", name="Approve 30-day plan").click()
    expect(page.get_by_role("heading", name="Daily habits", level=2)).to_be_visible()
    page.get_by_role("button", name="Log habit").first.click()
    expect(page.get_by_text("Logged today", exact=True)).to_be_visible()
    page.get_by_role("button", name="Today", exact=True).click()
    page.get_by_label("Energy").select_option("3")
    page.get_by_label("Wins").fill("Recorded a synthetic milestone")
    page.get_by_role("button", name="Save check-in").click()
    expect(page.get_by_label("Energy")).to_have_value("3")
    page.get_by_role("button", name="Settings", exact=True).click()
    page.get_by_label("Tone").select_option("direct")
    page.get_by_role("button", name="Save coach settings").click()
    expect(page.get_by_label("Tone")).to_have_value("direct")
    assert not blocked
    page.close()

    mobile = browser.new_page(viewport={"width": 390, "height": 755}, is_mobile=True, has_touch=True)
    blocked = configure_network(mobile, url)
    sign_in(mobile, url)
    navigation(mobile, "coach")
    mobile.get_by_role("button", name="Goal", exact=True).click()
    expect(mobile.get_by_text("Build a reliable sample routine", exact=True)).to_be_visible()
    mobile.get_by_role("button", name="Suggestions", exact=True).click()
    expect(mobile.get_by_role("heading", name="Draft a suggestion")).to_be_visible()
    assert mobile.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not blocked
    mobile.close()
    print("PASS coach desktop and mobile: goal interview, draft approval, habit log, check-in, preferences and responsive navigation.")


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def static_preview(browser):
    root = ROOT.parent / "lifeos-sites-preview" / "dist"
    if not (root / "index.html").is_file():
        print("SKIP separate static demo fixture is absent from this checkout.")
        return
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticHandler, directory=str(root))) as static:
        thread = Thread(target=static.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{static.server_port}"
            page = browser.new_page(viewport={"width": 390, "height": 844}, accept_downloads=True)
            blocked = configure_network(page, url)
            page.goto(url)
            expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
            navigation(page, "tasks")
            page.get_by_role("button", name="New task", exact=True).click()
            unique = "Audit demo " + secrets.token_hex(4)
            page.get_by_label("Task title").fill(unique)
            page.get_by_role("button", name="Create task").click()
            expect(page.get_by_role("button", name=unique, exact=True)).to_be_visible()
            page.reload()
            expect(page.get_by_role("button", name=unique, exact=True)).to_be_visible()
            separate = browser.new_page(viewport={"width": 390, "height": 844})
            other_blocked = configure_network(separate, url)
            separate.goto(url + "/#tasks")
            expect(separate.get_by_role("heading", name="Tasks", exact=True)).to_be_visible()
            expect(separate.get_by_role("button", name=unique, exact=True)).to_have_count(0)
            navigation(page, "connections")
            expect(page.get_by_role("button", name="Gmail", exact=True)).to_be_disabled()
            expect(page.get_by_role("button", name="Drive", exact=True)).to_be_disabled()
            expect(page.get_by_role("link", name="Download server and setup guide")).to_be_visible()
            assert not blocked and not other_blocked
            separate.close()
            page.close()
            print("PASS static demo: model persists across reload, is isolated by browser context, and provider controls are disabled.")
        finally:
            static.shutdown()


if __name__ == "__main__":
    scratch = Path(tempfile.mkdtemp(prefix="lifeos-browser-", dir=ROOT.parent))
    with server(scratch / "browser.db", providers=True) as (_, origin, _):
        with sync_playwright() as browser:
            chrome = browser.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
            desktop(chrome, origin)
            mobile(chrome, origin, 390)
            mobile(chrome, origin, 320)
            pagination(chrome, origin)
            coach_flow(chrome, origin)
            static_preview(chrome)
            chrome.close()
