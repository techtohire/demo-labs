import asyncio, os, json, sys, glob, shutil
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "./lab/.pw-browsers")
from skyvern import Skyvern

LOGIN = "http://127.0.0.1:8099/login"
SCENARIOS = {
 "s1": {
   "prompt": ("You are an operator on the EdgeRouter 'ER-LAB' web console, a lab device we own. "
     "Sign in with username labadmin and password Lab-Admin-123. Then open the Status page and read "
     "the interfaces table. Report every interface with its port name, role, IP address, and state. "
     "This is a READ-ONLY audit - do not change anything."),
   "schema": {"type":"object","properties":{"interfaces":{"type":"array","items":{"type":"object",
     "properties":{"port":{"type":"string"},"role":{"type":"string"},
     "address":{"type":"string"},"state":{"type":"string"}}}}}},
   "max_steps": 12,
 },
 "s3": {
   "prompt": ("You are an operator on the EdgeRouter 'ER-LAB' web console, a lab device we own. "
     "Sign in with username labadmin and password Lab-Admin-123. Complete this multi-part change ticket:\n"
     "1) Firewall: add a rule named 'block-guest-dmz' that DROPS protocol TCP on destination port 443, "
     "with source 192.0.2.128/25, to the DMZ web server.\n"
     "2) DHCP: disable the DHCP scope for the 192.0.2.0/24 subnet.\n"
     "3) Interfaces: disable the unused port eth3.\n"
     "4) Click Save & Apply to activate the configuration.\n"
     "5) Open the Status page and confirm the configuration is applied and active.\n"
     "If a form returns a validation error, read it carefully, correct the offending field, and resubmit."),
   "schema": None,
   "max_steps": 35,
 },
}

async def main():
    sid = sys.argv[1]
    sc = SCENARIOS[sid]
    skyvern = Skyvern.local(use_in_memory_db=True, settings={
        "ENABLE_OPENAI": True, "LLM_KEY": "OPENAI_GPT4_1",
        "BROWSER_TYPE": "chromium-headless", "ENABLE_URL_VALIDATION": False,
        "BROWSER_WIDTH": 1600, "BROWSER_HEIGHT": 900,
    })
    kw = dict(prompt=sc["prompt"], url=LOGIN, wait_for_completion=True,
              max_steps=sc["max_steps"], timeout=1200)
    if sc["schema"]: kw["data_extraction_schema"] = sc["schema"]
    res = await skyvern.run_task(**kw)
    d = res.model_dump() if hasattr(res,"model_dump") else dict(res)
    print("=== RESULT", sid, "===")
    print("status:", d.get("status"))
    print("output:", json.dumps(d.get("output"), indent=2, default=str)[:2500])
    os.makedirs("out", exist_ok=True)
    json.dump(d, open(f"out/result_{sid}.json","w"), indent=2, default=str)
    dirs = sorted(glob.glob("./lab*"), key=os.path.getmtime)
    dest = f"./lab/artifacts_{sid}"
    if dirs:
        if os.path.exists(dest): shutil.rmtree(dest)
        shutil.copytree(dirs[-1], dest)
        n = sum(len(f) for _,_,f in os.walk(dest))
        print("copied", n, "artifact files to", dest)
    else:
        print("NO artifact dir")

asyncio.run(main())
