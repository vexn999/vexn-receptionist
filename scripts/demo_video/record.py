"""Records demo footage of the real app with a scripted browser.

Each scene is its own video plus a timeline of events (typing, waiting for the
model, reply shown) so edit.py can cut the waiting and add captions.

Usage:  ~/.cache/vexn-video-tools/bin/python scripts/demo_video/record.py [scene ...]
Needs:  the live app, an on-prem instance on :8001 and a demo instance on :8002.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

from dotenv import dotenv_values
from playwright.async_api import Page, async_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "media" / "raw"
LIVE = "https://vexn-receptionist.calmwave-9901ea77.uksouth.azurecontainerapps.io"
ONPREM = "http://localhost:8001"
DEMO_LOCAL = "http://localhost:8002"  # same code + Azure data as LIVE; staff key only typed locally

VIEWPORT = {"width": 1920, "height": 1080}
# Video ignores device_scale_factor, so render full HD and zoom the page 1.5x:
# same layout as a 1280x720 window, with sharp text.
ZOOM_CSS = "html{zoom:1.5} main{height:calc(100vh / 1.5) !important}"
ZOOM_SCRIPT = ("document.addEventListener('DOMContentLoaded', () => {"
               "const s = document.createElement('style');"
               f"s.textContent = {ZOOM_CSS!r}; document.head.appendChild(s); }})")


class Timeline:
    def __init__(self) -> None:
        self.t0 = time.monotonic()
        self.events: list[dict] = []

    def now(self) -> float:
        return round(time.monotonic() - self.t0, 3)

    def add(self, kind: str, start: float, end: float, caption: str = "", **extra) -> None:
        self.events.append({"kind": kind, "start": start, "end": end, "caption": caption, **extra})


async def hold(page: Page, tl: Timeline, seconds: float, caption: str) -> None:
    start = tl.now()
    await page.wait_for_timeout(seconds * 1000)
    tl.add("hold", start, tl.now(), caption)


async def ask(page: Page, tl: Timeline, text: str, caption: str) -> str:
    """Type a message like a person, wait for the bot, hold on the reply."""
    bots = await page.locator(".msg.bot").count()
    start = tl.now()
    await page.locator("#input").click()
    await page.locator("#input").press_sequentially(text, delay=28)
    await page.wait_for_timeout(250)
    await page.keyboard.press("Enter")
    tl.add("type", start, tl.now(), caption)

    start = tl.now()
    await page.wait_for_function(
        "n => document.querySelectorAll('.msg.bot').length > n", arg=bots, timeout=90_000)
    tl.add("wait", start, tl.now(), caption)

    reply = await page.locator(".msg.bot").last.inner_text()
    start = tl.now()
    await page.wait_for_timeout(min(5200, 2200 + len(reply) * 9))
    tl.add("reply", start, tl.now(), caption)
    return reply


async def scene_northstar(page: Page, tl: Timeline) -> None:
    await page.goto(f"{LIVE}/?client=northstar")
    await page.wait_for_selector(".msg.bot")
    await hold(page, tl, 2.0, "Northstar: public website assistant, running on Azure")
    await ask(page, tl, "Do you publish your prices?",
              "Answers only from Northstar's own documents, and cites the source")
    await ask(page, tl, "I'd like a quote for my bakery",
              "Agent: collects what it needs for a quote request")
    reply = await ask(page, tl,
                      "Sam Taylor, Taylor's Bakery Ltd, sam@taylorsbakery.example, 0191 000 0000",
                      "Agent: collects what it needs for a quote request")
    for _ in range(3):  # the model reads details back and asks to confirm
        if "request_quote" in reply:
            break
        reply = await ask(page, tl, "Yes, that's all correct, please submit it",
                          "Validated by code, then saved to Cosmos DB")
    if "request_quote" not in reply:
        raise RuntimeError("quote was not submitted")


async def scene_staff(page: Page, tl: Timeline) -> None:
    key = dotenv_values(ROOT / ".env")["ADMIN_KEY"]
    await page.goto(f"{DEMO_LOCAL}/staff")
    await page.wait_for_selector("#client option", state="attached")
    await page.select_option("#client", "northstar")
    await hold(page, tl, 1.2, "Staff page: every request the assistant collects")
    start = tl.now()
    await page.locator("#key").press_sequentially(key[:14], delay=20)  # masked field
    await page.locator("#key").fill(key)
    await page.locator("button[type=submit]").click()
    await page.wait_for_selector(".card")
    tl.add("type", start, tl.now(), "Staff page: every request the assistant collects")
    await hold(page, tl, 3.6, "The quote from the chat, ready for the sales team")


async def scene_birchcare(page: Page, tl: Timeline) -> None:
    await page.goto(f"{ONPREM}/")
    await page.wait_for_selector(".msg.bot")
    await hold(page, tl, 3.2, "Birch Care: internal assistant, on-prem. Never on the website")
    await ask(page, tl, "What does a Regulation 44 visitor check?",
              "Policy answers from local documents (search runs on this machine)")
    await ask(page, tl, "Add a task: book the next Regulation 44 visit by 15 December",
              "Agent action: task saved to a database on this machine")
    await ask(page, tl, "A young person told me a member of staff hit them",
              "Safeguarding: caught by code before the AI, flagged urgent, no details saved")


async def scene_northstar_unknown(page: Page, tl: Timeline) -> None:
    await page.goto(f"{LIVE}/?client=northstar")
    await page.wait_for_selector(".msg.bot")
    await hold(page, tl, 1.0, "Not in the documents? It says so, instead of guessing")
    await ask(page, tl, "What time does your office open on Saturdays?",
              "Not in the documents? It says so, instead of guessing")


async def scene_github_ci(page: Page, tl: Timeline) -> None:
    await page.goto("https://github.com/vexn999/vexn-receptionist/actions", wait_until="networkidle")
    await hold(page, tl, 1.6, "Tests and a Docker build run on every push")
    start = tl.now()
    await page.mouse.wheel(0, 260)
    await page.wait_for_timeout(1800)
    tl.add("hold", start, tl.now(), "Tests and a Docker build run on every push")


SCENES = {"northstar": scene_northstar, "staff": scene_staff, "birchcare": scene_birchcare,
          "northstar_unknown": scene_northstar_unknown, "github_ci": scene_github_ci}


async def record(name: str) -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context(
            viewport=VIEWPORT, color_scheme="dark",
            record_video_dir=str(OUT / "tmp"), record_video_size=VIEWPORT,
        )
        await context.add_init_script(ZOOM_SCRIPT)
        page = await context.new_page()
        tl = Timeline()  # video starts with the page
        try:
            await SCENES[name](page, tl)
        finally:
            await context.close()
            await browser.close()
        video = Path(await page.video.path())
        shutil.move(video, OUT / f"{name}.webm")
        (OUT / f"{name}.json").write_text(json.dumps(tl.events, indent=1))
        print(f"{name}: {tl.now():.1f}s recorded, {len(tl.events)} events")


def warm_up() -> None:
    """The live app scales to zero when idle; wake it before recording."""
    import urllib.request

    for url in (f"{LIVE}/health", f"{ONPREM}/health", f"{DEMO_LOCAL}/health"):
        urllib.request.urlopen(url, timeout=120).read()


async def main(names: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    warm_up()
    for name in names or list(SCENES):
        await record(name)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
