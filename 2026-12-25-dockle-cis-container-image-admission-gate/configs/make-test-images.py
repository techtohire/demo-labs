#!/usr/bin/env python3
import hashlib, io, json, os, tarfile

os.makedirs("/opt/images", exist_ok=True)

def build_tar(out_path, repo_tag, cfg_dict, files_map):
    lbuf = io.BytesIO()
    with tarfile.open(fileobj=lbuf, mode="w") as ltf:
        for fpath, content in files_map.items():
            b = content.encode()
            ti = tarfile.TarInfo(fpath)
            ti.size = len(b)
            ltf.addfile(ti, io.BytesIO(b))
    lbytes = lbuf.getvalue()
    lsha = hashlib.sha256(lbytes).hexdigest()

    cfg_dict["rootfs"] = {"type": "layers", "diff_ids": [f"sha256:{lsha}"]}
    cbytes = json.dumps(cfg_dict).encode()
    csha = hashlib.sha256(cbytes).hexdigest()
    manifest = [{"Config": f"{csha}.json", "RepoTags": [repo_tag], "Layers": [f"{lsha}/layer.tar"]}]
    mbytes = json.dumps(manifest).encode()

    with tarfile.open(out_path, "w") as tf:
        for name, data in [(f"{csha}.json", cbytes), ("manifest.json", mbytes), (f"{lsha}/layer.tar", lbytes)]:
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))

# 1) Critical image: baked SSH private key + AWS secret env + root user
build_tar(
    "/opt/images/critical-secret-app.tar",
    "corp/critical-secret-app:latest",
    {
        "architecture": "amd64", "os": "linux",
        "config": {
            "User": "root",
            "Env": ["AWS_SECRET_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE", "DB_PASSWORD=changeme123"],
            "ExposedPorts": {"22/tcp": {}}
        },
        "history": [{"created_by": "ADD http://example.com/app.tgz /app"}]
    },
    {"etc/app.conf": "env=dev\n", "root/.ssh/id_rsa": "-----BEGIN OPENSSH PRIVATE KEY-----\nFAKE-LAB-KEY\n-----END OPENSSH PRIVATE KEY-----\n"}
)

# 2) Root-only image: runs as root without HEALTHCHECK
build_tar(
    "/opt/images/root-nohealth-app.tar",
    "corp/root-nohealth-app:v1.0",
    {
        "architecture": "amd64", "os": "linux",
        "config": {"User": "root", "Env": ["APP_ENV=staging"]},
        "history": [{"created_by": "COPY app /app"}]
    },
    {"etc/app.conf": "env=staging\n"}
)

# 3) Hardened CIS-compliant image: non-root UID 10001, clean env, HEALTHCHECK
build_tar(
    "/opt/images/hardened-netops-app.tar",
    "corp/hardened-netops-app:v1.2.0",
    {
        "architecture": "amd64", "os": "linux",
        "config": {
            "User": "10001:10001",
            "Env": ["APP_ENV=production"],
            "Healthcheck": {"Test": ["CMD", "/bin/true"]}
        },
        "history": [{"created_by": "COPY app /app"}]
    },
    {"etc/app.conf": "env=production\n"}
)
print("Built 3 Docker image tarballs under /opt/images/")
