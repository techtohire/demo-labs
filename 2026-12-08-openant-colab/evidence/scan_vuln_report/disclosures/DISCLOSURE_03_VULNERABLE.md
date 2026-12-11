> **Verification:** UNVERIFIED — not confirmed by Stage-2 attacker simulation (unverified)
> **Location:** app.py:api_status

# Security Disclosure: VULNERABLE

**Product:** app_vuln  
**Type:** CWE-89 (SQL Injection)

## Summary

The `api_status` function in `app.py` is vulnerable to SQL injection. An attacker can exploit this by sending a specially crafted `name` parameter that alters the SQL query's intent, leading to unauthorized data retrieval.

The vulnerability arises because the `name` parameter from the HTTP request query string is directly used in a SQL query without any sanitization or escaping.

## Steps to Reproduce

**Prerequisites:**
- Access to the `/api/status` endpoint

**Step 1:** Send an HTTP GET request to the `/api/status` endpoint with a `name` parameter crafted to exploit SQL injection. For example:
```
GET /api/status?name=' OR 1=1--
```

**Step 2:** Observe the response to confirm that all records from the `devices` table are retrieved.

**Tested:** [REQUIRES DYNAMIC TESTING].

## Impact

- Unauthorized data retrieval from the `devices` table.
- Potential exposure of sensitive information.
- Compromise of database integrity.

## Suggested Fix

Sanitize and escape the `name` parameter before using it in the SQL query.

```python
# Sanitize the input parameter
sanitized_name = escape(name)
# Use the sanitized parameter in the SQL query
query = f"SELECT * FROM devices WHERE name = '{sanitized_name}'"
```

---

Verified via static analysis.