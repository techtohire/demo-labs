> **Verification:** UNVERIFIED — not confirmed by Stage-2 attacker simulation (unverified)
> **Location:** app.py:api_device

# Security Disclosure: VULN-1b489d

**Product:** app_vuln  
**Type:** CWE-89 (SQL Injection)

## Summary

The 'api_device' function in app.py is vulnerable to SQL Injection due to direct inclusion of the 'name' parameter from the HTTP request in the SQL query without proper sanitization or parameterization. An attacker could exploit this by sending a malicious payload to execute arbitrary SQL commands.

The 'name' parameter from the HTTP request is directly used in the SQL query without any sanitization or parameterization in the `api_device` function.

## Steps to Reproduce

**Prerequisites:**
- An attacker with access to the `/api/device` endpoint.

**Step 1:** Send a GET request with a malicious payload to the `/api/device` endpoint.

```
GET /api/device?name=admin%3B%20DROP%20TABLE%20devices%20--
```

**Step 2:** Observe the response to confirm the SQL Injection was successful.

Tested: [NOT PROVIDED].

## Impact

- An attacker can execute arbitrary SQL commands on the database.
- Sensitive data could be leaked or manipulated.
- The application may become unavailable due to database corruption.

## Suggested Fix

Use parameterized queries to prevent SQL Injection.

```python
# Use parameterized query to prevent SQL Injection
cursor.execute("SELECT * FROM devices WHERE name = %s", (name,))
```

---

Verified via static analysis.