# AWS Global Accelerator Client IP Preservation for NLBs with TLS Listeners

Video: [AWS Global Accelerator Client IP Preservation for NLBs with TLS Listeners](https://youtu.be/jikOj73AYPY)

## What it demonstrates

This is how AWS Global Accelerator client IP preservation works with Network Load Balancers that use TLS listeners.

## Lab material

This video is a concept walkthrough. No lab code or configuration files were kept for it, so this folder is **README-only**. The official documentation it builds on:

- [Global Accelerator: client IP address preservation](https://docs.aws.amazon.com/global-accelerator/latest/dg/introduction-how-it-works-client-ip.html)
- [Network Load Balancers](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/network-load-balancers.html)
- [Install the AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)

There is no upstream open-source project for this topic, so there is no `upstream/` copy.

## Installation

**Prerequisites:** Linux, macOS or Windows with WSL 2 Ubuntu 24.04, `curl`, `unzip`, and an account with the cloud provider. The video itself needs no software; to follow along with the provider's command-line tooling install it like this:

```bash
# AWS CLI v2 on Linux x86_64 (official installer, latest)
curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o awscliv2.zip
unzip awscliv2.zip && sudo ./aws/install
aws --version
# credentials: use SSO or an IAM role; never paste keys into files
export AWS_PROFILE='<your profile>'    # placeholder
export AWS_REGION='<your region>'      # placeholder
```

Other versions: the CLI versions used in the video are not recorded in the lab files, so use the latest release.
