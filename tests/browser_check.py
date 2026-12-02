#!/usr/bin/env python3
"""Browser (Chromium via Playwright) verification of the HeatGuard UI.

The real backend.py runs in-process, but Gemini is replaced by a FAKE client that picks a
canned response from the prompt type. So this verifies frontend<->backend wiring, rendering,
loading and error states - NOT real Gemini output. Screenshots go to docs/evidence/browser/.

    pip install playwright && playwright install chromium
    python tests/browser_check.py
"""
import json
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
os.environ["GEMINI_API_KEY"] = "test-only-gemini-key-not-valid"
os.environ["GEMINI_MODEL"] = "fake-model"
os.environ["GEMINI_MAX_RETRIES"] = "0"
import ai_service as ai  # noqa: E402
import backend  # noqa: E402
from helpers import SDKError, good_adaptation, good_generation, good_review  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ai._ENV_LOADED = True
SHOTS = ROOT / "docs" / "evidence" / "browser"; SHOTS.mkdir(parents=True, exist_ok=True)
MODE = {"fail": None, "delay": 0}


class SmartModels:
    def generate_content(self, model, contents, config):
        import time
        time.sleep(MODE["delay"])
        if MODE["fail"]:
            raise MODE["fail"]
        class R: pass
        r = R()
        if "Adapt this heat-safety advisory" in contents:
            r.text = good_adaptation()
        elif "Review for invented" in contents:
            r.text = good_review("REJECT", overall_review="Advisory invents facts.",
                                 unsupported_claims=[{"claim": "45°C", "category": "temperature", "explanation": "Not in forecast."}],
                                 recommended_corrections=["Remove 45°C."], justification="Invented temperature.")
        else:
            r.text = good_generation()
        return r

    def get(self, model):
        return {"name": model}


class SmartClient:
    models = SmartModels()


