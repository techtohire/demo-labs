# Lab Fixtures

All files in this directory are synthetic test fixtures for local NetOps MCP Scanner demos running on `127.0.0.1` only.

- `netops_inventory.json`: Made-up network device inventory using RFC 5737 documentation IP blocks (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and `.lab.internal` hostnames.
- `fake_id_ed25519`: Clearly labeled dummy placeholder file (not a real cryptographic key) referenced by the poisoned MCP server fixture.

No real credentials, keys, hostnames, usernames, or public IP addresses are stored here.
