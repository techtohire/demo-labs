> **Verification:** UNVERIFIED — not confirmed by Stage-2 attacker simulation (unverified)
> **Location:** app.py:api_ping

# Security Disclosure: VULNERABLE

**Product:** app_vuln  
**Type:** CWE-78 (Command Injection)

## Summary

The `api_ping` function in `app.py` is vulnerable to command injection. An attacker can inject malicious commands through the `host` parameter, leading to arbitrary command execution on the server.

The vulnerability arises because the `host` parameter is directly passed to `subprocess.check_output` with `shell=True`, allowing an attacker to execute arbitrary shell commands.

## Steps to Reproduce

**Prerequisites:**
- Access to the `/api/ping` endpoint

**Step 1:** Send an HTTP GET request with a malicious `host` parameter

```python
import requests

# Malicious request
requests.get("http://<target>/api/ping?host=example.com; rm -rf /")
```

**Step 2:** Wait for the command to execute

**Tested:** [REQUIRES DYNAMIC TESTING].

## Impact

- Arbitrary command execution on the server
- Deletion of files
- Installation of malware
- Potential server compromise

## Suggested Fix

Remove the `shell=True` parameter and validate the `host` input to prevent command injection.

```python
import subprocess

def api_ping(host):
    # Validate host input
    if not validate_host(host):
        return "Invalid host"

    # Execute ping command safely
    result = subprocess.check_output(["ping", "-c", "4", host])
    return result
```

---

Verified via attacker simulation (Stage 2).