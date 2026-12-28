"""Run once in a disposable upstream checkout with the three lab variables exported."""
from pathlib import Path
import os, secrets, base64, shutil
port=int(os.getenv("LAB_PORT","13002"))
url=os.environ["OLLAMA_BASE_URL"].rstrip("/")
model=os.environ["LLM_MODEL"]
assert url.startswith(("http://","https://")) and not any(c.isspace() or c in "'#$" for c in url+model)
assert 13000 <= port <= 13999
keys=dict(SEARX_HOSTNAME="searxng:8080",DB_PASSWORD=secrets.token_hex(),DB_ROOT_PASSWORD=secrets.token_hex(),
 DJANGO_SECRET_KEY=secrets.token_hex(48),CONNECTORS_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(),
 ALLOWED_HOSTS="localhost,127.0.0.1",WATCHER_URL=f"http://localhost:{port}",TZ="UTC",
 OLLAMA_MODEL="ollama_chat/"+model,OLLAMA_API_URL=url,DEFAULT_LLM_PROVIDER="ollama",
 GUNICORN_TIMEOUT="900",LLM_FALLBACK_TIMEOUT="720",LAB_PORT=str(port),
 ORGANIZATION_NAME="Northwind Regional Services")
os.umask(0o077)
with open(".env","x") as out:
 for line in Path(".env.example").read_text().splitlines():
  name=line.partition("=")[0]
  if name not in keys:print(line,file=out)
 for k,v in keys.items():print(f"{k}={v}",file=out)
shutil.copyfile(Path(__file__).with_name("compose.override.yaml"),"docker-compose.override.yml")
print("Created .env with random database passwords, Django and connector keys.")
print("Provider: Ollama   Model:",model,"  Timeout: 720 s")
