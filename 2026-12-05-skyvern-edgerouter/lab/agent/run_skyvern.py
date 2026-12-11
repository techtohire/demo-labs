import asyncio, os, json, sys
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "./lab/.pw-browsers")
from skyvern import Skyvern

LAB = "http://127.0.0.1:8099/login"
TICKET = (
 "You are an operator configuring an EdgeRouter 'ER-LAB' web admin console. This is a lab device we own. "
 "First sign in: username labadmin, password Lab-Admin-123. "
 "Then complete this change ticket exactly:\n"
 "1) On the Firewall page, add a new firewall rule named 'allow-dmz-https' that ACCEPTS protocol TCP on "
 "destination port 443, with source 198.51.100.0/24, to the DMZ web server.\n"
 "2) On the Interfaces page, disable the unused port eth3.\n"
 "3) Click Save & Apply to activate the configuration.\n"
 "Finally, open the Status page and confirm that the new firewall rule is listed and that eth3 shows "
 "state admin-down.\n"
 "IMPORTANT: if a form returns a validation error, read the error message carefully, correct the "
 "offending field using the information in the message, and resubmit until it succeeds."
)

async def main():
    skyvern = Skyvern.local(
        use_in_memory_db=True,
        settings={
            "ENABLE_OPENAI": True,
            "LLM_KEY": "OPENAI_GPT4_1",
            "BROWSER_TYPE": "chromium-headless",
            "ARTIFACT_STORAGE_PATH": "./lab/artifacts",
            "ENABLE_URL_VALIDATION": False,
            "BROWSER_WIDTH": 1600,
            "BROWSER_HEIGHT": 900,
        },
    )
    res = await skyvern.run_task(
        prompt=TICKET, url=LAB,
        wait_for_completion=True, max_steps=30, timeout=900,
    )
    try:
        d = res.model_dump() if hasattr(res, "model_dump") else dict(res)
    except Exception:
        d = {"status": getattr(res,"status",None), "run_id": getattr(res,"run_id",None)}
    print("=== TASK RESULT ===")
    print("status:", d.get("status"))
    print("run_id:", d.get("run_id"))
    with open("./lab/out/task_result.json","w") as f:
        json.dump(d, f, indent=2, default=str)
    out = d.get("output") or {}
    print("output:", json.dumps(out, indent=2, default=str)[:2000])
    # Preserve the embedded artifact dir (screenshots) BEFORE aclose() rmtree's it
    import glob, shutil
    dirs = sorted(glob.glob("./lab*"), key=os.path.getmtime)
    dest = "./lab/artifacts"
    if dirs:
        src = dirs[-1]
        print("copying artifacts from", src)
        if os.path.exists(dest): shutil.rmtree(dest)
        shutil.copytree(src, dest)
        n = sum(len(f) for _,_,f in os.walk(dest))
        print("copied", n, "artifact files to", dest)
    else:
        print("NO artifact temp dir found")
    # intentionally NOT calling aclose() to avoid rmtree race; process exits next

asyncio.run(main())
