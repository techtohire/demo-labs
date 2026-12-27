FROM python:3.12-alpine
RUN apk add --no-cache iproute2 curl procps \
 && pip install --no-cache-dir exabgp==4.2.25
ENV exabgp_daemon_user=root exabgp_api_ack=false exabgp_log_destination=stdout
WORKDIR /lab
