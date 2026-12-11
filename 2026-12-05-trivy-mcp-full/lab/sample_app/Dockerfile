# Synthetic misconfigured Dockerfile for local Trivy MCP Server IaC/misconfig lab
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
EXPOSE 8080
CMD ["python", "-m", "http.server", "8080"]
