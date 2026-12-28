set -eu
echo "Installing build tools, secure clients and network tools"
apk add --no-cache build-base flex bison curl-dev openssl-dev openssh openssl curl shadow iproute2 >/tmp/packages.log
tail -1 /tmp/packages.log
adduser -D -H -G www-data www-data
