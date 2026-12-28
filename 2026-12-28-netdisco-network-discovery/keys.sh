set -eu
umask 077
test ! -e .env || exit 1
printf 'READ_KEY=%s\nDB_KEY=%s\n' "$(openssl rand -hex 12)" "$(openssl rand -hex 20)" > .env
