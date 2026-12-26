# Practice Scripts — GCP Network Connectivity Center, Cloud Router BGP & Hybrid Cloud NAT

Validated Google Cloud Terraform HCL and 4-layer `gcloud` CLI diagnostics matching the **Network Technician** deep-dive video.

## Contents
- `terraform/versions.tf`, `terraform/variables.tf`, `terraform/main.tf`:
  Provisions two global-routing VPCs (`10.30.1.0/24` in `us-central1` and `10.40.2.0/24` in `us-east1`), an NCC Hub with linked VPC spokes, a Cloud Router with `ALL_SUBNETS` + Restricted Google APIs (`199.36.153.8/30`) custom BGP advertisement, and Dynamic Port Allocation Cloud NAT (`min 64` to `max 2048` ports per VM).
- `diagnostics.sh`:
  4-layer `gcloud` verification playbook covering NCC Hub route tables, Cloud Router BGP status/MEDs, VPC routes, and Cloud NAT port mappings.

## Quick Validation
```bash
cd terraform
terraform init -backend=false
terraform validate
```

## Learn More
- Udemy Classes: https://www.udemy.com/user/ccai/
- Hands-On Architecture Help: https://www.techtohire.com/about
