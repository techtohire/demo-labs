#!/bin/sh
set -eu
docker run --rm --label project=gnmi-graf-demo -v "$PWD:/src" -w /src golang:alpine sh -ec '
  go mod download
  CGO_ENABLED=0 go build -o router router.go'
