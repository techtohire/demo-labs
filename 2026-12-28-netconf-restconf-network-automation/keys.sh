set -eu
cd /run
umask 077
ssh-keygen -q -t ed25519 -N '' -f host
ssh-keygen -q -t ed25519 -N '' -f visitor
echo "[127.0.0.1]:830 $(cat host.pub)" > known
mkdir -p /root/.ssh
echo "restrict,command=\"/usr/local/bin/clixon_netconf -f /lab/settings.xml\" $(cat visitor.pub)" > /root/.ssh/authorized_keys
passwd -d root >/dev/null
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 -subj /CN=Issuer -keyout issuer.key -out issuer.crt
for id in web visitor; do
  openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -subj /CN=$id -keyout $id.key -out $id.req
  echo 'subjectAltName=IP:127.0.0.1' > web.ext
  : > visitor.ext
  openssl x509 -req -days 1 -in $id.req -CA issuer.crt -CAkey issuer.key -CAcreateserial -extfile $id.ext -out $id.crt
done
echo "Created temporary keys and certificates"
