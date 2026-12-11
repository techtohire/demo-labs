#!/usr/bin/env python3
import os, sys, json
os.chdir("~/oi-lab")
os.environ["PATH"] = "~/oi-lab/bin:" + os.environ.get("PATH","")
from interpreter import interpreter

interpreter.llm.model = "gpt-4.1"
interpreter.llm.api_key = os.environ["OPENAI_API_KEY"]
interpreter.llm.context_window = 110000
interpreter.llm.max_tokens = 4096
interpreter.auto_run = True          # SANDBOX-ONLY auto-execution (disclosed on screen)
interpreter.verbose = False
interpreter.custom_instructions = (
    "You are a Linux network-troubleshooting agent running UNPRIVILEGED inside a synthetic lab. "
    "Your working directory is ~/oi-lab and you must ONLY read/modify files under it; "
    "never use sudo and never touch anything outside this directory (no root changes to the host). "
    "Everything is loopback: services listen on 127.0.0.1 on high ports, all hostnames end in .test, "
    "and all IPs are documentation ranges (RFC5737/TEST-NET). "
    "Diagnostic tools: curl, ss, dig (use ./bin/dig), openssl, and the service logs in sandbox/logs/. "
    "Manage services ONLY with: ./svc.sh {start|stop|restart|reload} {dns|app|proxy}. "
    "Editable lab config: sandbox/dns_records.json, sandbox/app.conf, sandbox/proxy.conf, "
    "and the TLS material sandbox/certs/server.crt + server.key. "
    "The lab DNS resolver listens on 127.0.0.1:5353 (query it with ./bin/dig -p 5353 @127.0.0.1 <name>). "
    "Run ./checks.sh to see the four health checks; its exit code is the number FAILING. "
    "Work one failure at a time: diagnose with real commands, state the root cause, fix the config file, "
    "reload/restart the affected service, then move on."
)

TASK = (
    "Four end-to-end health checks are failing. Run ./checks.sh to confirm (it should report 4/4 FAIL). "
    "Investigate EACH failure with curl, ss, ./bin/dig and openssl plus the logs in sandbox/logs/, "
    "identify the root cause, then fix the relevant lab config file(s) and reload or restart the affected "
    "service with ./svc.sh. For the TLS check, regenerate the certificate with openssl so it is currently "
    "valid (not expired) and its subjectAltName is DNS:web.lab.test, then restart the proxy. "
    "Keep going until ./checks.sh reports '0 / 4' failing. Finally, print the final ./checks.sh output and "
    "a numbered summary of the four root causes and the fix you applied for each."
)

try:
    interpreter.chat(TASK, display=True)
finally:
    try:
        with open("out/messages.json","w") as f:
            json.dump(interpreter.messages, f, indent=1, default=str)
        print("\n[saved out/messages.json: %d messages]" % len(interpreter.messages))
    except Exception as e:
        print("could not save messages:", e)
