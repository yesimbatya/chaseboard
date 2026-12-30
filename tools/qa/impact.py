"""Test project dependencies, flagged edits and a multi-item reply in real Chromium.
Run with python tools/qa/impact.py. Uses a fresh guided session for each viewport.
"""
import os
import re
import traceback
from openpyxl import load_workbook
from playwright.sync_api import expect, sync_playwright
from studio import fixture, group, state


def trial(page, mobile):
    loc = page.locator
    size = "360px touch" if mobile else "1440px desktop"

    def passed(title):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), title
        if loc("dialog[open]").count():
            assert loc("dialog[open]").evaluate("e=>e.scrollWidth<=e.clientWidth+1"), title
        print("PASS",size,title,flush=True)

    def hit(selector):
        target = loc(selector) if isinstance(selector,str) else selector
        if mobile:
            target.tap()
        else:
            target.click()

    def tab(index):
        hit((".mobileNav" if mobile else "#nav")+f' [data-value="{index}"]')

    def record_ids(selector):
        return sorted(re.findall(r"OI-\d{3}",loc(selector).inner_text()))

    def exported():
        with page.expect_download() as download:
            hit('.topbar [data-action="export"]')
        with download.value.path().open("rb") as file:
            return load_workbook(file)

    card=loc(".focusCard")
    expect(card).to_be_visible()
    assert "Site plan resubmission" in card.inner_text()
    if not mobile:
        assert "4 overdue items" in card.inner_text()
        assert "3 people involved" in card.inner_text()
    for name,reason in [("Tomas Lindqvist","1 waiting"),("Bianca Rossi","1 invalid")]:
        row=loc(".personRow").filter(has_text=name)
        expect(row).to_contain_text("1 included")
        expect(row).to_contain_text(reason)
    hit(card)
    expect(loc(".depLead")).to_be_visible()
    expect(loc(".depHead")).to_be_visible()
    expect(loc(".depLead")).to_contain_text("4 overdue")
    expect(loc(".depHead")).to_contain_text("3 people")
    expect(loc(".depHead")).to_contain_text("3 ready")
    expect(loc(".branch")).to_have_count(3)
    for person,ids in [("Avery Stone",["OI-001","OI-002"]),("Liam Gauthier",["OI-015"]),("Colette Baird",["OI-024"])]:
        branch=loc(".branch").filter(has_text=person)
        assert sorted(re.findall(r"OI-\d{3}",branch.inner_text())) == ids
    passed("four overdue site plan inputs, three contacts and exact register IDs")

    hit('.depFoot [data-action="dependencyRows"]')
    expect(loc("#rows tr")).to_have_count(4)
    assert record_ids("#rows")==["OI-001","OI-002","OI-015","OI-024"]
    hit(loc("#rows tr").filter(has_text="OI-001").locator('[data-action="item"]'))
    hit('#dialog [data-action="impact"]')
    expect(loc(".branchRow")).to_have_count(4)
    hit('#dialog [aria-label="Close"]')
    passed("dependency to source rows to item detail and back")

    tab(2)
    loc("#itemFilter").select_option("issues")
    expect(loc("#rows tr")).to_have_count(5)
    hit(loc("#rows tr").filter(has_text="OI-020").locator('[data-action="fix"]'))
    expect(loc(".repair")).to_contain_text("2 register rows")
    address="felix@qa.example"
    loc("#correctEmail").fill(address)
    loc("#correctdue").fill("2026-12-28")
    hit('#dialog [data-action="correct"]')
    expect(loc("#rows tr")).to_have_count(3)
    current=state(page)
    assert current["counts"]["overdue"]==25 and current["counts"]["ready_groups"]==12
    assert group(current,"Felix Arsenault")["items"]==["OI-019","OI-020"]
    fixed=exported()
    assert fixed["Register"]["H20"].value==fixed["Register"]["H21"].value==fixed["Contacts"]["D10"].value==address
    assert fixed["Register"]["K21"].value.date().isoformat()=="2026-12-28"
    passed("user-entered email and date fix all matching cells in exported Excel")
    hit('.topbar [data-action="undo"]')
    expect(loc("#rows tr")).to_have_count(5)
    reverted=exported()
    assert all(reverted[sheet][cell].value is None for sheet,cell in [
        ("Register","H20"),("Register","H21"),("Register","K21"),("Contacts","D10")])
    assert list(reverted['Chaseboard review'].values)[-1][0]=="Undo correction"
    passed("undo correction restores blank source cells and records the reversal")

    for name,omitted,included,why in [
            ("Tomas Lindqvist","OI-006","OI-005","3 Jan 2027"),
            ("Bianca Rossi","OI-032","OI-031","Requested date is after due date")]:
        tab(0)
        hit(loc(".personRow").filter(has_text=name).locator(".stageAction"))
        expect(loc(".coverage .excluded")).to_contain_text(omitted)
        expect(loc(".coverage .excluded")).to_contain_text(why)
        hit('#composer [data-action="generate"]')
        expect(loc("#draftBody")).to_be_editable()
        draft=loc("#draftBody").input_value()
        assert included in draft and omitted not in draft
    passed("Tomas and Bianca see only eligible items, excluded items have reasons")

    tab(0)
    hit(".focusCard")
    hit(loc(".branch").filter(has_text="Avery Stone").locator('[data-action="jump"]'))
    expect(loc(".coverageRule")).to_contain_text("4 items")
    loc("#sender").select_option("Dana Kessler")
    hit('#composer [data-action="generate"]')
    expect(loc("#draftBody")).to_be_editable()
    before=state(page)
    hit('#composer [data-action="reply"]')
    statements=[
        ("The servicing brief is delayed.","delayed","OI-003"),
        ("I have attached the revised grading plan.","reported_received","OI-002"),
        ("I will send the fee proposal on Friday.","promised","OI-004"),
    ]
    loc("#replyText").fill(" ".join(t[0] for t in statements))
    hit('#dialog [data-action="analyze"]')
    expect(loc(".matchRow")).to_have_count(3)
    for text,intent,item_id in statements:
        row=loc(".matchRow."+intent)
        expect(row).to_contain_text(text)
        expect(row).to_contain_text(item_id)
    expect(loc('#dialog [data-action="verifyReport"]')).to_have_count(1)
    assert state(page)==before
    passed("one reply matched to three separate items without changing the register")

    hit('.matchRow.reported_received [data-action="verifyReport"]')
    expect(loc('#dialog [data-action="receive"]')).to_be_disabled()
    expect(loc("#dialog")).to_contain_text("Revised grading plan")
    assert state(page)==before
    hit('#dialog [data-action="backReply"]')
    expect(loc("#replyText")).to_have_value(" ".join(t[0] for t in statements))
    expect(loc(".matchRow")).to_have_count(3)
    hit('#dialog [data-action="evidence"]')
    result = page.request.get(page.url.rstrip("/") + "/api/evaluate").json()
    assert result["total"] == 40
    study = result["comments"]
    assert not study["exposed_regression"] and result["floor_plan"]["exposed_regression"]
    assert study["total"] == 80 and study["matches_frozen"]
    expect(loc(".quality").nth(0)).to_contain_text(f"{study['model']['correct']} / 80")
    expect(loc(".studyLimit")).to_be_visible()
    expect(loc("#dialog")).to_contain_text("previously seen")
    hit(".regression summary")
    expect(loc(".regression .quality").nth(0)).to_contain_text(f"{result['model']['correct']} / 40")
    hit(".regression summary")
    hit('#dialog [data-action="backReply"]')
    expect(loc("#replyText")).to_have_value(" ".join(t[0] for t in statements))
    expect(loc(".matchRow")).to_have_count(3)
    hit('.matchRow.reported_received [data-action="verifyReport"]')
    expect(loc('#dialog [data-action="receive"]')).to_be_disabled()
    assert state(page)==before
    passed("leaving a file open and inspecting test results preserve the reply and all three matches")
    hit('#verifiedFile')
    hit('#dialog [data-action="receive"]')
    expect(loc(".receipt")).to_contain_text("OI-002 received")
    expect(loc(".balance")).to_contain_text("24 → 23")
    expect(loc(".afterReceipt")).to_contain_text("3 eligible items")
    expect(loc(".afterReceipt")).to_contain_text("3 open inputs remaining")
    current=group(state(page),"Avery Stone")
    assert current["items"]==["OI-001","OI-003","OI-004"] and current["draft"] is None
    hit('.afterReceipt [data-action="impact"]')
    expect(loc(".depLead")).to_contain_text("3 overdue")
    expect(loc(".depHead")).to_contain_text("3 people")
    assert record_ids(".branches")==["OI-001","OI-015","OI-024"]
    passed("verified receipt updates overdue count, remaining items and dependency")
    hit('#dialog [aria-label="Close"]')
    hit('.receipt [data-action="undo"]')
    expect(loc("#draftBody")).to_have_value(group(before,"Avery Stone")["draft"]["body"])
    after=state(page)
    for field in ["items","groups","counts"]:
        assert after[field]==before[field]
    tab(0)
    hit(card)
    expect(loc(".depLead")).to_contain_text("4 overdue")
    expect(loc(".branchRow")).to_have_count(4)
    passed("undo receipt restores exact prior draft, all four inputs and all other rows")


def run():
    failures=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("PATRY_CHROMIUM") or None,headless=True)
        try:
            for mobile in (False,True):
                try:
                    with fixture(browser,mobile) as page:
                        trial(page,mobile)
                except Exception:
                    traceback.print_exc()
                    failures.append("phone" if mobile else "desktop")
        finally:
            browser.close()
    if failures:
        raise SystemExit("Failed dependency trials on " + ", ".join(failures))


if __name__=="__main__":
    run()
