# Stagehand (Browserbase) — open-source browser agent on Playwright

Companion lab for the Network Technician video: https://youtu.be/vnsuU8TuRjA

- Upstream project: https://github.com/browserbase/stagehand
- Upstream source copy: `upstream/stagehand/` (copied from https://github.com/browserbase/stagehand at commit `a64ed2a87f4128a918f8ab2dca6f59f0c5aed1a7`; tag @browserbasehq/stagehand@4.5.0)
- Pinned ref: `a64ed2a87f4128a918f8ab2dca6f59f0c5aed1a7`

## What the demo does

A browser agent drives a real web browser with a language model, the way a person would: it looks at the page, clicks and types, and reads what comes back. In this hands-on walkthrough we use Stagehand, an open-source browser-automation framework built on Playwright, to do a very network-engineering chore end to end against a device that only has a web console.

The whole demo is local and lab only. We serve a mock branch-firewall web console ourselves on a loopback address, the browser runs headless on this machine, all data is synthetic, and every address is a documentation range (RFC 5737). No real or third-party site is ever driven, and the agent is strictly read-only.

You will watch the headless browser's own screen as the agent logs in with lab credentials (filled through Playwright so they never reach the model), opens the interface table and the ARP table, and uses schema-based extraction to pull clean, structured rows off each page. It then writes both tables straight to CSV. Stagehand's three building blocks are shown throughout: observe (find an element, return a selector), act (perform an instruction), and extract (return schema-validated data). The same pattern works for any device or tool that only offers a web GUI and no clean API.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Node (used v24.22). `npm install @browserbasehq/stagehand zod` then `npx playwright install chromium` (downloads a headless-shell Chromium to ~/.cache/ms-playwright). A system google-chrome is also present but Playwright's own Chromium is what LOCAL uses by default.
- An LLM: `OPENAI_API_KEY`; model string is namespaced, e.g. `openai/gpt-4.1` (also anthropic/, google/, groq/, cerebras/).
- Package is ESM: set `"type":"module"` in package.json; import `zod/v4`.

### Install steps (as used in the demo)

**v4 API (changed from the older Playwright-page style — IMPORTANT)**

```js
import { localBrowser, Stagehand } from "@browserbasehq/stagehand";
import { z } from "zod/v4";
const browser = await localBrowser.launch({ userDataDir: "./browser-data", headless: true });
const sh = await Stagehand.create({ browser, model: { modelName: "openai/gpt-4.1", apiKey: process.env.OPENAI_API_KEY } });
const [page] = await browser.context.pages();   // page.goto / page.screenshot / page.locator / page.url (page.url() is ASYNC)
await page.setViewportSize(1600, 900);           // positional args (NOT an object)
await page.goto("http://127.0.0.1:8099/login");
const { data: u } = await sh.observe("the username text input field");
await page.locator(u[0].selector).fill("labadmin");   // secret stays out of the model
await sh.act("click the Log in button");
const { data } = await sh.extract("extract every row of the interface table", z.object({ interfaces: z.array(z.object({ interface:z.string(), status:z.string(), ip:z.string(), speed:z.string(), duplex:z.string(), description:z.string() })) }));
await sh.close(); await browser.close();
```
- `page.screenshot()` returns a `Uint8Array` (write `Buffer.from(bytes)`); there is no `{path}` convenience.
- Older tutorials use `new Stagehand({env:"LOCAL", modelName, modelClientOptions}).init()` + `stagehand.page.act/extract`. v4 removed that: use `Stagehand.create({browser, model})` and call `act/observe/extract` on the **instance**, navigation on the **page**. `browser.cdpUrl` is exposed for local, so you can also attach Playwright `connect_over_cdp` for extra recording.

### Versions recorded

- Upstream: `a64ed2a87f4128a918f8ab2dca6f59f0c5aed1a7` (tag @browserbasehq/stagehand@4.5.0)
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Lab (network-engineer angle, loopback only)**

- `lab/mock_gui.py` (stdlib `http.server`, no deps): a MOCK branch-firewall web console "LAB-FW1" on `127.0.0.1:8099` — light theme, cookie login (`labadmin` / `Lab-Admin-123`), an Interface table and an ARP table. 100% synthetic; RFC5737 doc IPs (192.0.2/198.51.100/203.0.113) and made-up 52:54:00 MACs. Not a real device, not connected to anything.
- `stagehand/run_demo.mjs`: launches Stagehand LOCAL + headless, logs in (observe→locator.fill→act), reads the interface table and ARP table with `extract` (schema-validated), and writes `out/interfaces.csv` (6 rows) + `out/arp.csv` (6 rows). Read-only: only clicks and reads.
- Recording: captured the headless browser's own screen with `page.screenshot()` at each phase (login page → creds filled → dashboard → interface table → ARP table), then composited each 1600x900 shot into a 1920x1080 light "browser window" frame (chrome bar + loopback URL) via `composite.py` for the video. Light backgrounds throughout.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/stagehand/`: copy of the upstream repository (no `.git`) at `a64ed2a87f4128a918f8ab2dca6f59f0c5aed1a7`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `stagehand/packages/integrations/core/conformance/cases/run.json`
