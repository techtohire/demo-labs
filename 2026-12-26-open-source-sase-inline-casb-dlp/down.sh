set -eu
docker compose -p sase-casb-dlp-demo down -v --remove-orphans
source tools.sh
inventory
