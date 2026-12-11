#!/usr/bin/env bash
set -euo pipefail

git config --global init.defaultBranch main
git config --global user.name "NetOps Lab"
git config --global user.email "netops@lab.internal"

init_bare_repo() {
    local repo="$1"
    if [ ! -d "/srv/git/${repo}.git" ]; then
        git init --bare "/srv/git/${repo}.git"
        git -C "/srv/git/${repo}.git" config http.receivepack true
        git -C "/srv/git/${repo}.git" config uploadpack.allowReachableSHA1InWant true
        local tmpdir
        tmpdir=$(mktemp -d)
        git clone "/srv/git/${repo}.git" "$tmpdir"
        echo "# ${repo}" > "${tmpdir}/README.md"
        if [ "${repo}" = "gc-jinja-templates" ] && [ -d /seed/templates ]; then
            cp -r /seed/templates/* "${tmpdir}/"
        fi
        git -C "$tmpdir" add -A
        git -C "$tmpdir" commit -m "Initial seed for ${repo}"
        git -C "$tmpdir" push origin main
        rm -rf "$tmpdir"
    fi
}

init_bare_repo "gc-backups"
init_bare_repo "gc-intended"
init_bare_repo "gc-jinja-templates"

chown -R nginx:nginx /srv/git
rm -f /run/fcgiwrap.sock
spawn-fcgi -s /run/fcgiwrap.sock -u nginx -g nginx -- /usr/bin/fcgiwrap
chmod 666 /run/fcgiwrap.sock

exec nginx -g "daemon off;"
