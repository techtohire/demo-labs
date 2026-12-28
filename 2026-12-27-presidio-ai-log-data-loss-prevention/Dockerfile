FROM python:3.12-slim
COPY --from=upstream presidio-analyzer /src/analyzer
COPY --from=upstream presidio-anonymizer /src/anonymizer
RUN pip install --no-cache-dir '/src/analyzer[langextract]' /src/anonymizer jinja2
WORKDIR /demo
