# TLS 1.3 Handshake Deep Dive — Hands-On OpenSSL 3 Docker Lab

This self-contained Docker Compose lab accompanies the **TLS 1.3 Handshake Deep Dive** lesson. It runs an OpenSSL 3 TLS 1.3 server (`openssl s_server`) and an OpenSSL 3 client (`openssl s_client`) on an isolated, internal-only Docker bridge network so you can inspect a real TLS 1.3 handshake transcript, message-by-message encryption boundary, NSS keylog output, PSK session resumption, and certificate validation alerts.

---

## Safety & Lab Fixtures (Read First)

- **Zero published host ports:** `docker-compose.yml` defines **no `ports:` mappings**. All traffic stays inside the isolated `tls_lab_net` bridge network (`internal: true`).
- **RFC 5737 test addressing & fictional domain:** The lab uses `198.51.100.0/24` (TEST-NET-2) and the fictional domain `tls.lab`:
  - `server.tls.lab` — `198.51.100.10:4433` (`tls13-lab-server`)
  - `client.tls.lab` — `198.51.100.20` (`tls13-lab-client`)
- **Throwaway lab keys only:** Every private key generated in `certs/` (`ca.key`, `server.key`, `wrong-ca.key`) is a **throwaway lab fixture** created solely for this local container network. Never reuse these keys or certificates outside this lab, and regenerate fresh throwaway keys anytime with:
  ```bash
  docker compose exec tls-client /scripts/generate-certs.sh --force
  ```

---

## Prerequisites

- Docker Engine and Docker Compose v2 (`docker compose version`)
- Official `alpine:3.21` base image (the `Dockerfile` installs OpenSSL 3 via `apk add --no-cache openssl ca-certificates bash`)

---

## Lab Startup

```bash
cd lab
docker compose up -d --build
docker compose ps
```

When `tls13-lab-server` starts, `/scripts/start-server.sh` automatically runs `/scripts/generate-certs.sh` if `/certs/server.crt` is not yet present, then starts `openssl s_server` on `198.51.100.10:4433` in TLS 1.3 mode (`-tls1_3 -www`).

---

## Exercise 1 — Generate the Lab CA and Server Certificate Chain

Regenerate fresh throwaway certificates (or inspect the ones generated on startup) and verify the chain files:

```bash
docker compose exec tls-client /scripts/generate-certs.sh --force
docker compose exec tls-client ls -l /certs/ca.crt /certs/server.crt /certs/server-chain.pem /certs/wrong-ca.crt
docker compose exec tls-client openssl x509 -in /certs/ca.crt -noout -subject -issuer -dates
docker compose exec tls-client openssl x509 -in /certs/server.crt -noout -subject -issuer -dates -ext subjectAltName
docker compose exec tls-client openssl verify -CAfile /certs/ca.crt /certs/server.crt
```

If you ran `--force` while `tls-server` was already running, restart `tls-server` so `s_server` loads the newly generated key and certificate:

```bash
docker compose restart tls-server
```

### Expected Output (Key Lines)

- `ca.crt` subject and issuer: `CN=tls.lab Lab Root CA, O=TLS 1.3 Lab Fixture, C=US`
- `server.crt` subject: `CN=server.tls.lab, O=TLS 1.3 Lab Fixture, C=US`, signed by `tls.lab Lab Root CA`
- `X509v3 Subject Alternative Name`: `DNS:server.tls.lab, IP Address:198.51.100.10`
- `server-chain.pem`: leaf `server.crt` followed by `ca.crt`
- `openssl verify`: `/certs/server.crt: OK`

---

## Exercise 2 — Capture a Full TLS 1.3 Handshake Transcript

Connect from `tls-client` to `server.tls.lab:4433` forcing TLS 1.3 and verifying both the CA chain and the hostname:

```bash
docker compose exec -T tls-client bash -c '
  printf "GET / HTTP/1.0\r\nHost: server.tls.lab\r\n\r\n" | \
    openssl s_client -connect server.tls.lab:4433 \
      -servername server.tls.lab \
      -CAfile /certs/ca.crt \
      -verify_hostname server.tls.lab \
      -verify_return_error \
      -tls1_3
'
```

