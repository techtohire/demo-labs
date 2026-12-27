"""Run through manage.py shell in the lab. Backfill only published, validated records."""
import requests
from cyber_watch import core as c
from cyber_watch.models import CVEAlert,WatchRule,WatchRuleHit
c.fetch_latest_cves()
print("Latest feed records",CVEAlert.objects.count())
for code in ("CVE-2024-55591","CVE-2025-24472","CVE-2025-20352","CVE-2023-20198","CVE-2025-5777","CVE-2026-8452","CVE-2023-4966","CVE-2024-20439"):
 try:
  res=requests.get("https://cveawg.mitre.org/api/cve/"+code,timeout=20)
  res.raise_for_status()
  data=res.json()
  meta=data["cveMetadata"]
  assert meta["cveId"]==code and meta["state"]=="PUBLISHED"
  obj=CVEAlert(cve_id=code)
  fields=c.record_changes(obj,data)
  assert fields.get("description")
  fields["references"]=[x["url"] for x in data["containers"]["cna"].get("references",[]) if x.get("url")]
  CVEAlert.objects.update_or_create(cve_id=code,defaults=fields)
  print("Historical CVE Program record",code,fields["description"][:52])
 except Exception as e:print(code,"skipped",str(e)[:120])
c.fetch_kev()
c.fetch_epss()
for rule in WatchRule.objects.filter(is_active=True):c.record_rule_hits(rule)
print("Rule hits",WatchRuleHit.objects.count())
c.fetch_ransomware_data()
