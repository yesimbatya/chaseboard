"""Isolated Studio regression trial. Run with python tools/qa/studio.py.

Uses the packaged sample, real guided writer and a fresh loopback server per
viewport. No running workspace, login, model service or external URLs needed.
"""
from contextlib import contextmanager
from pathlib import Path
import os
import subprocess
import sys
import traceback

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[2]
# Bind an ephemeral port in the child itself, never reuse an existing session.
BOOT = """
from server import Handler, ThreadingHTTPServer
with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
    print(server.server_port, flush=True)
    server.serve_forever()
"""


@contextmanager
def fixture(browser, mobile):
    env = dict(os.environ, PATRY_AI_BACKEND="guided", PATRY_NO_BROWSER="1",
               PYTHONDONTWRITEBYTECODE="1")
    with subprocess.Popen([sys.executable, "-c", BOOT], cwd=ROOT, env=env,
                          stdout=subprocess.PIPE, text=True) as child:
        try:
            url = "http://127.0.0.1:" + str(int(child.stdout.readline()))
            viewport = dict(width=360, height=780) if mobile else dict(width=1440, height=900)
            context = browser.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile)
            try:
                context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
                page = context.new_page()
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
                page.on("dialog", lambda d: d.accept())
                page.goto(url)
                page.locator("#upload").set_input_files(ROOT / "data" / "sample.xlsx")
                expect(page.locator(".metric-value")).to_have_text(["42", "24", "19", "14", "5"])
                yield page
                assert not errors, errors
            finally:
                context.close()
        finally:
            child.terminate()
            child.wait(timeout=5)


def state(page):
    return page.request.get(page.url + "api/state").json()


def group(snapshot, name):
    return next(g for g in snapshot["groups"] if g["person"] == name)


def choose(page, name):
    page.locator("#draftList .draft-row").filter(has_text=name).click()
    expect(page.locator("#composer")).to_contain_text(name)


def desktop(page):
    loc = page.locator
    loc('#nav [data-value="1"]').click()
    daniel, sofia = "Daniel Cho", "Sofia Marchetti"
    for name, item in [(daniel, "OI-009"), (sofia, "OI-007")]:
        choose(page, name)
        loc('#composer [data-action="generate"]').click()
        expect(loc("#draftBody")).to_be_editable()
        assert item in loc("#draftBody").input_value()
    loc('#screen [data-action="compare"]').click()
    expect(loc("#comparePanel .letter")).to_have_count(2)
    expect(loc("#comparePanel .letter").first).to_contain_text("OI-009")
    expect(loc("#comparePanel .letter").last).to_contain_text("OI-007")
    loc('#dialog [aria-label="Close"]').click()
    print("PASS real guided drafts compared by stage", flush=True)

    choose(page, daniel)
    loc('#composer [data-action="approve"]').click()
    expect(loc("#draftBody")).not_to_be_editable()
    choose(page, sofia)
    draft = loc("#draftBody")
    original = draft.input_value()
    revision = state(page)["revision"]
    draft.fill(original.replace("OI-007", "OI-999"))
    expect(loc("#editWarnings")).to_be_visible()
    loc("#checks").click()
    expect(loc("#dialog .checks .bad").first).to_be_visible()
    loc('#dialog [aria-label="Close"]').click()
    revised = original.replace("Thanks,", "Many thanks,")
    assert revised != original
    draft.fill(revised)
    expect(loc("#checkLabel")).to_contain_text("checks passed · Edited")
    expect(loc("#editWarnings")).to_be_hidden()
    snapshot = state(page)
    assert snapshot["revision"] == revision and group(snapshot, sofia)["draft"]["body"] == original
    print("PASS live source errors and valid edit without side effects", flush=True)

    loc('#composer [data-action="approve"]').click()
    expect(draft).not_to_be_editable()
    choose(page, daniel)
    expect(loc('#composer [data-action="undo"]')).to_have_count(0)
    choose(page, sofia)
    loc('#composer [data-action="undo"]').click()
    expect(draft).to_be_editable()
    expect(draft).to_have_value(revised)
    snapshot = state(page)
    assert group(snapshot, daniel)["approval"] and not group(snapshot, sofia)["approval"]
    assert snapshot["undo"] is None
    loc('#rail [data-action="activity"]').click()
    expect(loc("#dialog .timeline .event").first).to_contain_text("Undo approval")
    expect(loc("#dialog .timeline .event").first).to_contain_text(sofia)
    loc('#dialog [aria-label="Close"]').click()
    print("PASS approval undo isolated to recipient, edits retained and activity recorded", flush=True)

    loc('#rail [data-action="settings"]').click()
    expect(loc("#forecast .projections")).to_be_visible()
    with page.expect_response(lambda r: r.url.endswith("/api/preview-interval")
                              and r.request.post_data_json["days_between"] == 10) as response:
        loc("#interval").fill("10")
    forecast = response.value.json()
    assert forecast["changes"] and forecast["counts"] != snapshot["counts"]
    for change in forecast["changes"]:
        expect(loc("#forecast .changes")).to_contain_text(change["id"])
    assert state(page)["revision"] == snapshot["revision"]
    loc('#dialog [data-action="apply"]').click()
    expect(loc("#dialog")).to_be_hidden()
    applied = state(page)
    assert applied["settings"]["days_between_reminders"] == 10
    assert applied["counts"] == forecast["counts"] and not group(applied, daniel)["approval"]
    actual = {item["id"]: item["stage"] for item in applied["items"]}
    assert all(actual[row["id"]] == row["after"] for row in forecast["changes"])
    loc('.topbar [data-action="undo"]').click()
    expect(loc('.topbar [data-action="undo"]')).to_have_count(0)
    restored = state(page)
    assert restored["settings"] == snapshot["settings"] and restored["groups"] == snapshot["groups"]
    choose(page, sofia)
    expect(draft).to_have_value(revised)
    print("PASS preview matches change, undo restores policy and review work", flush=True)