ai.set_client_for_tests(SmartClient())
server = backend.make_server("127.0.0.1", 0)
base = f"http://127.0.0.1:{server.server_address[1]}"
threading.Thread(target=server.serve_forever, daemon=True).start()

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1280, "height": 1000}, permissions=["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    js_errors, bad_requests = [], []
    page.on("pageerror", lambda e: js_errors.append(str(e)))
    page.on("requestfailed", lambda r: bad_requests.append(r.url))
    api_log = []
    page.on("response", lambda r: api_log.append((r.request.method, r.url.replace(base, ""), r.status)) if "/api/" in r.url else None)

    page.goto(base)
    page.wait_for_function("document.getElementById('case').options.length > 1")
    check("page loads, title", "HeatGuard" in page.title())
    check("5 sample cases + custom loaded", page.locator("#case option").count() == 6)
    audiences = page.locator("#audience option").all_inner_texts()
    check("audience list has students/administrators/public",
          {"students", "campus administrators", "general public"} <= set(audiences), str(audiences))
    page.wait_for_function("!document.getElementById('aistatus').textContent.startsWith('Checking')")
    check("status line shows key configured", "configured" in page.inner_text("#aistatus"), page.inner_text("#aistatus"))
    check("status line does not leak key", "AIza" not in page.content())
    page.click("#testconn")
    page.wait_for_function("document.getElementById('aistatus').textContent.includes('Connected')")
    check("Test connection works", True)

    # sample case fills form
    page.select_option("#case", "case_02")
    check("sample case fills form", "heat wave" in page.input_value("#forecast") and page.input_value("#audience") == "students")

    # empty forecast -> validation error
    page.click("#clear")
    page.click("#gen")
    page.wait_for_function("document.getElementById('err').textContent.length > 0")
    check("empty forecast shows readable error", "Forecast text is required" in page.inner_text("#err"))

    # Module 1 with loading state
    page.fill("#forecast", "Hot and dry conditions are expected during the afternoon.")
    MODE["delay"] = 0.8
    page.click("#gen")
    page.wait_for_selector("#gen .spin")
    check("loading spinner shown", True)
    check("buttons disabled while loading", page.is_disabled("#adapt") and page.is_disabled("#review"))
    page.wait_for_function("document.getElementById('advisory').value.length > 0")
    MODE["delay"] = 0
    out = page.input_value("#advisory")
    check("Module 1 fills advisory (4 sections)", "1. Advisory headline" in out and "4. Missing/uncertain information" in out)
    check("Gemini tag with model shown", "fake-model" in page.inner_text("#advtag"))
    check("validation panel shown", "Python validation checks" in page.inner_text("#validation"))
    check("buttons re-enabled after load", not page.is_disabled("#gen") and not page.is_disabled("#adapt"))
    page.screenshot(path=str(SHOTS / "1_generate.png"), full_page=True)

    # copy advisory
    page.click("#copyadv")
    check("Copy advisory copies to clipboard", page.evaluate("navigator.clipboard.readText()") == out)

    # Module 2
    page.select_option("#audience", "students")
    page.click("#adapt")
    page.wait_for_function("document.getElementById('advtitle').textContent.startsWith('Adapted')")
    check("Module 2 adapts for students", "students" in page.inner_text("#advtitle") and "Heat advisory for students" in page.input_value("#advisory"))
    page.select_option("#audience", "campus administrators")
    page.click("#adapt")
    page.wait_for_function("document.getElementById('advtitle').textContent.includes('campus administrators')")
    check("Module 2 adapts for campus administrators", True)
    page.screenshot(path=str(SHOTS / "2_adapt.png"), full_page=True)

    # Module 3
    page.fill("#advisory", "45°C tomorrow in Hyderabad; official red alert issued.")
    check("editing text clears stale Gemini label and validation",
          page.inner_text("#advtag") == "" and page.inner_text("#validation") == "" and "edited" in page.inner_text("#advtitle"))
    page.click("#review")
    page.wait_for_selector("#reviewcard:not([hidden])")
    check("Module 3 shows REJECT badge", page.inner_text(".verdict") == "REJECT")
    rtxt = page.inner_text("#reviewout")
    check("review shows Gemini claims + rule checks + corrections",
          "Unsupported claims" in rtxt and "Python rule-based checks" in rtxt and "Remove 45°C." in rtxt)
    check("review lists the four Python-detected invented facts",
          all(w in rtxt for w in ("Temperature(s) not in", "Date/time", "Location(s)", "Output claims alert level red")), rtxt[:200])
    page.click("#copyrev")
    check("Copy review works", "REJECT" in page.evaluate("navigator.clipboard.readText()"))
    page.screenshot(path=str(SHOTS / "3_review.png"), full_page=True)

    # error handling in UI: Gemini rate limit, then missing text
    MODE["fail"] = SDKError(429, "RESOURCE_EXHAUSTED")
    page.click("#gen")
    page.wait_for_function("document.getElementById('err').textContent.includes('rate limit')")
    check("rate limit shown as readable error, advisory not overwritten", "45°C" in page.input_value("#advisory"))
    page.click("#review")
    page.wait_for_function("document.getElementById('reviewout').innerText.includes('Python rules only')")
    check("review degrades to explicit 'Python rules only'",
          "Python rules only" in page.inner_text("#reviewout") and "Gemini review unavailable" in page.inner_text("#reviewout"))
    MODE["fail"] = None
    page.fill("#advisory", "")
    page.click("#adapt")
    page.wait_for_function("document.getElementById('err2').textContent.length > 0")
    check("adapt without advisory shows error", "existing advisory" in page.inner_text("#err2"))

    # offline mock
    page.click("summary")
    page.click("#mock")
    page.wait_for_selector("#mockcard:not([hidden])")
    check("offline mock labelled as not a model result", "not a model result" in page.inner_text("#mockout"))

    # clear
    page.click("#clear")
    check("Clear resets form and panels", page.input_value("#forecast") == "" and page.input_value("#advisory") == "" and page.is_hidden("#reviewcard"))

    # mobile layout
    page.set_viewport_size({"width": 390, "height": 800})
    check("no horizontal scroll on mobile", page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))

    check("no JavaScript errors", not js_errors, str(js_errors))
    check("no failed network requests", not bad_requests, str(bad_requests))
    bad = [a for a in api_log if a[2] >= 500]
    check("no 5xx from backend except simulated 502/429", not [a for a in bad if a[2] == 500])
    browser.close()

server.shutdown()
failed = [r for r in results if not r[1]]
print(f"\n{len(results) - len(failed)}/{len(results)} browser checks passed")
json.dump([{"check": n, "passed": ok} for n, ok, _ in results], open(SHOTS / "browser_check_results.json", "w"), indent=1)
sys.exit(1 if failed else 0)