### What to Identify in the Output

- **Negotiated protocol and cipher suite:** `New, TLSv1.3, Cipher is TLS_AES_256_GCM_SHA384`
- **Ephemeral key share group:** `Server Temp Key: X25519, 253 bits`
- **Server authentication signature:** `Peer signing digest: SHA256`, `Peer signature type: RSA-PSS`
- **Hostname and chain validation:** `Verification: OK`, `Verified peername: server.tls.lab`, `Verify return code: 0 (ok)`
- **TLS 1.3 structural enforcement:** `This TLS version forbids renegotiation.`

---

## Exercise 3 — Trace Every Handshake Message (`-msg`) & Export Keylog (`-keylogfile`)

Re-run the handshake with `-msg` and `-keylogfile` to see every record and handshake message in exact wire order and capture the derived traffic secrets:

```bash
docker compose exec -T tls-client bash -c '
  printf "GET / HTTP/1.0\r\nHost: server.tls.lab\r\n\r\n" | \
    openssl s_client -connect server.tls.lab:4433 \
      -servername server.tls.lab \
      -CAfile /certs/ca.crt \
      -tls1_3 \
      -msg \
      -keylogfile /captures/tls13-keys.log 2>&1 | \
    grep -E "^(>>>|<<<|New,|Server Temp Key|Peer signature|Verify return code)"
'
docker compose exec tls-client awk '{print $1}' /captures/tls13-keys.log
```

### Expected Message Order & Encryption Boundary

1. **Plaintext flight:**
   - `>>> TLS 1.3, Handshake, ClientHello` (carried in a legacy `TLS 1.0` record header)
   - `<<< TLS 1.3, Handshake, ServerHello` (carried in a legacy `TLS 1.2` record header)
   - `<<<` dummy `ChangeCipherSpec` record (middlebox compatibility mode, RFC 8446 Appendix D.4)
2. **Encryption starts here** (every subsequent server handshake record shows `InnerContent` inside an encrypted `TLSCiphertext` record protected by `SERVER_HANDSHAKE_TRAFFIC_SECRET`):
   - `<<< TLS 1.3, Handshake, EncryptedExtensions`
   - `<<< TLS 1.3, Handshake, Certificate`
   - `<<< TLS 1.3, Handshake, CertificateVerify`
   - `<<< TLS 1.3, Handshake, Finished`
3. **Client completion:**
   - `>>> TLS 1.3, ChangeCipherSpec` (dummy middlebox-compatibility record)
   - `>>> TLS 1.3, Handshake, Finished` (encrypted with `CLIENT_HANDSHAKE_TRAFFIC_SECRET`)
4. **Post-handshake (encrypted under application traffic secrets):**
   - `<<< TLS 1.3, Handshake, NewSessionTicket` (OpenSSL 3 sends two tickets by default)
   - `>>> TLS 1.3, Alert, warning close_notify`

The keylog file `/captures/tls13-keys.log` (also visible on the host at `lab/captures/tls13-keys.log`) contains the standard NSS keylog entries:
`SERVER_HANDSHAKE_TRAFFIC_SECRET`, `CLIENT_HANDSHAKE_TRAFFIC_SECRET`, `SERVER_TRAFFIC_SECRET_0`, `CLIENT_TRAFFIC_SECRET_0`, and `EXPORTER_SECRET`.

### Optional Wireshark / `tshark` Decryption Step

If you capture the lab traffic into a pcap file (e.g., `tls13.pcap`) alongside `/captures/tls13-keys.log`, decrypt it in `tshark` with:

```bash
tshark -r tls13.pcap -o tls.keylog_file:captures/tls13-keys.log -Y tls
```

Or in Wireshark: **Edit -> Preferences -> Protocols -> TLS -> (Pre)-Master-Secret log filename** and select `captures/tls13-keys.log`.

---

## Exercise 4 — Session Resumption with a Resumption PSK

