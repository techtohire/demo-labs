#!/usr/bin/env bash
# start the synthetic router console on 127.0.0.1:8088 in the background with a fresh random admin password
# (the password is kept in a 0600 file for the agent runner; it is never printed and never sent to the model)
cd "$HOME/browseruse-lab"; mkdir -p out
umask 077; .venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(18))' > .admin_pw; umask 022
ROUTER_ADMIN_PASSWORD="$(cat .admin_pw)" setsid nohup .venv/bin/python lab/router_app.py --port 8088 > out/router_app.log 2>&1 < /dev/null &
echo $! > out/router.pid
for i in $(seq 1 40); do curl -s http://127.0.0.1:8088/api/health >/dev/null && break; sleep 0.5; done
echo "router console listening:"; ss -ltn | grep '127.0.0.1:8088 '; curl -s http://127.0.0.1:8088/api/health; echo
