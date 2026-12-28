"""Uses the app in a real browser like a person would, with a pretend AI team. Fails on any error in the browser."""

import os
import re
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import Error, expect, sync_playwright
from test_server import PROMPT, app_for

ROOM = "a sofa, a lamp and a bookshelf with four shelves"
# Finds buttons or links in one row that touch each other.
TOUCHING = """() => ['header > *', 'nav > *', '.row > *', '.tools > *:not([hidden])'].filter((group) => {
  const boxes = [...document.querySelectorAll(group)].map((e) => e.getBoundingClientRect()).filter((b) => b.width);
  return boxes.some((b, i) => i && b.top < boxes[i - 1].bottom && b.left - boxes[i - 1].right < 3);
})"""
expect.set_options(timeout=30_000)
LOCAL = "/opt/pw-browsers/chromium"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            made = p.chromium.launch(
                executable_path=os.environ.get("CHROMIUM") or (LOCAL if Path(LOCAL).exists() else None),
                args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"],
            )
        except Error as error:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"no browser, run: uv run playwright install chromium ({str(error)[:80]})")
        yield made
        made.close()


@pytest.fixture
def address(tmp_path):
    server = uvicorn.Server(uvicorn.Config(app_for(tmp_path), host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


def open_page(browser, address, **more):
    context = browser.new_context(accept_downloads=True, **more)
    page, problems = context.new_page(), []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("dialog", lambda d: problems.append(f"a dialog opened: {d.message}"))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: problems.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.set_default_timeout(30_000)
    page.goto(address)
    return page, problems


@pytest.fixture
def page(browser, address):
    made, problems = open_page(browser, address)
    yield made
    made.context.close()
    assert not problems, problems


def build(page, prompt):
    page.fill("#prompt", prompt)
    page.click("#build")
    page.wait_for_url(re.compile("#/scenes/"))


def passed(page):
    expect(page.locator("#status")).to_have_text("Every check passed", timeout=60_000)


def test_build_see_and_download(page):
    expect(page.locator("#build")).to_be_disabled()
    build(page, PROMPT)
    passed(page)
    expect(page.locator("canvas")).to_have_attribute("data-parts", "base cube")
    expect(page.locator(".tab-body")).to_contain_text("<img src=x onerror=alert(1)> is only text")
    for tab, wanted in {"checks": "Pass", "steps": "Planner", "calls": "qwen/"}.items():
        page.click(f"#tab-{tab}")
        expect(page.locator("#results li").first).to_be_visible()
        expect(page.locator("#results")).to_contain_text(wanted)
    page.click("#tab-images")
    page.locator(".round button").first.click()
    expect(page.locator("dialog.picture img")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("dialog.picture")).to_have_count(0)
    with page.expect_download() as download:
        page.click("#download")
    assert download.value.suggested_filename.endswith("scene.stl") and Path(download.value.path()).stat().st_size > 84


def test_look_at_the_scene(page):
    build(page, PROMPT)
    passed(page)
    canvas = page.locator("canvas")
    expect(canvas).to_have_attribute("data-parts", "base cube")
    seen = [canvas.screenshot()]

    def changed(action):
        action()
        page.wait_for_timeout(900)
        seen.append(canvas.screenshot())
        assert seen[-1] != seen[-2]

    changed(lambda: page.get_by_role("button", name="Top", exact=True).click())
    changed(lambda: page.get_by_role("button", name="3D", exact=True).click())
    changed(lambda: page.click("#look-inside"))
    changed(lambda: page.fill("#cut", "70"))
    changed(lambda: page.click("#look-inside"))
    changed(lambda: page.click("#see-cube"))
    expect(page.locator("#see-cube")).to_have_attribute("aria-label", "Show Cube")
    changed(lambda: page.click("#see-cube"))
    changed(lambda: (canvas.focus(), page.keyboard.press("ArrowLeft")))
    changed(lambda: page.click("#pick-cube"))
    expect(page.locator(".picked")).to_have_text("Cube")
    expect(page.locator(".sizes span")).to_have_text(["20 mm", "20 mm", "20 mm"])
    page.click("#final-file")
    expect(page.locator(".sizes span")).to_have_count(0)
    expect(canvas).to_have_attribute("data-parts", "scene")


def test_options_and_fault(page):
    page.get_by_role("button", name="Options").click()
    page.fill("#scene-name", "torn_cube")
    page.select_option("#fault", "tear")
    page.fill("#max-steps", "20")
    build(page, PROMPT)
    assert page.url.endswith("#/scenes/torn_cube")
    passed(page)
    expect(page.locator("#results")).to_contain_text("Broken on purpose: tear a hole in a mesh")


def test_stop_and_resume(page, monkeypatch):
    monkeypatch.setenv("FAKE_DELAY", "0.7")
    build(page, PROMPT)
    expect(page.locator(".team li.on")).to_have_count(1)
    expect(page.locator(".team li.done").first).to_contain_text("Planner")
    page.click("#tab-steps")
    expect(page.locator("#step-list li").first).to_be_visible()
    page.click("#stop")
    expect(page.locator("#status")).to_have_text("Paused")
    monkeypatch.setenv("FAKE_DELAY", "0")
    page.fill("#resume-cost", "0.05")
    page.click("#resume")
    passed(page)


def test_change_a_scene(page):
    build(page, ROOM)
    passed(page)
    page.fill("#change", "move the lamp to the other side of the sofa, bookshelf 10 mm taller")
    page.keyboard.press("Enter")
    expect(page.locator(".panel-head")).to_contain_text("Change: move the lamp")
    passed(page)
    sizes = page.evaluate("[...document.querySelectorAll('.part .name span')].map((e) => e.textContent)")
    assert any("70 mm" in size for size in sizes), sizes  # The bookshelf really is taller.
    expect(page.locator(".part", has_text="Sofa")).to_contain_text("same file as before")
    expect(page.locator(".part", has_text="Bookshelf")).to_contain_text("changed")
    page.get_by_role("link", name="See the scene before").click()
    expect(page.locator(".panel-head")).not_to_contain_text("Change:")


def test_a_question_gets_an_answer_and_no_scene(page):
    page.fill("#prompt", "What is the capital of France?")
    page.click("#build")
    expect(page.locator("#status")).to_have_text("Nothing was built")
    expect(page.locator("#answer")).to_contain_text("only builds 3D scenes")
    expect(page.locator(".change")).to_be_hidden()
    page.click("text=Describe a scene")
    expect(page.locator("#prompt")).to_be_visible()


def test_settings_close_when_the_page_changes(page):
    page.click("#open-settings")
    expect(page.locator("#settings")).to_be_visible()
    page.evaluate("location.hash = '#/comparison'")
    expect(page.locator("#settings")).to_be_hidden()


def test_what_fails_is_shown(page):
    page.get_by_role("button", name="Options").click()
    page.fill("#max-steps", "2")
    build(page, PROMPT)
    expect(page.locator("#status")).to_have_text("Finished with open problems", timeout=60_000)
    expect(page.locator("#results")).to_contain_text("Still wrong")


def test_start_page_settings_and_comparison(page):
    expect(page.locator(".start")).to_contain_text("Add your OpenRouter key")
    page.get_by_role("button", name="Try an example").click()
    page.locator("#examples button").nth(7).click()
    expect(page.locator(".notice", has_text="This changes")).to_contain_text("prompt_4_living_room")
    page.get_by_role("button", name="Build a new scene instead").click()
    page.locator("#open-settings").click()
    page.get_by_role("button", name="Test the sandbox").click()
    expect(page.locator("#sandbox-result")).to_contain_text("Safe. fake stopped every test attack.")
    page.get_by_role("button", name="Done").click()
    build(page, "a cube")
    passed(page)
    page.get_by_role("link", name="Scenes").click()
    expect(page.locator(".frame img")).to_have_attribute("src", re.compile("^blob:"))
    expect(page.locator(".show canvas.on")).to_be_visible()
    expect(page.locator(".caption")).to_contain_text("Open the finished scene")
    page.fill("#search", "zebra")
    expect(page.locator(".grid")).to_contain_text("No scene matches")
    page.fill("#search", "cube")
    expect(page.locator(".tile")).to_have_count(1)
    page.get_by_role("link", name="Comparison").click()
    expect(page.locator("h1")).to_have_text("One model did as well as the team.")
    expect(page.locator(".gate")).to_have_count(9)
    expect(page.locator("tbody tr")).to_have_count(6)


@pytest.mark.parametrize("font", ["", "DejaVu Sans"])  # The second one is very wide.
@pytest.mark.parametrize(("scheme", "width"), [("light", 320), ("dark", 390)])
def test_a_phone_never_scrolls_sideways(browser, address, scheme, width, font):
    page, problems = open_page(browser, address, viewport={"width": width, "height": 640}, color_scheme=scheme)
    build(page, "a cube")
    passed(page)
    page.wait_for_timeout(300)
    page.evaluate("font => { document.body.style.fontFamily = font }", font)
    here = page.url
    for place in (here, f"{address}/#/", f"{address}/#/comparison"):
        page.goto(place)
        page.wait_for_timeout(500)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), place
        assert not page.evaluate(TOUCHING), place
    page.context.close()
    assert not problems, problems
