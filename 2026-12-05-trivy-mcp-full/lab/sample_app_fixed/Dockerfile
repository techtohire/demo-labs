# Hardened Dockerfile (non-root user, healthcheck, slim pinned base)
FROM python:3.12-slim
RUN adduser --disabled-password --gecos "" appuser
WORKDIR /app
USER appuser
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080')" || exit 1
EXPOSE 8080
CMD ["python", "-m", "http.server", "8080"]
