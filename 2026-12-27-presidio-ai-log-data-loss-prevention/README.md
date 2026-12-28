# Preventing sensitive data leaks from network logs with Presidio and AI

This small regression lab uses fictional firewall, proxy and VPN records. It compares two built-in recognizers with a second pass through BasicLangExtractRecognizer in [data-privacy-stack/presidio](https://github.com/data-privacy-stack/presidio). It then checks the exact output before posting it to a separate SQLite receiver.

Use synthetic data only. The worker prints original values for review, saves intermediate text in its temporary filesystem and sends names to the configured model. The receiver has no authentication or TLS. Neither service publishes a host port. Keep this isolated and remove both services after the exercise.

## Build from a separate checkout

Run each command separately in Bash from this dated directory. Use Docker with Compose v2.17 or newer and BuildKit, Git, outbound dependency access and a trusted Ollama server reachable from the worker. Reserve the project name presidio-demo and the network presidio-demo-net for this lab. Start with an empty site-specific data volume. The store listens on TCP 23571 inside the Compose network only.

Create a temporary source directory outside the lab repository.

```bash
export PRESIDIO_SRC="$(mktemp -d)"
```

Clone the upstream fork into that directory.

```bash
git clone https://github.com/data-privacy-stack/presidio "$PRESIDIO_SRC"
```

Use the tested revision.

```bash
git -C "$PRESIDIO_SRC" checkout a4ed7289a0c0d2b5d5042951af1cb8c55681d6dd
```

Replace the example host with your approved Ollama endpoint. Use the server root, without a version suffix. The model in model.yaml must already be available there.

```bash
export OLLAMA_BASE_URL=http://ollama.example.test:11434
```

Build both Python packages from source. This run used Presidio 2.2.366, LangExtract 1.7.3 and spaCy 3.8.21. Transitive dependency versions may change.

```bash
docker compose -p presidio-demo build worker
```

Start the worker and store from the same local image.

```bash
docker compose -p presidio-demo up -d --no-build
```

On subsequent starts of stopped containers, use `docker compose -p presidio-demo start worker store`. Recreate the worker if you change the environment.

## Follow the data

Read the source fields in order. Each row contains time, sensor, action, destination port, rule and detail.

```bash
cat events.json
```

Inspect the raw spans. The email recognizer consumed the label and equals sign in our run.

```bash
docker exec presidio-demo-worker python demo.py raw
```

Compare the normalized baseline. A colon and space separate the key from the address before offsets are calculated. Expect three email and three IP matches. The two selected recognizers leave names intact.

```bash
docker exec presidio-demo-worker python demo.py baseline
```

Check the false positive control. A firmware version also scored 0.60 as an IP address. A higher threshold would suppress the intended matches too.

```bash
docker exec presidio-demo-worker python demo.py control
```

Review the text sent for inference. The language model also receives the instruction in task.j2 and the example in example.yaml.

```bash
docker exec presidio-demo-worker python demo.py preview
```

Run the model. It may take several minutes to start. The name offsets refer to the joined, partially masked text. Model results can vary. Check that all three names were captured. If detection fails, stop and diagnose it before forwarding.

```bash
docker exec presidio-demo-worker python demo.py detect
```

Deliberately submit incomplete output to the local check. Exit status 1 and a STOP message are expected.

```bash
docker exec presidio-demo-worker python demo.py negative
```

Verify zero stored rows on a clean run.

```bash
docker exec presidio-demo-store python store.py "SELECT count(*) FROM events"
```

Forward the saved result only if the original input still matches and the reconstructed rows exactly match the reviewed fixture. Expect HTTP 204.

```bash
docker exec presidio-demo-worker python demo.py forward
```

Verify the three records from the destination.

```bash
docker exec presidio-demo-store python store.py "SELECT * FROM events ORDER BY stamp"
```

Check operational utility. Expect two events on port 443 and one on 1194.

```bash
docker exec presidio-demo-store python store.py "SELECT port,count(*) FROM events GROUP BY port"
```

## Limits and troubleshooting

- If a label disappears, compare the raw and normalized start and end positions. Use a device-specific parser for real formats.
- If names are missing, verify the server root, model tag, provider, entity mapping and literal text alignment. The score is a recognizer output. Three names give no estimate of production accuracy.
- If the POST fails, check Compose service status, the receiver and its volume. Avoid logging sensitive request bodies. Never resend unmasked text as a fallback.
- The expected rows in demo.py are a test oracle, not a general privacy filter. For a fourth fictional event, add a unique rule and a manually reviewed expected row. Test both missing and excess replacements.
- The store uses rule as a primary key for repeatable exercises. Multiple events for one rule overwrite each other. Use unique event IDs in a real system. The typed markers cannot correlate individual users. See rollout.txt for the release checks.

## Clean up

This removes the lab containers, network and database volume.

```bash
docker compose -p presidio-demo down -v
```

If the local image was created for this run and is unused elsewhere, remove it.

```bash
docker image rm presidio-demo-worker:local
```

The temporary upstream checkout remains separate. Remove it when you no longer need the source.
