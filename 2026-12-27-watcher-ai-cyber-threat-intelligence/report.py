"""Run from the private checkout. Supply a plain text analyst note and output path."""
import subprocess as sp,sys,json,html,datetime,pathlib,re
note=pathlib.Path(sys.argv[1]).read_text(encoding="utf8").strip()
if not note:raise SystemExit("Provide an analyst review note.")
query="""
import json
from cyber_watch.models import WatchRuleHit,CVEAlert
from threats_watcher.models import Summary
rows=[]
for h in WatchRuleHit.objects.filter(hit_type='cve',rule__is_active=True):
 v=CVEAlert.objects.filter(cve_id=h.object_id).first()
 if v:rows.append([v.cve_id,v.exploited,v.epss,v.epss_percentile,h.rule.name,v.products,h.matched_keywords])
s=Summary.objects.filter(type='weekly_summary').order_by('-id').first()
print('EXPORT '+json.dumps([rows,s.ai_model if s else None]))
"""
data=sp.check_output(['docker','compose','-p','watcher-v2-demo','exec','-T','watcher','python','manage.py','shell','-c',query],text=True)
rows,model=json.loads(next(x[7:] for x in data.splitlines() if x.startswith('EXPORT ')))
import os
expected=os.environ["LLM_MODEL"]
if model not in (expected,"ollama_chat/"+expected):raise SystemExit("Check weekly model and delivery history before export.")
if not rows:raise SystemExit("No active CVE matches. Check collection and rule scope.")
e=html.escape
doc="""<!doctype html><html lang=en><meta charset=utf-8><title>Northwind | Analyst report</title>
<style>body{max-width:1120px;margin:56px auto;padding:0 40px;color:#112b47;font:23px/1.5 'Segoe UI',sans-serif}
h1{font-size:54px;margin:5px 0}h2{font-size:31px;margin:18px 0 6px}
small,b{color:#00695f;font-weight:700}a{color:#174e97}p{margin:9px 0}
section{break-inside:avoid;border-top:2px solid #c6d6e2;padding-bottom:17px}
aside{background:#edf7f6;padding:18px 26px;white-space:pre-line;margin:22px 0} @media print{body{font-size:13px;margin:0}h1{font-size:29px}h2{font-size:17px}}</style>
<small>NORTHWIND REGIONAL SERVICES &nbsp; / &nbsp; SECURITY OPERATIONS</small>
<h1>Network patch priorities</h1>"""
doc+=f"<p>Reviewed {datetime.datetime.now(datetime.timezone.utc).date()} UTC · Fictional inventory · Historical CVEs included</p>"
doc+="<p>Highest-ranked match per rule. Check installed versions and exposure before patching. Other hits remain in Watcher.</p>"
seen=set()
actions={'Northwind Edge':'Check FortiOS and FortiProxy versions against the Fortinet advisory. Apply the relevant fix and review admin activity.',
'Northwind Remote':'Confirm the affected gateway configuration. Follow the vendor remediation and session guidance for that CVE.',
'Northwind Campus':'Verify the affected IOS XE feature and release. Restrict management access and schedule the vendor fix.'}
for code,kev,score,pct,rule,products,keywords in sorted(rows,key=lambda x:(-int(x[1]),-(x[2] if x[2] is not None else -1),x[0])):
 if rule in seen or not re.fullmatch('CVE-[0-9]{4}-[0-9]+',code):continue
 seen.add(rule)
 product=', '.join(str(x) for x in (products or keywords))
 rank='unavailable' if pct is None else f'{pct*100:.3f}%'
 prob='unavailable' if score is None else f'{score:.5f}'
 doc+=f'<section><h2>{len(seen):02} &nbsp; {code} · {e(product)}</h2>'
 doc+=f'<b>{e(rule)} &nbsp; / &nbsp; KEV {"Yes" if kev else "unflagged"} · EPSS {prob} · Percentile {rank}</b>'
 doc+=f'<p>{e(actions.get(rule,"Verify applicability and consult the vendor advisory."))}</p>'
 doc+=f'<a href="https://www.cve.org/CVERecord?id={code}">CVE record</a> &nbsp; <a href="https://www.cisa.gov/known-exploited-vulnerabilities-catalog?field_cve={code}">CISA KEV</a> &nbsp; <a href="https://api.first.org/data/v1/epss?cve={code}">FIRST EPSS</a></section>'
 print(code,rule,prob)
doc+=f'<aside><b>Analyst review · Weekly report attribution: {e(model or "unavailable")}</b>\n{e(note)}</aside></html>'
pathlib.Path(sys.argv[2]).write_text(doc,encoding="utf8")
print("Wrote",sys.argv[2])