TLS 1.3 delivers `NewSessionTicket` **after** the handshake completes, so pass `-ign_eof` on the first connection so `s_client` waits long enough to read the ticket and save it to `/captures/session.pem`.

**Connection 1 — Initial full handshake (saves session ticket):**

```bash
docker compose exec -T tls-client bash -c '
  (printf "GET / HTTP/1.0\r\nHost: server.tls.lab\r\n\r\n"; sleep 1) | \
    openssl s_client -connect server.tls.lab:4433 \
      -servername server.tls.lab \
      -CAfile /certs/ca.crt \
      -tls1_3 \
      -ign_eof \
      -sess_out /captures/session.pem 2>&1 | \
    grep -E "(SSL handshake has read|New,|Reused,|Server Temp Key|Resumption PSK|Verify return code)"
'
```

**Connection 2 — Resumed handshake using the saved PSK session file:**

```bash
docker compose exec -T tls-client bash -c '
  (printf "GET / HTTP/1.0\r\nHost: server.tls.lab\r\n\r\n"; sleep 1) | \
    openssl s_client -connect server.tls.lab:4433 \
      -servername server.tls.lab \
      -CAfile /certs/ca.crt \
      -tls1_3 \
      -msg \
      -sess_in /captures/session.pem 2>&1 | \
    grep -E "(^>>> TLS 1\.3|^<<< TLS 1\.3|SSL handshake has read|New,|Reused,|Server Temp Key|Resumption PSK|Verify return code)"
'
```

### Expected Output Differences

- Connection 1 prints `New, TLSv1.3, Cipher is TLS_AES_256_GCM_SHA384` and reads ~2,412 handshake bytes (including the certificate chain).
- Connection 2 prints **`Reused, TLSv1.3, Cipher is TLS_AES_256_GCM_SHA384`**, reads only ~241 handshake bytes (skipping `Certificate` and `CertificateVerify`), and still shows `Server Temp Key: X25519, 253 bits` (`psk_dhe_ke` mode: PSK plus ephemeral X25519).

---

## Exercise 5 — Force Certificate Validation Failures & Observe Fatal Alerts

### 5A. Untrusted / Wrong CA File

Connect using the unrelated `/certs/wrong-ca.crt` trust anchor:

```bash
docker compose exec -T tls-client bash -c '
  printf "GET / HTTP/1.0\r\nHost: server.tls.lab\r\n\r\n" | \
    openssl s_client -connect server.tls.lab:4433 \
      -servername server.tls.lab \
      -CAfile /certs/wrong-ca.crt \
      -verify_return_error \
      -tls1_3 \
      -msg 2>&1 | \
    grep -E "(verify error|Alert|certificate verify failed|Verify return code)"
'
```

Expected client-side output:
- `verify error:num=19:self-signed certificate in certificate chain`
- `>>> TLS 1.3, Alert [length 0002], fatal unknown_ca`
- `Verify return code: 19 (self-signed certificate in certificate chain)`

### 5B. Hostname Mismatch

Connect with the valid CA, but ask the client to validate against `wrong.tls.lab`:

```bash
docker compose exec -T tls-client bash -c '
  printf "GET / HTTP/1.0\r\nHost: wrong.tls.lab\r\n\r\n" | \
    openssl s_client -connect server.tls.lab:4433 \
      -servername server.tls.lab \
      -CAfile /certs/ca.crt \
      -verify_hostname wrong.tls.lab \
      -verify_return_error \
      -tls1_3 \
      -msg 2>&1 | \
    grep -E "(verify error|Alert|certificate verify failed|Verify return code)"
'
```

Expected client-side output:
- `verify error:num=62:hostname mismatch`
- `>>> TLS 1.3, Alert [length 0002], fatal bad_certificate`
- `Verify return code: 62 (hostname mismatch)`

Inspect the matching fatal alerts recorded by `s_server`:

```bash
docker compose logs --tail=15 tls-server
```

Expected server log lines:
- `tlsv1 alert unknown ca ... SSL alert number 48`
- `ssl/tls alert bad certificate ... SSL alert number 42`

---

## Teardown

```bash
docker compose down
```
