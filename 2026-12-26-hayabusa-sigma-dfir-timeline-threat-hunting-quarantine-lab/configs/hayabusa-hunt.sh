#!/bin/sh
# Reference Yamato-Security/hayabusa v4.6.0 hunt command run on Hayabusa-SOC-Hunter
set -eu
cd /opt/hayabusa
./hayabusa dfir-timeline \
  -f /var/log/soc-ingest/dmz-events.jsonl \
  -r /opt/hayabusa/rules/sigma -J -w -Q -C -U \
  -t jsonl -o /var/log/soc-ingest/hayabusa-timeline.jsonl \
  -H /var/log/soc-ingest/hayabusa-report.html \
  -q
