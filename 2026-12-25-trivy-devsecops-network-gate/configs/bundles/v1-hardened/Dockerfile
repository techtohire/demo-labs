FROM alpine:3.20.3
RUN adduser -D appuser
USER appuser
HEALTHCHECK CMD true
CMD ["echo", "hardened non-root runtime"]
