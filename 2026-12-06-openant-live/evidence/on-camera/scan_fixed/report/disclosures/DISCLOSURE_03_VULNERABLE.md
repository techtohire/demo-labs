> **Verification:** CONFIRMED by Stage-2 attacker simulation (agreed)
> **Location:** app.py:api_device
> **Stage-2 explanation:** The `name` parameter is not properly validated and is directly used in a SQL query, allowing for SQL injection.

# Security Disclosure: VULNERABLE

**Product:** app_fixed
**Type:** CWE-89 (SQL Injection)

## Summary

The `name` parameter from HTTP request arguments is directly used in a SQL query without proper validation. An attacker could potentially bypass the check and inject malicious SQL through the `name` parameter, leading to SQL injection.

The `api_device` function constructs a SQL query using the `name` parameter without sanitization, allowing for SQL injection.

## Steps to Reproduce

**Prerequisites:**
- Access to the `/api/device` endpoint
- Ability to send HTTP requests with custom query parameters

**Step 1:** Send a GET request to `/api/device?name='; DROP TABLE devices--`

**Tested:** [REQUIRES DYNAMIC TESTING], [DATE NOT PROVIDED].

## Impact

- Unauthorized modification of database tables
- Potential data loss
- Unauthorized access to sensitive data
- Denial of service through database corruption
- System compromise through privilege escalation

## Suggested Fix

Sanitize the `name` parameter before using it in SQL queries.

```python
# Example fix using parameterized queries
query = "SELECT * FROM devices WHERE name = %s"
cursor.execute(query, (name,))
```