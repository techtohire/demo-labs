"""Run from a work directory containing signoz-upstream at v0.129.0."""
from pathlib import Path
import re,subprocess
root=Path("signoz-upstream")
commit=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
if commit!="a8f6b8187e8d4f0f03797281a1e5668f3959e7cf":
    raise SystemExit("Use SigNoz v0.129.0")
source=root/"deploy/docker/docker-compose.yaml"
text=source.read_text().split("\n",1)[1]
text=text.replace("../common/","./signoz-upstream/deploy/common/")
text=text.replace("./otel-collector-config.yaml","./signoz-upstream/deploy/docker/otel-collector-config.yaml")
text=re.sub(r"(container_name: |name: )signoz",r"\1signoz-demo",text)
text=text.replace("container_name: signoz-demo\n","container_name: signoz-demo-ui\n")
text=text.replace('"8080:8080"','"127.0.0.1:13080:8080"')
text=text.replace("SIGNOZ_TOKENIZER_JWT_SECRET=secret","SIGNOZ_TOKENIZER_JWT_SECRET")
start=text.index("    ports:",text.index("  otel-collector:"))
end=text.index("  signoz-telemetrystore-migrator:",start)
text=text[:start]+text[end:]
extra=Path(__file__).with_name("services.yaml").read_text()
text=text.replace("\nnetworks:", "\n"+extra.rstrip()+"\nnetworks:")
text=text.replace("interval: 30s","interval: 5s").replace("retries: 3","retries: 30")
Path("stack.yaml").write_text(text)
Path("service.py").write_bytes(Path(__file__).with_name("service.py").read_bytes())
print("Created stack.yaml and service.py")
