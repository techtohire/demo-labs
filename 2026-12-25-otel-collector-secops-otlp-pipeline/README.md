# OpenTelemetry Collector v0.167.0 SecOps OTLP/HTTP Telemetry Pipeline in GNS3

Watch the demo: https://www.youtube.com/watch?v=qKyfU_3fyDU

## Overview

Watch a 100% REAL-SCREEN GNS3 SecOps masterclass deploying open-telemetry/opentelemetry-collector v0.167.0 (7,926★) alongside live internet installations of supporting Prometheus v3.2.1 and Grafana OSS v11.5.2! Validate dual logs+metrics YAML with otelcol validate, emit OTLP/HTTP JSON security alerts & threat metrics, walk through real Google Chrome Prometheus Targets (:9090) & Grafana OTel Dashboard (:3000) glowing RED on 2 critical alerts & 42 blocked flows, block WAN OTLP spoofing (:4318/:8889), and take our 3-question Knowledge Check Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-firewall.sh, emit_otlp.py, otelcol-config.yaml
- `gns3/` — otel-collector-secops-otlp-pipeline.gns3, otel-collector-secops-otlp-pipeline.gns3project, topology.json, topology.png
- `README.md` (this file)
- `demo-walkthrough.md`
- `otel-collector-secops-otlp-pipeline-chapters.txt`
- `otel-collector-secops-otlp-pipeline-youtube-description.txt`

These files accompany the video on the Network Technician channel.
