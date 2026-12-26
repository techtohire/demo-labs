# Practice Scripts — Streaming Telemetry with gNMI, OpenConfig, Telegraf & Prometheus

Runnable Telegraf, Prometheus, PromQL alert rules, and gNMIc verification scripts matching the **Network Technician** deep-dive video.

## Contents
- `telegraf/telegraf.conf`: Dial-in TLS `inputs.gnmi` with OpenConfig `SAMPLE` (10s counters, 30s optical DOM) and `ON_CHANGE` (link status & BGP neighbor state) + `outputs.prometheus_client` with `string_as_label = true`.
- `prometheus/prometheus.yml`: Scrape configuration for HA gNMI collector pair (`10.60.0.20:9273`, `10.60.0.21:9273`).
- `prometheus/network_alerts.yml`: PromQL alert rules for rising CRC errors, BGP session down, low optical Rx power (`<-14 dBm`), and collector health.
- `verify-telemetry.sh`: 4-layer diagnostic script using `gnmic`, `telegraf --test`, `promtool`, and Prometheus TSDB cardinality API.

## Learn More
- Udemy Classes: https://www.udemy.com/user/ccai/
- Hands-On Architecture Help: https://www.techtohire.com/about
