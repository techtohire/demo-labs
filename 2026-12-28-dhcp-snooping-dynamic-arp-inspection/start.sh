#!/bin/sh
set -eu
docker network create --label lesson=dhcpdai-demo dhcpdai-demo-net
docker run -d --name dhcpdai-demo-switch --label lesson=dhcpdai-demo --network dhcpdai-demo-net --privileged -v "$PWD:/lab:ro" -w /lab python:3.12-alpine sleep infinity
