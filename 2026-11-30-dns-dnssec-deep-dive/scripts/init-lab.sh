#!/bin/sh
set -eu

STATE="/lab-state"
ZONES="$STATE/zones"
KEYS="$STATE/keys"
CONF="$STATE/conf"

mkdir -p "$ZONES" "$KEYS" "$CONF" "$STATE/cache-resolver"

# Idempotent guard: do not regenerate keys/rndc.key if already initialized for running servers
if [ -f "$CONF/.initialized" ]; then
  echo "[init] Lab state already initialized (run 'docker compose down -v' to regenerate). Skipping."
  exit 0
fi

# Clean previous state on fresh init
rm -rf "$ZONES"/* "$KEYS"/* "$CONF"/* "$STATE/cache-resolver"/*

# Generate an ephemeral lab-fixture rndc key (never committed to git)
rndc-confgen -a -c "$CONF/rndc.key" -k rndc-key >/dev/null 2>&1
chmod 644 "$CONF/rndc.key"

echo "[init] Generating ECDSAP256SHA256 KSK/ZSK keypairs for '.', 'example.', and 'lab.example.'..."

# 1) Generate keys for lab.example.
(
  cd "$KEYS"
  dnssec-keygen -a ECDSAP256SHA256 -n ZONE lab.example. >/dev/null
  dnssec-keygen -a ECDSAP256SHA256 -f KSK -n ZONE lab.example. >/dev/null
)

# 2) Generate keys for example.
(
  cd "$KEYS"
  dnssec-keygen -a ECDSAP256SHA256 -n ZONE example. >/dev/null
  dnssec-keygen -a ECDSAP256SHA256 -f KSK -n ZONE example. >/dev/null
)

# 3) Generate keys for lab root '.'
(
  cd "$KEYS"
  dnssec-keygen -a ECDSAP256SHA256 -n ZONE . >/dev/null
  dnssec-keygen -a ECDSAP256SHA256 -f KSK -n ZONE . >/dev/null
)

# Identify key files
LAB_KSK=$(grep -l "DNSKEY 257 " "$KEYS"/Klab.example.+*.key | head -n1)
EX_KSK=$(grep -l "DNSKEY 257 " "$KEYS"/Kexample.+*.key | head -n1)
ROOT_KSK=$(grep -l "DNSKEY 257 " "$KEYS"/K.+*.key | head -n1)

# Extract DS records (SHA-256 digest type 2)
LAB_DS=$(dnssec-dsfromkey -2 "$LAB_KSK")
EX_DS=$(dnssec-dsfromkey -2 "$EX_KSK")

echo "[init] Writing unsigned zone files..."

# --- Zone: lab.example. (served by auth-ns 172.30.53.20) ---
cat > "$ZONES/db.lab.example" <<'EOF'
$TTL 300
@               IN SOA  ns1.lab.example. hostmaster.lab.example. (
                        2026113001 ; Serial
                        3600       ; Refresh
                        900        ; Retry
                        604800     ; Expire
                        120 )      ; Minimum (negative caching TTL)

@               IN NS   ns1.lab.example.
ns1             IN A    172.30.53.20

; Concrete record examples using RFC 5737 (192.0.2.0/24) and RFC 3849 (2001:db8::/32)
web             IN A    192.0.2.10
web             IN AAAA 2001:db8:1::10
www             IN CNAME web.lab.example.
app             IN A    192.0.2.20
mail            IN A    192.0.2.25
@               IN MX   10 mail.lab.example.
@               IN TXT  "v=spf1 ip4:192.0.2.25 -all"
_sip._tcp       IN SRV  10 60 5060 sip1.lab.example.
sip1            IN A    192.0.2.30
@               IN CAA  0 issue "ca.example"
EOF

# Append lab.example DNSKEYs and sign with NSEC3
for k in "$KEYS"/Klab.example.+*.key; do
  echo "\$INCLUDE $k" >> "$ZONES/db.lab.example"
done
(
  cd "$ZONES"
  dnssec-signzone -3 a1b2c3d4 -A -N INCREMENT -o lab.example. -K "$KEYS" -f "$ZONES/db.lab.example.signed" "$ZONES/db.lab.example" >/dev/null
)
# Keep clean signed backup for Exercise 5 restore
cp "$ZONES/db.lab.example.signed" "$ZONES/db.lab.example.signed.good"

# --- Zone: example. (served by tld-ns 172.30.53.11) ---
cat > "$ZONES/db.example" <<EOF
\$TTL 300
@               IN SOA  ns1.example. hostmaster.example. (
                        2026113001 ; Serial
                        3600       ; Refresh
                        900        ; Retry
                        604800     ; Expire
                        120 )      ; Minimum

@               IN NS   ns1.example.
ns1             IN A    172.30.53.11

; Signed delegation to lab.example. (NS + in-bailiwick glue + DS)
lab             IN NS   ns1.lab.example.
ns1.lab         IN A    172.30.53.20
$LAB_DS
EOF

for k in "$KEYS"/Kexample.+*.key; do
  echo "\$INCLUDE $k" >> "$ZONES/db.example"
done
(
  cd "$ZONES"
  dnssec-signzone -A -N INCREMENT -o example. -K "$KEYS" -f "$ZONES/db.example.signed" "$ZONES/db.example" >/dev/null
)

# --- Zone: . (lab root, served by root-ns 172.30.53.10) ---
cat > "$ZONES/db.root" <<EOF
\$TTL 300
.               IN SOA  a.root-servers.lab. hostmaster.root-servers.lab. (
                        2026113001 ; Serial
                        3600       ; Refresh
                        900        ; Retry
                        604800     ; Expire
                        120 )      ; Minimum

.               IN NS   a.root-servers.lab.
a.root-servers.lab. IN A 172.30.53.10

; Signed delegation to example. (NS + glue + DS)
example.        IN NS   ns1.example.
ns1.example.    IN A    172.30.53.11
$EX_DS
EOF

for k in "$KEYS"/K.+*.key; do
  echo "\$INCLUDE $k" >> "$ZONES/db.root"
done
(
  cd "$ZONES"
  dnssec-signzone -A -N INCREMENT -o . -K "$KEYS" -f "$ZONES/db.root.signed" "$ZONES/db.root" >/dev/null
)

# --- Lab root hints for recursive resolver ---
cat > "$CONF/lab-root.hints" <<'EOF'
.                       3600    IN  NS  a.root-servers.lab.
a.root-servers.lab.     3600    IN  A   172.30.53.10
EOF

# --- Lab root trust anchor for validating resolver and delv ---
# Parse flags proto alg and keydata from ROOT_KSK
ROOT_KEY_LINE=$(awk '!/^;/ && /DNSKEY/ {
  flags=$4; proto=$5; alg=$6;
  key="";
  for (i=7; i<=NF; i++) key = key $i;
  printf "%s %s %s \"%s\"", flags, proto, alg, key;
}' "$ROOT_KSK")

cat > "$CONF/lab-trust-anchors.conf" <<EOF
trust-anchors {
    "." static-key $ROOT_KEY_LINE;
};
EOF

# --- named.conf for root-ns (172.30.53.10) ---
cat > "$CONF/named-root.conf" <<'EOF'
include "/lab-state/conf/rndc.key";
controls {
    inet 127.0.0.1 port 953 allow { 127.0.0.1; } keys { "rndc-key"; };
};
options {
    directory "/var/cache/bind";
    listen-on { 172.30.53.10; 127.0.0.1; };
    listen-on-v6 { none; };
    recursion no;
    allow-query { any; };
    dnssec-validation no;
    minimal-responses no;
};
zone "." {
    type primary;
    file "/lab-state/zones/db.root.signed";
};
EOF

# --- named.conf for tld-ns (172.30.53.11) ---
cat > "$CONF/named-tld.conf" <<'EOF'
include "/lab-state/conf/rndc.key";
controls {
    inet 127.0.0.1 port 953 allow { 127.0.0.1; } keys { "rndc-key"; };
};
options {
    directory "/var/cache/bind";
    listen-on { 172.30.53.11; 127.0.0.1; };
    listen-on-v6 { none; };
    recursion no;
    allow-query { any; };
    dnssec-validation no;
    minimal-responses no;
};
zone "example" {
    type primary;
    file "/lab-state/zones/db.example.signed";
};
EOF

# --- named.conf for auth-ns (172.30.53.20) ---
cat > "$CONF/named-auth.conf" <<'EOF'
include "/lab-state/conf/rndc.key";
controls {
    inet 127.0.0.1 port 953 allow { 127.0.0.1; } keys { "rndc-key"; };
};
options {
    directory "/var/cache/bind";
    listen-on { 172.30.53.20; 127.0.0.1; };
    listen-on-v6 { none; };
    recursion no;
    allow-query { any; };
    dnssec-validation no;
    minimal-responses no;
};
zone "lab.example" {
    type primary;
    file "/lab-state/zones/db.lab.example.signed";
};
EOF

# --- named.conf for validating recursive resolver (172.30.53.30) ---
cat > "$CONF/named-resolver.conf" <<'EOF'
include "/lab-state/conf/rndc.key";
controls {
    inet 127.0.0.1 port 953 allow { 127.0.0.1; } keys { "rndc-key"; };
};
include "/lab-state/conf/lab-trust-anchors.conf";
options {
    directory "/lab-state/cache-resolver";
    listen-on { 172.30.53.30; 127.0.0.1; };
    listen-on-v6 { none; };
    recursion yes;
    allow-query { 172.30.53.0/24; 127.0.0.1; };
    allow-recursion { 172.30.53.0/24; 127.0.0.1; };
    dnssec-validation yes;
    qname-minimization off;
};
zone "." {
    type hint;
    file "/lab-state/conf/lab-root.hints";
};
EOF

# Ensure bind user can read everything and write resolver cache
chown -R root:bind "$STATE"
chmod -R g+rX "$STATE"
chmod 775 "$STATE/cache-resolver"
chmod 664 "$ZONES/db.lab.example.signed"

# Validate generated configs
named-checkconf "$CONF/named-root.conf"
named-checkconf "$CONF/named-tld.conf"
named-checkconf "$CONF/named-auth.conf"
named-checkconf "$CONF/named-resolver.conf"

touch "$CONF/.initialized"
echo "[init] Lab zones signed, DS records linked, trust anchor written, and configs validated."
