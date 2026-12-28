from threats_watcher.models import Source,PostUrl,TrendyWord,Summary
from cyber_watch.models import CVEAlert,WatchRule,WatchRuleHit,RansomwareVictim
for m in (Source,PostUrl,TrendyWord,Summary,CVEAlert,WatchRule,WatchRuleHit,RansomwareVictim):
 print(m.__name__,m.objects.count())
print("In KEV",CVEAlert.objects.filter(exploited=True).count())
print("With EPSS",CVEAlert.objects.filter(epss__isnull=False).count())
for hit in WatchRuleHit.objects.filter(hit_type="cve")[:12]:
 v=CVEAlert.objects.filter(cve_id=hit.object_id).first()
 if v:print(hit.rule.name,hit.matched_keywords,v.cve_id,"KEV",v.exploited,"EPSS",v.epss)
for s in Summary.objects.all()[:4]:print(s.type,s.ai_model)

from connectors.models import ConnectorEvent
for event in ConnectorEvent.objects.filter(kind__in=["ai","test"]).order_by("-id")[:6]:
 print(event.kind,event.connector_id,"success",event.ok,event.subject[:50],round(event.duration or 0,1),"s")
