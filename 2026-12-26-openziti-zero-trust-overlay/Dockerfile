FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl openssh-client openssh-server unzip iproute2 jq && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_* && mkdir -p /run/sshd && useradd -m mike
RUN curl -fsSL --retry 3 https://github.com/openziti/ziti/releases/download/v2.0.9/ziti-linux-amd64-2.0.9.tar.gz -o /tmp/z.tgz && tar xzf /tmp/z.tgz -C /usr/local/bin && rm /tmp/z.tgz && ziti version
RUN curl -fsSL --retry 3 https://github.com/openziti/ziti-tunnel-sdk-c/releases/download/v1.22.1/ziti-edge-tunnel-Linux_x86_64.zip -o /tmp/t.zip && unzip -j /tmp/t.zip -d /usr/local/bin && chmod +x /usr/local/bin/ziti-edge-tunnel && rm /tmp/t.zip
