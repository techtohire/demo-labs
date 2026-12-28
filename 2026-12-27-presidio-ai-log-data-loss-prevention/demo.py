"""Synthetic fixtures only. The equality gate is a regression test."""
import json
import os
import sys
from pathlib import Path
import requests
import yaml
from presidio_analyzer.predefined_recognizers import EmailRecognizer, IpRecognizer
from presidio_analyzer.predefined_recognizers.third_party.basic_langextract_recognizer import BasicLangExtractRecognizer
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

mode = sys.argv[1]
rows = json.loads(Path("events.json").read_text())
engine = AnonymizerEngine()

def replace(text, hits):
    operators = {h.entity_type: OperatorConfig("replace", {
        "new_value": "[" + h.entity_type + "]"}) for h in hits}
    return engine.anonymize(text=text, analyzer_results=hits, operators=operators).text

def report(text, hits):
    for h in hits:
        print(f"{h.entity_type:14} {h.start:3}:{h.end:<3}  {h.score:.2f}  {text[h.start:h.end]}")

if mode == "control":
    text = "firmware version 10.20.30.40"
    print(text)
    report(text, IpRecognizer().analyze(text, ["IP_ADDRESS"]))
    sys.exit()

patterns = [EmailRecognizer(), IpRecognizer()]
for row in rows:
    text = row[-1]
    if mode != "raw":
        text = text.replace("email=", "email: ")
    hits = [h for p in patterns for h in p.analyze(text, p.supported_entities)]
    if mode in ("raw", "baseline"):
        print(row[1])
        report(text, hits)
    row[-1] = replace(text, hits)

batch = "\n".join(r[-1] for r in rows)
if mode in ("raw", "baseline", "preview"):
    print(batch)
    sys.exit()

if mode == "detect":
    Path("/tmp/result").unlink(missing_ok=True)
    config = yaml.safe_load(Path("model.yaml").read_text())
    provider = config["langextract"]["model"]["provider"]
    provider["kwargs"] = {"model_url": os.environ["OLLAMA_BASE_URL"]}
    path = Path("/tmp/runtime.yaml")
    path.write_text(yaml.safe_dump(config))
    model = BasicLangExtractRecognizer(config_path=str(path))
    print(model.name, model.model_id, flush=True)
    hits = model.analyze(text=batch, entities=["PERSON"])
    report(batch, hits)
    masked = replace(batch, hits)
    print(masked)
    Path("/tmp/result").write_text(json.dumps([rows, masked]))
    sys.exit()
expected = [
    ["09:01", "firewall", "deny", 443, "R17", "src=[IP_ADDRESS] email: [EMAIL_ADDRESS] owner [PERSON]"],
    ["09:02", "proxy", "block", 443, "P42", "src=[IP_ADDRESS] email: [EMAIL_ADDRESS] requested by [PERSON]"],
    ["09:03", "vpn", "fail", 1194, "V08", "src=[IP_ADDRESS] email: [EMAIL_ADDRESS] caller [PERSON]"]
]
if mode == "forward":
    source, masked = json.loads(Path("/tmp/result").read_text())
    if source != rows:
        sys.exit("STOP: input changed")
elif mode == "negative":
    masked = batch
else:
    sys.exit("Use baseline, preview, detect, forward, control or negative")
for row, detail in zip(rows, masked.splitlines(), strict=True):
    row[-1] = detail
if rows != expected:
    sys.exit("STOP: fixture mismatch. No POST attempted.")
response = requests.post("http://store:23571", json=rows, timeout=5)
response.raise_for_status()
print("Fixture matched. HTTP", response.status_code, "| rows:", len(rows))
