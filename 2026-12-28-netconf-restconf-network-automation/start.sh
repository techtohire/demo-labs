set -eu
mkdir -p /run/store
clixon_backend -f /lab/settings.xml -s init
clixon_restconf -f /lab/settings.xml -l e >/run/web.log 2>&1 &
/usr/sbin/sshd -f /lab/ssh.conf -E /run/ssh.log
echo "Started Edge management services"
