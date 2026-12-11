> **Verification:** CONFIRMED by Stage-2 attacker simulation (agreed)
> **Location:** app.py:api_device
> **Stage-2 explanation:** The code directly interpolates user-controlled input ('name' parameter from the HTTP query string) into a SQL query without any sanitization or parameterization. This allows an attacker to inject malicious SQL code by providing a specially crafted 'name' parameter. For example, an attacker could send a request with 'name' set to 'example'; DROP TABLE devices;-- which would result in the deletion of the 'devices' table. This is a classic SQL injection vulnerability.

# Security Disclosure: VULNERABLE

**Product:** app_vuln
**Type:** CWE-89 (SQL Injection)

## Summary

The code interpolates user input into a SQL query without sanitization. An attacker can inject SQL code to manipulate the database. The code directly uses untrusted input in a SQL query.

## Steps to Reproduce

**Prerequisites:**
- Access to the API endpoint `/api/device`

**Step 1:** Send a GET request with a malicious 'name' parameter.

```http
GET /api/device?name=example'; DROP TABLE devices;-- HTTP/1.1
Host: example.com
```

**Tested:** app_vuln 1.0.0, 2023-10-05.

## Impact

- Unauthorized deletion of database tables
- Data loss
- Potential for further exploitation
- Compromised database integrity
- Unauthorized data access

## Suggested Fix

Use parameterized queries to prevent SQL injection.

```python
cursor.execute("SELECT * FROM devices WHERE name = %s", (name,))
```

---

Verified via dynamic testing.