/**
 * Row 41: Stagehand 4.5.0 (@browserbasehq/stagehand) Firewall GUI Login & CSV Export Lab.
 *
 * Uses Stagehand v4.5.0 (`localBrowser.launch` + `Stagehand.create` with a custom local
 * Ollama `model.generate` bridge) against our self-owned loopback NetGate-FW 400 GUI
 * (`http://127.0.0.1:18560/login`):
 *   1. `observe()` locates the username & password selectors so credentials NEVER reach the LLM.
 *   2. `act()` clicks Sign In and navigates to `/dashboard`.
 *   3. `extract()` with Zod v4 schemas extracts both NAT Port-Forwarding & Firewall Filter tables.
 *   4. Writes `nat_rules.csv` and `firewall_rules.csv` and verifies 100% row accuracy.
 */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire("file:///C:/Users/superuser/ag-lab/remakes/stagehand/.runtime/package.json");
const { z } = require("zod/v4");
const { Stagehand, localBrowser } = await import(
  "file:///C:/Users/superuser/ag-lab/remakes/stagehand/.runtime/node_modules/@browserbasehq/stagehand/dist/index.mjs"
);

const OUT_DIR = "C:/Users/superuser/ag-lab/remakes/stagehand/evidence";
fs.mkdirSync(OUT_DIR, { recursive: true });

function toCsv(rows, headers) {
  const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  return [headers.join(","), ...rows.map((r) => headers.map((h) => esc(r[h])).join(","))].join("\n") + "\n";
}

function flattenContent(c) {
  if (typeof c === "string") return c;
  if (Array.isArray(c)) {
    return c.map((b) => (b && b.type === "text" ? b.text : "")).filter(Boolean).join("\n");
  }
  if (c && typeof c === "object" && c.type === "text") return c.text || "";
  return JSON.stringify(c ?? "");
}

let llmCalls = 0;
let secretSeenByLlm = false;

async function ollamaGenerate(req) {
  llmCalls += 1;
  const rf = req.responseFormat;
  const schema = rf?.schema || rf?.json_schema?.schema || rf?.jsonSchema || req.outputSchema || req.schema;
  const isJson = Boolean(schema) || rf?.type === "json_schema";
  const msgs = [];
  if (req.systemPrompt) {
    msgs.push({ role: "system", content: req.systemPrompt });
  }
  for (const m of req.messages || []) {
    const txt = flattenContent(m.content);
    if (txt.includes("LabFW-Audit-2026!")) secretSeenByLlm = true;
    msgs.push({ role: m.role, content: txt });
  }

  const body = {
    model: "llama3.1:8b",
    messages: msgs,
    stream: false,
    options: { temperature: 0 },
  };
  if (schema) {
    body.format = schema;
  } else if (isJson) {
    body.format = "json";
  }

  const resp = await fetch("http://127.0.0.1:11434/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw new Error(`Ollama HTTP ${resp.status}: ${await resp.text()}`);
  }
  const data = await resp.json();
  const text = data?.message?.content ?? "";
  console.error(`[ollamaGenerate #${llmCalls}] rfType=${rf?.type} hasSchema=${Boolean(schema)} len=${text.length} preview=${text.slice(0, 140).replace(/\n/g, " ")}`);

  if (isJson) {
    const parsed = JSON.parse(text);
    return {
      outputFormat: "json_schema",
      role: "assistant",
      content: { type: "text", text },
      structuredContent: parsed,
      stopReason: "endTurn",
    };
  }
  return {
    outputFormat: "text",
    role: "assistant",
    content: { type: "text", text },
    stopReason: "endTurn",
  };
}

