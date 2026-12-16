# CI Node Software Versions and SHA-256 Checksums

Pinned official upstream release binaries installed and verified live on the `ci` node (`10.20.0.50`) by `ci/install_opa_conftest.sh`.

| Tool | Version / Tag | Asset | Download URL | Upstream Checksum URL | Verified Archive / Download SHA-256 | Installed Binary SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| Open Policy Agent (OPA) | `v1.23.2` (Rego `v1`, Go `go1.27.5`, commit `9ac2f8c92bde3bc3e5fce0d115c60351b5fc3568`) | `opa_linux_amd64_static` | `https://github.com/open-policy-agent/opa/releases/download/v1.23.2/opa_linux_amd64_static` | `https://github.com/open-policy-agent/opa/releases/download/v1.23.2/opa_linux_amd64_static.sha256` | `287fd4055e516c612d6beaf04d29413cdea2c3bcbac57d8e0b385f83ec025c5b` | `287fd4055e516c612d6beaf04d29413cdea2c3bcbac57d8e0b385f83ec025c5b` (`/usr/local/bin/opa`) |
| Conftest | `v0.71.1` (embedded OPA `1.21.1`) | `conftest_0.71.1_Linux_x86_64.tar.gz` | `https://github.com/open-policy-agent/conftest/releases/download/v0.71.1/conftest_0.71.1_Linux_x86_64.tar.gz` | `https://github.com/open-policy-agent/conftest/releases/download/v0.71.1/checksums.txt` | `c3f6b2a753bd56e377a1e51a95ae3e057f926f2e9139f7d5b5dfbbaf810f7985` | `3a86abbf1564b4d15c228792d469dafac70abd5c7c7fb7c36fdba299832b1ef1` (`/usr/local/bin/conftest`) |
| rsyslog | `8.2312.0` (Ubuntu 24.04 package `8.2312.0-3ubuntu9.7`) | `imudp` UDP/514 listener | Ubuntu 24.04 main repository | N/A (apt package) | N/A | Listening on `0.0.0.0:514` and `[::]:514`, remote logs -> `/var/log/network-devices.log` |

## Live Verification Output on `ci`

```text
opa_linux_amd64_static: OK
conftest_0.71.1_Linux_x86_64.tar.gz: OK

Version: 1.23.2
Build Commit: 9ac2f8c92bde3bc3e5fce0d115c60351b5fc3568
Build Timestamp: 2026-12-09T21:48:56Z
Go Version: go1.27.5
Platform: linux/amd64
Rego Version: v1
WebAssembly: available

Conftest: 0.71.1
OPA: 1.21.1

287fd4055e516c612d6beaf04d29413cdea2c3bcbac57d8e0b385f83ec025c5b  /usr/local/bin/opa
3a86abbf1564b4d15c228792d469dafac70abd5c7c7fb7c36fdba299832b1ef1  /usr/local/bin/conftest
```
