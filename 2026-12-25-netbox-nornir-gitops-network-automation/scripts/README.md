# Practice Scripts — NetBox Source of Truth with Python Nornir & GitOps Validation

Runnable Python Nornir, Jinja2, Pytest, and GitHub Actions practice files matching the **Network Technician** deep-dive video.

## Contents
- `config.yaml`: Nornir 3 configuration using `NetBoxInventory2` and 20 parallel worker threads.
- `templates/bgp_leaf.j2`: Deterministic leaf switch BGP + BFD + prefix-list template.
- `deploy_bgp.py`: Canary-gated Nornir + NAPALM script supporting `--dry-run`, `--commit`, `--limit`, and `--verify-only` with automatic rollback on BGP assertion failure.
- `tests/test_intent.py`: Offline Pytest pre-flight suite checking private ASN uniqueness, CIDR overlap, deterministic rendering, and Jinja2 `StrictUndefined` guardrails.
- `.github/workflows/netops-gitops.yml`: Pull-request dry-run diff + main-branch canary rollout + nightly drift detection.

## Quick Offline Test
```bash
pytest -v tests/test_intent.py
```

## Learn More
- Udemy Classes: https://www.udemy.com/user/ccai/
- Hands-On Architecture Help: https://www.techtohire.com/about