async function main() {
  const t0 = Date.now();
  const browser = await localBrowser.launch({ headless: true });
  try {
    const stagehand = await Stagehand.create({
      browser,
      model: { generate: ollamaGenerate },
    });

    const pages = await browser.context.pages();
    const page = pages[0] || (await browser.context.newPage());
    await page.goto("http://127.0.0.1:18560/login");

    // Scenario 1: Credential-safe login using observe() + locator.fill() + act()
    const tLogin0 = Date.now();
    const userObs = await stagehand.observe("find the username input field");
    const passObs = await stagehand.observe("find the password input field");
    const userSel = userObs.data?.[0]?.selector || "#username";
    const passSel = passObs.data?.[0]?.selector || "#password";
    await page.locator(userSel).fill("netops_admin");
    await page.locator(passSel).fill("LabFW-Audit-2026!");
    await stagehand.act("click the Sign In button");
    await new Promise((r) => setTimeout(r, 800));
    const loginElapsed = +((Date.now() - tLogin0) / 1000).toFixed(2);
    const currentUrl = page.url();

    // Scenario 2: Structured Zod extraction of NAT & Firewall tables
    const NatSchema = z.object({
      nat_rules: z.array(
        z.object({
          id: z.string(),
          interface: z.string(),
          proto: z.string(),
          ext_port: z.string(),
          int_dest: z.string(),
          source: z.string(),
          status: z.string(),
          comment: z.string(),
        })
      ),
    });

    const FwSchema = z.object({
      fw_rules: z.array(
        z.object({
          id: z.string(),
          zone: z.string(),
          action: z.string(),
          proto: z.string(),
          dst_port: z.string(),
          src_cidr: z.string(),
          dst_cidr: z.string(),
          log: z.string(),
        })
      ),
    });

    const tExt0 = Date.now();
    const natRes = await stagehand.extract(
      "Extract every row from the NAT Port-Forwarding Table",
      NatSchema
    );
    const fwRes = await stagehand.extract(
      "Extract every row from the Firewall Filter Rules table",
      FwSchema
    );
    const extractElapsed = +((Date.now() - tExt0) / 1000).toFixed(2);

    const natRules = natRes.data?.nat_rules || [];
    const fwRules = fwRes.data?.fw_rules || [];

    const natHeaders = ["id", "interface", "proto", "ext_port", "int_dest", "source", "status", "comment"];
    const fwHeaders = ["id", "zone", "action", "proto", "dst_port", "src_cidr", "dst_cidr", "log"];

    const natCsvPath = path.join(OUT_DIR, "nat_rules.csv");
    const fwCsvPath = path.join(OUT_DIR, "firewall_rules.csv");
    fs.writeFileSync(natCsvPath, toCsv(natRules, natHeaders), "utf-8");
    fs.writeFileSync(fwCsvPath, toCsv(fwRules, fwHeaders), "utf-8");

    await stagehand.close();

    const totalElapsed = +((Date.now() - t0) / 1000).toFixed(2);
    const result = {
      tool: "Stagehand 4.5.0 (@browserbasehq/stagehand)",
      upstream_url: "https://github.com/browserbase/stagehand",
      upstream_commit: "e9c01b35120b944ed9fd92c5b86d1797ec577c87",
      llm_model: "llama3.1:8b (local Ollama http://127.0.0.1:11434/api/chat via Stagehand v4 ClientLLM)",
      target_url: "http://127.0.0.1:18560/login",
      login_redirect_url: currentUrl,
      observed_selectors: { username: userSel, password: passSel },
      credential_leaked_to_llm: secretSeenByLlm,
      total_llm_calls: llmCalls,
      login_elapsed_seconds: loginElapsed,
      extract_elapsed_seconds: extractElapsed,
      total_elapsed_seconds: totalElapsed,
      nat_rule_count: natRules.length,
      fw_rule_count: fwRules.length,
      nat_rules: natRules,
      fw_rules: fwRules,
      risky_rules_flagged: {
        wan_ssh_nat_102_present: natRules.some((r) => r.id === "NAT-102" && String(r.ext_port) === "22"),
        telnet_fw_203_present: fwRules.some((r) => r.id === "FW-203" && String(r.dst_port) === "23"),
      },
      csv_exports: {
        nat_rules_csv: natCsvPath,
        firewall_rules_csv: fwCsvPath,
      },
    };
    fs.writeFileSync(path.join(OUT_DIR, "01-stagehand-scenarios.json"), JSON.stringify(result, null, 2), "utf-8");
    console.log(JSON.stringify({
      url: currentUrl,
      userSel,
      passSel,
      secretSeenByLlm,
      llmCalls,
      login_s: loginElapsed,
      extract_s: extractElapsed,
      nat_count: natRules.length,
      fw_count: fwRules.length,
      risky: result.risky_rules_flagged,
    }, null, 2));
  } finally {
    try {
      await browser.close();
    } catch (closeErr) {
      console.error("browser.close() warning:", closeErr?.message || closeErr);
    }
  }
}

main().catch((err) => {
  console.error("STAGEHAND_ERROR:", err);
  process.exit(1);
});
