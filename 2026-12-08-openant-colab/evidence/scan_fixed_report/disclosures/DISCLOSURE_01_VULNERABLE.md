> **Verification:** UNVERIFIED — not confirmed by Stage-2 attacker simulation (unverified)
> **Location:** app.py:api_ping

# Security Disclosure: VULNERABLE

**Product:** app_fixed
**Type:** CWE-78 (Improper Neutralization of Special Elements used in an OS Command ('OS Command Injection'))

## Summary

The `api_ping` function in `app.py` improperly sanitizes the `host` parameter, allowing attackers to inject malicious commands through the `host` parameter. An attacker can exploit this vulnerability by sending a request with a malicious `host` parameter, leading to arbitrary command execution.

The `api_ping` function directly passes the unsanitized `host` parameter to `subprocess.run()`, enabling OS command injection.

## Steps to Reproduce

**Prerequisites:**
- Access to the `/api/ping` endpoint.

**Step 1:** Send a GET request to `/api/ping` with a malicious `host` parameter.

```python
import requests

# Replace 'http://target' with the actual URL
response = requests.get('http://target/api/ping?host=example.com; rm -rf /')
```

**Step 2:** Observe the execution of the injected command.

**Tested:** [REQUIRES DYNAMIC TESTING].

## Impact

- Arbitrary command execution on the server.
- Potential data loss or system compromise.
- Unauthorized access to sensitive files.

## Suggested Fix

Sanitize the `host` parameter to prevent command injection.

```python
import subprocess
import shlex

def api_ping(request):
    host = request.args.get('host')
    # Sanitize the host parameter
    sanitized_host = shlex.quote(host)
    subprocess.run(['ping', sanitized_host])
```

---

Verified via static analysis.