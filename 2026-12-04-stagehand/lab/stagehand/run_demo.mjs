import { localBrowser, Stagehand } from "@browserbasehq/stagehand";
import { z } from "zod/v4";
import { writeFileSync } from "fs";
const SHOT = "../shots/run"; const OUT = "../out";
const browser = await localBrowser.launch({ userDataDir: "./browser-data2", headless: true });
const sh = await Stagehand.create({ browser, model: { modelName: "openai/gpt-4.1", apiKey: process.env.OPENAI_API_KEY } });
const [page] = await browser.context.pages();
try { await page.setViewportSize(1600, 900); } catch (e) { console.log("vp err", e.message); }
let n = 0;
async function shot(name){ const b = await page.screenshot(); writeFileSync(`${SHOT}/${String(n++).padStart(2,"0")}_${name}.png`, Buffer.from(b)); console.log("[shot]", name); }
const log = (...a)=>console.log(...a);

log("### PHASE login");
await page.goto("http://127.0.0.1:8099/login");
await page.waitForTimeout(400); await shot("login_page");
const { data: u } = await sh.observe("the username text input field");
const { data: p } = await sh.observe("the password input field");
log("observe -> username selector:", u[0].selector);
log("observe -> password selector:", p[0].selector);
await page.locator(u[0].selector).fill("labadmin"); await shot("login_user");
await page.locator(p[0].selector).fill("Lab-Admin-123"); await shot("login_filled");
log("act -> click Log in");
await sh.act("click the Log in button");
await page.waitForTimeout(800); await shot("dashboard");
log("url:", await page.url());

log("### PHASE interfaces");
await sh.act("click the Interfaces tab in the top navigation");
await page.waitForTimeout(700); await shot("interfaces");
const IF = z.object({ interfaces: z.array(z.object({
  interface: z.string(), status: z.string(), ip: z.string(),
  speed: z.string(), duplex: z.string(), description: z.string() })) });
const { data: ifd } = await sh.extract("extract every row of the interface table with all columns", IF);
log("extracted", ifd.interfaces.length, "interfaces");
await shot("interfaces2");

log("### PHASE arp");
await sh.act("click the ARP Table tab in the top navigation");
await page.waitForTimeout(700); await shot("arp");
const AR = z.object({ arp: z.array(z.object({
  ip: z.string(), mac: z.string(), iface: z.string(), age: z.string() })) });
const { data: ard } = await sh.extract("extract every row of the ARP table: IP address, MAC address, interface, age", AR);
log("extracted", ard.arp.length, "ARP entries");
await shot("arp2");

log("### PHASE export");
const csv1 = "interface,status,ip,speed_mbps,duplex,description\n" +
  ifd.interfaces.map(r=>[r.interface,r.status,r.ip,r.speed,r.duplex,`"${r.description}"`].join(",")).join("\n") + "\n";
const csv2 = "ip,mac,interface,age\n" +
  ard.arp.map(r=>[r.ip,r.mac,r.iface,r.age].join(",")).join("\n") + "\n";
writeFileSync(`${OUT}/interfaces.csv`, csv1);
writeFileSync(`${OUT}/arp.csv`, csv2);
log("wrote interfaces.csv ("+ifd.interfaces.length+" rows) and arp.csv ("+ard.arp.length+" rows)");
await sh.close(); await browser.close();
log("RUN_OK");