def phone(page):
    loc = page.locator
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    loc('.mobileNav [data-value="2"]').tap()
    loc("#itemFilter").select_option("issues")
    expect(loc("#rows tr")).to_have_count(5)
    expect(loc("#screen h1")).to_have_text("Flagged rows")
    loc("#itemFilter").select_option("all")
    expect(loc("#screen h1")).to_have_text("Item register")
    expect(loc("#rows tr")).to_have_count(42)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    loc('.mobileNav [data-value="1"]').tap()
    loc("#find").fill("Sofia")
    expect(loc("#draftList .draft-row")).to_have_count(1)
    loc("#draftList .draft-row").tap()
    loc('#composer [data-action="receive"]').tap()
    expect(loc("#composer")).to_contain_text("24 → 23")
    loc('.topbar [data-action="undo"]').tap()
    expect(loc("#composer")).to_contain_text("OI-007")
    assert state(page)["counts"]["overdue"] == 24
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    loc('.mobileNav [data-value="0"]').tap()
    expect(loc(".metric-value").nth(1)).to_have_text("24")
    print("PASS 360px touch navigation, filter headings, receipt and undo", flush=True)


def shortcuts(page):
    loc = page.locator
    loc('[data-action="review"]').click()
    loc('[data-action="compare"]').click()
    loc('[data-action="pair"]').click()
    expect(loc("#comparePanel .letter")).to_have_count(2)
    expect(loc("#comparePanel .chip.friendly")).to_be_visible()
    expect(loc("#comparePanel .chip.firm")).to_be_visible()
    loc("#dialog [aria-label=Close]").click()
    assert sum(bool(g.get("draft")) for g in state(page)["groups"]) == 2
    print("PASS prepare comparison creates just the two requested drafts", flush=True)
    page.keyboard.press("Control+k")
    loc("#command").fill("OI-004")
    loc("#command").press("Enter")
    expect(loc("#dialog")).to_contain_text("Fee proposal for detailed design")
    loc('#dialog [data-action="jump"]').click()
    expect(loc("#composer")).to_contain_text("Avery Stone")
    loc("#sender").select_option("Dana Kessler")
    loc('#composer [data-action="generate"]').click()
    expect(loc("#draftBody")).to_be_editable()
    print("PASS keyboard search opens the correct source row and recipient", flush=True)
    edited = loc("#draftBody").input_value().replace("Thanks,", "Thank you,")
    loc("#draftBody").fill(edited)
    loc('[data-action="preview"]').click()
    for width, height in [(1440,900),(1024,768),(360,780)]:
        page.set_viewport_size(dict(width=width, height=height))
        assert loc(".letterText").text_content() == edited
        assert loc(".letterText").text_content().count("[OI-") == 4
        expect(loc(".mailPreview")).to_contain_text("renee.okafor@corvane.example")
        assert loc("dialog").evaluate("e => e.scrollWidth <= e.clientWidth + 1")
    loc("#dialog [aria-label=Close]").click()
    expect(loc("#draftBody")).to_have_value(edited)
    assert not group(state(page), "Avery Stone").get("approval")
    print("PASS full email preview on three widths includes all four items, recipient copy and unsaved edit", flush=True)


def run():
    failures = []
    with sync_playwright() as pw:
        executable = os.getenv("PATRY_CHROMIUM") or None
        browser = pw.chromium.launch(executable_path=executable, headless=True)
        try:
            for trial in (desktop, phone, shortcuts):
                try:
                    with fixture(browser, trial is phone) as page:
                        trial(page)
                except Exception:
                    traceback.print_exc()
                    failures.append(trial.__name__)
        finally:
            browser.close()
    if failures:
        raise SystemExit("Failed trials: " + ", ".join(failures))


if __name__ == "__main__":
    run()
