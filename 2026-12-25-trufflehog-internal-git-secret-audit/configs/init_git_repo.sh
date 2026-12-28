#!/bin/sh
# Build Phase 1 (synthetic leaked secrets in Git history) and Phase 2 (remediated clean Git repo)
# Served via dumb HTTP Git protocol on DevOps-Git-Srv (:8000)
# NOTE: All credentials below are 100% synthetic lab test fixtures (zero real keys!).
set -e

MODE="${1:-exposed}"
REPO_ROOT="/srv/git"
BARE_DIR="$REPO_ROOT/corp-netops.git"
WORK_DIR="/tmp/netops-work"

rm -rf "$WORK_DIR" "$BARE_DIR"
mkdir -p "$WORK_DIR" "$REPO_ROOT"

cd "$WORK_DIR"
git init -q
git config user.name "NetOps CI"
git config user.email "netops@corp.example"

if [ "$MODE" = "exposed" ]; then
  # Synthetic Private RSA Key generated on the fly (never stored in repo source!)
  openssl genrsa -out deploy_rsa.pem 2048 2>/dev/null
  # Synthetic RFC/test database URI with embedded credentials & synthetic Stripe/AWS-format test fixture
  cat > app_config.env <<'ENV'
APP_ENV=staging
DATABASE_URL=postgres://netops_admin:S3cr3tLabPass2026!@10.35.20.10:5432/netopsdb
MONGO_URI=mongodb://vault_user:Sup3rLabSecret99@10.35.20.10:27017/audit
ENV
  git add deploy_rsa.pem app_config.env
  git commit -q -m "feat: initial router deploy config (accidental secret leak)"
  # Even if a developer deletes the file in a later commit, Git history still leaks it!
  git rm -q deploy_rsa.pem
  echo "APP_ENV=staging" > app_config.env
  git add app_config.env
  git commit -q -m "fix: remove key from HEAD (still leaked in git history!)"
else
  cat > app_config.env <<'ENV'
APP_ENV=production
# Remediated: credentials fetched at runtime from Prod-Vault (10.35.20.10:9000)
DATABASE_URL=${VAULT_DATABASE_URL}
DEPLOY_SSH_KEY_PATH=/run/secrets/deploy_rsa.pem
ENV
  cat > .gitignore <<'IGN'
*.pem
*.key
.env.local
IGN
  git add app_config.env .gitignore
  git commit -q -m "sec: clean history with Vault env references and .gitignore"
fi

git clone -q --bare "$WORK_DIR" "$BARE_DIR"
cd "$BARE_DIR"
git update-server-info
rm -rf "$WORK_DIR"
echo "GIT_REPO_READY mode=$MODE path=$BARE_DIR"
