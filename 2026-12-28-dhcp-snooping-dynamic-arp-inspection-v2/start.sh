set -eu
n=dhcpdai-v2-demo
docker run -d --pull never --name $n-switch --network $n-net --label owner=$n --privileged -v "$PWD:/lab:ro" -w /lab python:3.12-alpine sleep 7200
