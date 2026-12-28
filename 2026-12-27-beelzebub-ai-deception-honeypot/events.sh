#!/bin/bash
set -eu
docker compose -p beelzebub-demo logs --no-log-prefix decoy |
  jq -Rr --arg protocol "$1" '
    fromjson? | .event | select(.Protocol == $protocol) |
    if .Protocol == "SSH" then
      [.DateTime,.SourcePort,.Msg,.Command,.CommandOutput]
    else
      [.DateTime,.HTTPMethod,.RequestURI,(.UserAgent | split(" ")[0])]
    end | @tsv' | tail -6
