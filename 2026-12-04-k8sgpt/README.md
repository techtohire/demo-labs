# k8sgpt — CNCF Kubernetes diagnostics finds 8 faults on a broken envtest cluster, explains them with gpt-4.1, answers an agent over its MCP server, then we fix 3 and re-run (8->5)

Companion lab for the Network Technician video: https://youtu.be/PSoaHPT1Lkg

- Upstream project: https://github.com/k8sgpt-ai/k8sgpt
- Upstream source copy: `upstream/k8sgpt/` (copied from https://github.com/k8sgpt-ai/k8sgpt at commit `3644ecfd4f932be3901838b35e250a95f7732114`; tag v0.4.41)
- Pinned ref: `3644ecfd4f932be3901838b35e250a95f7732114`

## What the demo does

We point k8sgpt - the CNCF Kubernetes diagnostics tool - at a deliberately broken cluster and watch it find every fault, explain each one in plain English with OpenAI gpt-4.1, and answer an AI agent's questions over its own MCP server. Then we fix three issues on its advice and re-run to watch the problem count drop.

The whole thing runs on a loopback lab: a REAL Kubernetes control plane built straight from the envtest binaries (etcd + kube-apiserver + controller-manager + scheduler) on localhost - no Docker, no cloud, no worker nodes. Every broken resource is synthetic, in a lab namespace, using documentation-only names and addresses. Nothing here touches a real cluster, and everything shown is real captured output. The one disclosed shim: modern Kubernetes rejects a truly invalid CronJob schedule at admission, so we stored a valid schedule and byte-patched it in etcd to the invalid value.

What you'll see:
- Six seeded faults: a Service with no matching pods, an Ingress pointing at a missing Service, a PersistentVolumeClaim on a non-existent StorageClass, a CronJob with an invalid schedule, a NetworkPolicy that selects nothing, and a Deployment whose pods can't be scheduled
- k8sgpt analyze (raw) catching all of them - eight problems
- The --explain flag turning each finding into a plain-English diagnosis and fix with gpt-4.1
- A gpt-4.1 agent triaging the namespace through k8sgpt's MCP server and tracing the unschedulable Deployment to its nodeSelector
- Three fixes applied on the advice, then a re-run showing the count fall from eight to five

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Binaries on ./bin: k8sgpt v0.4.41 (release tarball); setup-envtest (`go install
  sigs.k8s.io/controller-runtime/tools/setup-envtest@latest`) -> envtest k8s 1.37.0 (etcd, kube-apiserver,
  kubectl at ~/.local/share/kubebuilder-envtest/...); kube-controller-manager + kube-scheduler v1.37.0 from
  dl.k8s.io; etcdctl v3.5.17 (for the cron shim). OPENAI_API_KEY from box.

### Install steps (as used in the demo)

Install the upstream project following its README: https://github.com/k8sgpt-ai/k8sgpt

### Versions recorded

- Upstream: `3644ecfd4f932be3901838b35e250a95f7732114` (tag v0.4.41)
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (control plane + lab)**

1. Control plane on loopback (no TLS client, token auth + AlwaysAllow):
   - etcd (http://127.0.0.1:2379, data-dir on /home).
   - kube-apiserver: --etcd-servers=http://127.0.0.1:2379 --secure-port=6443 --endpoint-reconciler-type=none
     (loopback advertise-address needs this) --token-auth-file=token.csv --authorization-mode=AlwaysAllow
     --service-account-key-file/-signing-key-file=sa.pub/sa.key --disable-admission-plugins=ServiceAccount.
     NOTE: anonymous-auth is restricted to health endpoints in 1.37 (401 on /api) -> use a static token.
   - kubeconfig: server https://127.0.0.1:6443, insecure-skip-tls-verify, user token=<token.csv token>.
   - kube-controller-manager --controllers=* (need it for Deployment->RS->pods AND the endpoints/endpointslice
     controller so the no-endpoints Service is flagged) + kube-scheduler, both --leader-elect=false. The
     "extension-apiserver-authentication configmap not found" errors are benign noise.
2. Seed six broken resources in ns 'edge' (lab/broken.yaml + lab/cronjob.yaml):
   Service web-svc (selector app=nonexistent-web), Ingress web-ingress (backend missing-svc + no class),
   PVC data-pvc (storageClassName nonexistent-fast -> Pending), NetworkPolicy deny-orphan (podSelector
   app=does-not-exist), Deployment api (replicas 2, nodeSelector disktype=ssd-nonexistent -> pods Pending/
   Unschedulable; scheduler reports "no nodes available"), CronJob nightly-backup.
3. CRON SHIM (disclosed): the apiserver validates cron syntax at admission (rejects "99 99 * * *"). So create the
   CronJob with a VALID 9-char schedule "5 4 * * 0", then byte-patch etcd: read the key /registry/cronjobs/edge/
   nightly-backup via `etcdctl get -w json` (base64 -> EXACT bytes; note --print-value-only appends a trailing
   \n and corrupts a round-trip - use the json/base64 path), replace b"5 4 * * 0" with equal-length b"5 4 * * 9"
   (dow 9 > max 6 = invalid), `etcdctl put` from stdin. The apiserver does not re-validate on read, so k8sgpt
   sees the invalid schedule. (If a prior patch corrupts the object, `etcdctl del` the key before recreating.)

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/k8sgpt/`: copy of the upstream repository (no `.git`) at `3644ecfd4f932be3901838b35e250a95f7732114`.
