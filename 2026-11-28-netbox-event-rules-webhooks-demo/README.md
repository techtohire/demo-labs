# NetBox Event-Driven Automation Lab (Event Rules, Webhooks & Custom Scripts)

A self-contained local Docker Compose lab for practicing NetBox event-driven automation:

- **NetBox (`v4.2.5`)** web application and **RQ background worker (`nb-events-worker`)**
- **PostgreSQL 16** and **Redis 7**
- **Local Webhook Receiver (`nb-events-receiver`)** — a lightweight Python web UI on port `8086` that displays incoming JSON payloads, HTTP headers, and live **HMAC-SHA512 (`X-Hook-Signature`)** verification
- **NetBox Custom Script (`scripts/device_onboarding.py`)** — automatically attaches the `event-automated` tag and adds an audit journal entry whenever an Event Rule triggers it

## Cost Note

**Free** — runs entirely on local Docker resources with public container images (`netboxcommunity/netbox:v4.2.5`, `postgres:16-alpine`, `redis:7-alpine`, `python:3.12-slim`). No cloud accounts or paid subscriptions are required.

## Prerequisites

- Docker Engine with Docker Compose v2
- At least 4 GB of free RAM and 5 GB of free disk space

## Quick Start

1. Start the lab stack (binds to `127.0.0.1` by default; set `BIND_IP` if running inside a lab VM):

   ```bash
   docker compose up -d
   ```

2. Wait ~60 seconds for initial database migrations, then verify all containers are healthy:

   ```bash
   docker compose ps
   ```

3. Open the two web UIs:
   - **NetBox GUI:** `http://127.0.0.1:8085` (dummy lab login: `admin` / `NetBoxLabDemo2026!`)
   - **Lab Webhook Receiver:** `http://127.0.0.1:8086`

## Lab Walkthrough

1. **Create a Webhook** (`Operations > Integrations > Webhooks > + Add`):
   - **Name:** `Lab Automation Receiver`
   - **URL:** `http://nb-events-receiver:8086/webhook`
   - **HTTP Method:** `POST`
   - **HTTP Content Type:** `application/json`
   - **Additional Headers:**
     ```text
     X-Lab-Source: netbox-demo
     X-NetBox-Event: {{ event }}
     ```
   - **Body Template:** see `examples/webhook_and_rules.json`
   - **Secret:** `lab-demo-signing-secret-2026` (dummy lab secret)
   - **SSL Verification:** unchecked (plain HTTP on the private Docker bridge)

2. **Create an Event Rule for Webhooks** (`Operations > Integrations > Event Rules > + Add`):
   - **Name:** `Active Device Webhook`
   - **Object types:** `DCIM > Device`
   - **Event types:** `Object created`, `Object updated`
   - **Conditions:**
     ```json
     {
       "and": [
         {
           "attr": "status.value",
           "value": "active"
         }
       ]
     }
     ```
   - **Action type:** `Webhook` -> `Lab Automation Receiver`

3. **Test Live Delivery & Filtering:**
   - Create an `Active` device in NetBox (`Devices > Devices > + Add`) and refresh `http://127.0.0.1:8086`. Confirm the rendered Jinja2 JSON payload and the `HMAC-SHA512 SIGNATURE VALID` badge.
   - Create a `Planned` device and confirm the condition blocks the webhook from firing.
   - Update the `Planned` device to `Active` and confirm the webhook fires with `prechange_status: "planned"` and `postchange_status: "active"`.

4. **Wire an Event Rule to the Custom Script:**
   - Verify `device_onboarding.py` is loaded under `Customization > Scripts`.
   - Create a second Event Rule (`Device Onboarding Auto-Tag`) for `DCIM > Device`, `Object created`, condition `status.value == active`, **Action type:** `Script` -> `Device Onboarding Tag & Journal`.
   - Create a new `Active` device, then inspect `Operations > Background Jobs` and the device's **Tags** and **Journal** tab.

5. **Troubleshoot a Failed Delivery:**
   - Temporarily point a test webhook at `http://nb-events-receiver:8086/webhook/fail` (returns HTTP 500) and trigger a device update.
   - Inspect `Admin > Background Tasks` in NetBox and run:
     ```bash
     docker compose logs --tail 40 nb-events-worker
     ```

## Teardown & Cleanup

Stop the containers (keeps database data):

```bash
docker compose stop
```

Remove containers, network, and volumes completely:

```bash
docker compose down -v
```

## Official References

- [NetBox Event Rules](https://netboxlabs.com/docs/netbox/features/event-rules/)
- [NetBox Event Rule Model](https://netboxlabs.com/docs/netbox/models/extras/eventrule/)
- [NetBox Webhooks](https://netboxlabs.com/docs/netbox/integrations/webhooks/)
- [NetBox Custom Scripts](https://netboxlabs.com/docs/netbox/customization/custom-scripts/)
- [netbox-community/netbox-docker](https://github.com/netbox-community/netbox-docker)

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| netbox-community/netbox-docker | https://github.com/netbox-community/netbox-docker | `43db6086490e3914816f33ecccd318416a34bfb6` | [`upstream/netbox-docker/`](upstream/netbox-docker/) |

Files over 50 MB skipped for `netbox-docker`: none.
