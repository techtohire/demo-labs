FROM iol-xe/iol-xe:17-18-02 AS iol
FROM debian:12
RUN apt-get update && apt-get install -y --no-install-recommends python3 iproute2 iputils-ping && rm -rf /var/lib/apt/lists/*
COPY --from=iol /.iourc /.iourc
COPY --from=iol /etc/hostid /etc/hostid
COPY --from=iol /x86_64_crb_linux-adventerprisek9-ms.iol /x86_64_crb_linux-adventerprisek9-ms.iol
COPY --from=iol /binary.iol /binary.iol
COPY --from=iol /iol-runner /iol-runner
COPY iol-bridge.py /usr/local/bin/iol-bridge.py
COPY iol-cli /usr/local/bin/iol-cli
ENTRYPOINT ["/usr/bin/python3", "/usr/local/bin/iol-bridge.py"]
