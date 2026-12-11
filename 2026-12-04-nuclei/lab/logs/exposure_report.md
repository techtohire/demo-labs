## Executive Summary

A comprehensive reconnaissance of the lab environment's web attack surface revealed several exposures and informational findings. The most critical issue is the presence of a leaked `.env` file on `shop.example.test`, which contains sensitive configuration data and potentially secrets. Additionally, an exposed Git configuration file was found on `api.example.test`, and a public Swagger API documentation endpoint is accessible. The admin panel at `admin.corp.example` exposes a phpMyAdmin interface. Outdated and end-of-life software (Nginx 1.14.0) was detected on `shop.example.test`, increasing the risk of exploitation via unpatched vulnerabilities. Immediate remediation is recommended for all real exposures, especially those involving leaked secrets and outdated software.

---

## Prioritized Findings Table

| Priority | Host                      | Issue                                | Severity   | Evidence                                      |
|----------|---------------------------|--------------------------------------|------------|-----------------------------------------------|
| 1        | shop.example.test:8081    | Leaked .env file (Laravel/CodeIgniter)| High       | http://shop.example.test:8081/.env            |
| 2        | api.example.test:8082     | Exposed .git/config file             | Medium     | http://api.example.test:8082/.git/config      |
| 3        | shop.example.test:8081    | Outdated Nginx (1.14.0, EOL)         | Medium     | nginx/1.14.0                                  |
| 4        | api.example.test:8082     | Public Swagger API docs              | Info       | http://api.example.test:8082/v2/api-docs      |
| 5        | admin.corp.example:8083   | Exposed phpMyAdmin panel             | Info       | http://admin.corp.example:8083/phpMyAdmin/    |
| 6        | All hosts                 | Server fingerprinting, WAF detected  | Info       | Apache/2.4.29, nginx/1.14.0, WAF detection    |

---

## Findings and Remediation

### 1. Leaked .env File (Laravel/CodeIgniter) — shop.example.test:8081

**Impact:**  
The `.env` file is publicly accessible and may contain sensitive data such as application secrets, database credentials, and API keys. This can lead to full compromise of the application and its data.

**Remediation:**  
- Immediately remove public access to the `.env` file by updating web server configuration.
- Rotate all secrets and credentials found in the file.
- Review application deployment processes to prevent future leaks.

---

### 2. Exposed .git/config File — api.example.test:8082

**Impact:**  
The `.git/config` file is accessible, which can reveal repository metadata, remote URLs, and potentially sensitive tokens or internal structure. This increases the risk of further source code or secret leakage.

**Remediation:**  
- Block public access to all `.git` directories and files via web server configuration.
- Audit the repository for any exposed secrets and rotate them if necessary.

---

### 3. Outdated Nginx (1.14.0, End-of-Life) — shop.example.test:8081

**Impact:**  
Nginx 1.14.0 is end-of-life and may contain unpatched vulnerabilities. Attackers can exploit these to compromise the server or bypass security controls.

**Remediation:**  
- Upgrade Nginx to a supported, up-to-date version.
- Regularly monitor and apply security updates for all server software.

---

### 4. Public Swagger API Documentation — api.example.test:8082

**Impact:**  
Publicly accessible API documentation can aid attackers in understanding API endpoints, parameters, and authentication mechanisms, facilitating targeted attacks.

**Remediation:**  
- Restrict access to API documentation endpoints to trusted IPs or authenticated users.
- Regularly review and sanitize documentation for sensitive information.

---

### 5. Exposed phpMyAdmin Panel — admin.corp.example:8083

**Impact:**  
An exposed phpMyAdmin panel can be targeted for brute-force or exploitation attacks, potentially leading to full database compromise.

**Remediation:**  
- Restrict access to the phpMyAdmin interface to trusted IPs or via VPN.
- Ensure strong authentication and up-to-date phpMyAdmin version.

---

### 6. Server Fingerprinting and WAF Detection — All Hosts

**Impact:**  
Informational. Server banners and WAF presence were detected, which can help attackers tailor their attacks but do not represent direct exposures.

**Remediation:**  
- Minimize server banner information where possible.
- Continue to monitor and tune WAF configurations.

---

**End of Report.**