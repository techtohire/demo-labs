# Google Cloud Release Notes Deep Dive (Nov 23, 2026): Java4Shell, GKE, BigQuery, Filestore, AI

Video: [Google Cloud Release Notes Deep Dive (Nov 23, 2026): Java4Shell, GKE, BigQuery, Filestore, AI](https://youtu.be/DgAxqCslXIY)

## What it demonstrates

This is a walkthrough of the Google Cloud release notes published on Nov 23, 2026, covering the Java4Shell item and the GKE, BigQuery, Filestore and AI entries named in the title.

## Lab material

This video is a concept walkthrough. No lab code or configuration files were kept for it, so this folder is **README-only**. The official documentation it builds on:

- [Google Cloud release notes](https://cloud.google.com/release-notes)
- [Install the Google Cloud CLI](https://cloud.google.com/sdk/docs/install)

There is no upstream open-source project for this topic, so there is no `upstream/` copy.

## Installation

**Prerequisites:** Linux, macOS or Windows with WSL 2 Ubuntu 24.04, `curl`, `unzip`, and an account with the cloud provider. The video itself needs no software; to follow along with the provider's command-line tooling install it like this:

```bash
# Google Cloud CLI on Debian/Ubuntu: follow the official apt instructions
# https://cloud.google.com/sdk/docs/install#deb  (installs the package "google-cloud-cli", latest)
gcloud --version
gcloud auth login
gcloud config set project '<your project id>'    # placeholder
```

Other versions: the CLI versions used in the video are not recorded in the lab files, so use the latest release.
