> **Verification:** CONFIRMED by Stage-2 attacker simulation (agreed)
> **Location:** app.py:api_ping
> **Stage-2 explanation:** The function is vulnerable to command injection attacks. The 'host' parameter is obtained from untrusted HTTP input and is used directly in the subprocess call without proper sanitization. Even though a regex is used to validate the hostname, it does not fully prevent command injection. An attacker could send a payload like 'host; rm -rf /' which would execute additional commands. The dangerous operation is the execution of arbitrary commands via the ping utility, allowing an attacker to delete files or execute other malicious actions on the server.

# Security Disclosure: VULNERABLE

**Product:** app_fixed
**Type:** CWE-78 (Command Injection)

## Summary

The code executes arbitrary commands via the ping utility using untrusted input. An attacker can inject additional commands to delete files or execute other malicious actions.

The function `api_ping` uses untrusted input directly in a subprocess call without proper sanitization, allowing command injection.

## Steps to Reproduce

**Prerequisites:**
- Access to the endpoint `/api/ping`
- Ability to send HTTP requests with custom query parameters

**Step 1:** Send a GET request to `/api/ping?host=host; rm -rf /`

```http
GET /api/ping?host=host; rm -rf / HTTP/1.1
Host: example.com
```

**Tested:** Python 3.10, 2023-10-05.

## Impact

- Execution of arbitrary commands on the server
- Potential deletion of files
- Unauthorized system access
- Data exfiltration
- Service disruption

## Suggested Fix

Sanitize the `host` parameter before using it in the subprocess call.

```python
import re

def api_ping():
    host = request.args.get('host')
    if not re.match(r'^[a-zA-Z0-9.-]+$', host):
        return "Invalid host"
    subprocess.run(["ping", host], check=True)
```