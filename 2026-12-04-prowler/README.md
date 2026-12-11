# Prowler — AI agent triages cloud posture findings against a mock AWS account (no cloud account)

Companion lab for the Network Technician video: https://youtu.be/v3ikfTFxan8

- Upstream project: https://github.com/prowler-cloud/prowler
- Upstream source: NOT copied (repository is larger than ~300 MB). Clone it at the pinned commit: `git clone https://github.com/prowler-cloud/prowler && cd prowler && git checkout dc8ad4a80bf88e2a238d7a6b28a1f06870d75472` (tag 5.54.0)
- Pinned ref: `dc8ad4a80bf88e2a238d7a6b28a1f06870d75472`

## What the demo does

Prowler, one of the most widely used open-source cloud security tools, scans an Amazon cloud account for risky configuration, and then an AI agent prioritizes the findings the way a network engineer would, fixes them, and rescans to prove the fixes worked. There is no real cloud account anywhere here: Prowler scans a mock AWS server running on the loopback interface, seeded with deliberately risky resources, with its client pointed at that local mock so every API call stays on the machine.

Prowler finds nine failures (one critical, eight high): a security group that allows SSH, RDP, and a database port in from the entire internet, a publicly readable storage bucket with Block Public Access disabled, two unencrypted disk volumes with account default encryption off, and a service identity that has console sign-in but no multi-factor authentication. GPT-4.1 then reads Prowler's findings, ranks them for a network and security engineer (internet-exposed services first, then public data, then identity, then encryption at rest), explains the blast radius of each, and remediates them on the mock account: restricting the security group to an admin network, locking down the bucket, removing the console sign-in, and enabling default encryption. A rescan confirms the result, dropping nine failures to two, with the two remaining (pre-existing unencrypted volumes that cannot be encrypted in place) honestly flagged as follow-ups.

Disclosures shown on screen: no real cloud account is used; everything runs against a mock on loopback with synthetic, documentation-only addresses. Prowler's own MCP server and its Lighthouse AI feature both require the Prowler application API (hosted or self-hosted), which is not an offline path here, so the agent works over Prowler's findings file. This is a live-account posture scan, distinct from an earlier video where an agent reviewed infrastructure-as-code before deployment. All output is captured from a real run.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12 venv.
- An OpenAI API key (box injects OPENAI_API_KEY; the agent uses `from openai import OpenAI` with model gpt-4.1).
- No cloud account or credentials — fake creds (test/test) + a moto mock are all that's needed.

### Install steps (as used in the demo)

**Install**

`uv venv --python 3.12 pv_env && uv pip install --python pv_env/bin/python prowler 'moto[server]' openai`
(prowler 5.54.0, moto 5.2.6 used here.)

### Versions recorded

- Upstream: `dc8ad4a80bf88e2a238d7a6b28a1f06870d75472` (tag 5.54.0)
- Python / Node / tool versions mentioned in the notes: `Python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

1. Start a moto mock + seed risky resources (see seed.py):
   - ThreadedMotoServer on 127.0.0.1:5055.
   - Seed via boto3 (endpoint_url=http://127.0.0.1:5055, region us-east-1, creds test/test):
     a security group with 0.0.0.0/0 ingress on 22/3389/5432; a subnet + an EC2 instance USING that SG (so it is
     "in use"); an unencrypted EBS volume; a public-read S3 bucket (no Block Public Access); an IAM user with a
     login profile (console access) and no MFA.
2. Scan with Prowler pointed at the mock:
   `AWS_ENDPOINT_URL=http://127.0.0.1:5055 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1 \
    prowler aws --check <scoped check ids> --region us-east-1 -M json-ocsf -o out --output-filename prowler_scan1`
   Scope to the checks matching what you seeded, e.g.:
   ec2_securitygroup_allow_ingress_from_internet_to_tcp_port_22 / _3389 / _postgres_5432,
   ec2_ebs_volume_encryption, ec2_ebs_default_encryption, s3_bucket_public_access,
   s3_bucket_level_public_access_block, iam_user_mfa_enabled_console_access.
3. Agent (agent.py): gpt-4.1 reads out/prowler_scan1.ocsf.json, prioritizes/explains, and calls boto3-backed
   remediation tools (restrict SG to admin CIDR 192.0.2.0/24, S3 Block Public Access + private ACL, delete the
   IAM login profile, enable EBS default encryption), then reruns Prowler and reports before/after.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- Upstream copy omitted: the repository exceeds ~300 MB. Clone it yourself: `git clone https://github.com/prowler-cloud/prowler && cd prowler && git checkout dc8ad4a80bf88e2a238d7a6b28a1f06870d75472`.
