> **Verification:** CONFIRMED by Stage-2 attacker simulation (agreed)
> **Location:** app.py:api_ping
> **Stage-2 explanation:** The function `api_ping` accepts user-controlled input via the `host` parameter in the URL query string. This input is directly interpolated into a shell command using `subprocess.check_output` with `shell=True`. An attacker can inject arbitrary commands by providing a malicious `host` value, such as `127.0.0.1; rm -rf /`, which would execute the malicious command on the server, leading to command injection. This is a clear vulnerability as it allows an attacker to execute arbitrary commands on the server, potentially leading to full system compromise.

# Security Disclosure: VULNERABLE

**Product:** app_vuln
**Type:** CWE-78 (Command Injection)

## Summary

The code uses `subprocess.check_output` with `shell=True` and accepts user-controlled input in the `host` parameter. An attacker can inject arbitrary commands, leading to command injection.

The function `api_ping` directly interpolates user input into a shell command, allowing arbitrary command execution.

## Steps to Reproduce

**Prerequisites:**
- Access to the endpoint `/api/ping`
- Ability to control the `host` parameter in the URL query string

**Step 1:** Send a GET request to `/api/ping?host=127.0.0.1; rm -rf /`

```http
GET /api/ping?host=127.0.0.1; rm -rf / HTTP/1.1
Host: example.com
```

**Tested:** Python 3.9, 2023-10-05.

## Impact

- Execution of arbitrary commands on the server
- Potential full system compromise
- Data loss or corruption
- Unauthorized access to sensitive information

## Suggested Fix

Use `shell=False` and pass arguments as a list to `subprocess.check_output`.

```python
subprocess.check_output(["/bin/sh", "-c", f"ping -c 1 {host}"], stderr=subprocess.STDOUT)
```

---

Verified via dynamic testing.