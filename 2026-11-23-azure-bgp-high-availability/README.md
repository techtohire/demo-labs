# Azure BGP High Availability: ExpressRoute, VPN, Route Server & vWAN

Video: [Azure BGP High Availability: ExpressRoute, VPN, Route Server & vWAN](https://youtu.be/HZI8n2Z5Ve4)

## What it demonstrates

This is a conceptual walkthrough of high availability for BGP in Azure across ExpressRoute, VPN Gateway, Azure Route Server and Virtual WAN.

## Lab material

This video is a concept walkthrough. No lab code or configuration files were kept for it, so this folder is **README-only**. The official documentation it builds on:

- [Azure Route Server overview](https://learn.microsoft.com/en-us/azure/route-server/overview)
- [ExpressRoute introduction](https://learn.microsoft.com/en-us/azure/expressroute/expressroute-introduction)
- [Virtual WAN overview](https://learn.microsoft.com/en-us/azure/virtual-wan/virtual-wan-about)
- [Install the Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-linux)

There is no upstream open-source project for this topic, so there is no `upstream/` copy.

## Installation

**Prerequisites:** Linux, macOS or Windows with WSL 2 Ubuntu 24.04, `curl`, `unzip`, and an account with the cloud provider. The video itself needs no software; to follow along with the provider's command-line tooling install it like this:

```bash
# Azure CLI on Debian/Ubuntu (official install script, latest)
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash
az --version
az login
az account set --subscription '<your subscription id>'    # placeholder
```

Other versions: the CLI versions used in the video are not recorded in the lab files, so use the latest release.
