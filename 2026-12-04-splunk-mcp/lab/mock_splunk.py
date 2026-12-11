"""DISCLOSED LAB SHIM: a minimal mock of the Splunk management REST API (:8089) on
loopback, seeded with a SYNTHETIC Windows intrusion. The UNMODIFIED Splunk MCP server
(splunk/splunk-mcp-server2) talks to this instead of a real Splunk. No real data. The
MCP tool calls and the gpt-4o SOC analyst's reasoning are real; only the SIEM is mocked."""
import json, ssl, re, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HOST="FIN-WS-07"; USER="svc_backup"; SRC="198.51.100.74"; DC="FIN-DC-01"; C2="203.0.113.55"
T="2026-12-04T13:%02d:%0sZ"
def t(m,s): return f"2026-12-04T13:{m:02d}:{s:02d}-08:00"

JOBS={}
EVENTS=[]
# 1) Brute force: many 4625 failed logons for svc_backup
for i in range(18):
    EVENTS.append({"index":"wineventlog","sourcetype":"WinEventLog:Security","host":HOST,
        "_time":t(14,10+i),"EventCode":"4625","account":USER,"src_ip":SRC,"Logon_Type":"3",
        "signature":"An account failed to log on",
        "_raw":f"12/04/2026 01:14:{10+i} PM LogName=Security EventCode=4625 Message=An account failed to log on. Account Name: {USER} Source Network Address: {SRC} Logon Type: 3 Status: 0xC000006A"})
# 2) Valid account: one 4624 success right after
EVENTS.append({"index":"wineventlog","sourcetype":"WinEventLog:Security","host":HOST,
    "_time":t(14,31),"EventCode":"4624","account":USER,"src_ip":SRC,"Logon_Type":"3",
    "signature":"An account was successfully logged on",
    "_raw":f"12/04/2026 01:14:31 PM LogName=Security EventCode=4624 Message=An account was successfully logged on. Account Name: {USER} Source Network Address: {SRC} Logon Type: 3"})
# 3) Sysmon process creation: encoded powershell, rundll32, net user (discovery), schtasks (persistence)
SYS=[("powershell.exe","./lab -NoP -W Hidden -Enc SQBFAFgAIAAoAE4AZQB3AC0ATwBiAGoAZQBjAHQA","services.exe",15,5),
     ("rundll32.exe","./lab ./lab","powershell.exe",15,22),
     ("net.exe","net.exe user svc_backup /domain","powershell.exe",15,40),
     ("schtasks.exe","schtasks.exe /create /tn \"OneDriveSync\" /tr \"rundll32 u.dll,Start\" /sc onlogon /ru SYSTEM","powershell.exe",16,8)]
for img,cmd,parent,mm,ss in SYS:
    EVENTS.append({"index":"sysmon","sourcetype":"XmlWinEventLog:Microsoft-Windows-Sysmon/Operational","host":HOST,
        "_time":t(mm,ss),"EventCode":"1","User":USER,"Image":img,"CommandLine":cmd,"ParentImage":parent,
        "_raw":f"EventCode=1 ProcessCreate Image={img} CommandLine={cmd} ParentImage={parent} User={HOST}\\{USER}"})
# 4) Sysmon network connection: powershell -> external C2 on 443
EVENTS.append({"index":"sysmon","sourcetype":"XmlWinEventLog:Microsoft-Windows-Sysmon/Operational","host":HOST,
    "_time":t(15,12),"EventCode":"3","User":USER,"Image":"powershell.exe","dest_ip":C2,"dest_port":"443",
    "_raw":f"EventCode=3 NetworkConnect Image=powershell.exe User={HOST}\\{USER} DestinationIp={C2} DestinationPort=443 Protocol=tcp"})
# 5) Scheduled task created (Security 4698) - persistence
EVENTS.append({"index":"wineventlog","sourcetype":"WinEventLog:Security","host":HOST,
    "_time":t(16,9),"EventCode":"4698","account":USER,"task_name":"OneDriveSync",
    "signature":"A scheduled task was created",
    "_raw":f"EventCode=4698 Message=A scheduled task was created. Task Name: \\OneDriveSync Account Name: {USER}"})

INDEXES=[("wineventlog",len([e for e in EVENTS if e['index']=='wineventlog'])),
         ("sysmon",len([e for e in EVENTS if e['index']=='sysmon'])),("main",0),("netfw",0)]
SAVED=[("Brute Force - Successful Logon After Repeated Failures",
        "index=wineventlog EventCode=4625 | stats count by account,src_ip | where count>10"),
       ("Endpoint - Encoded PowerShell Spawned",
        'index=sysmon EventCode=1 Image=*powershell.exe* CommandLine="*-Enc*"')]

def search(spl):
    q=spl.lower()
    rows=list(EVENTS)
    if "index=wineventlog" in q: rows=[e for e in rows if e["index"]=="wineventlog"]
    elif "index=sysmon" in q:    rows=[e for e in rows if e["index"]=="sysmon"]
    ec_toks=[tok for tok in ["4625","4624","4698","eventcode=1","eventcode=3"] if tok in q]
    ec_or=" or " in q and len(ec_toks)>1
    def keep(e):
        r=(e.get("_raw","")+" "+json.dumps(e)).lower()
        if ec_toks:
            present=[tok for tok in ec_toks if tok in r]
            if ec_or:
                if not present: return False
            else:
                if len(present)!=len(ec_toks): return False
        if "powershell" in q and "powershell" not in r: return False
        if ("network" in q or "eventcode=3" in q or "dest" in q) and e.get("EventCode")!="3" and "eventcode=3" in q: return False
        if USER.lower() in q and USER.lower() not in r: return False
        if "schtasks" in q or "scheduled" in q:
            if "schtasks" not in r and e.get("EventCode")!="4698": return False
        return True
    rows=[e for e in rows if keep(e)]
    # stats count by <field>
    m=re.search(r"stats\s+count\s+by\s+([a-z_,\s]+)", q)
    if m and "stats" in q:
        fields=[f.strip() for f in m.group(1).split(",") if f.strip()][:2]
        from collections import Counter
        c=Counter()
        for e in rows:
            key=tuple(str(e.get(f) or e.get(f.lower()) or e.get(f.upper()) or "") for f in fields)
            c[key]+=1
        out=[]
        for key,n in sorted(c.items(), key=lambda x:-x[1]):
            row={f:key[i] for i,f in enumerate(fields)}; row["count"]=str(n); out.append(row)
        return out
    return rows

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _j(self,obj,code=200):
        b=json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p=urlparse(self.path).path
        if p.startswith("/services/search/jobs/") and p.endswith("/results"):
            sid=p.split("/")[4]; spl=JOBS.get(sid,"")
            self._j({"results":search(spl)}); return
        if p.startswith("/services/search/jobs/") and p.count("/")==4:
            self._j({"entry":[{"content":{"dispatchState":"DONE","resultCount":1}}]}); return
        if p=="/services/data/indexes":
            self._j({"entry":[{"name":n,"content":{"totalEventCount":c,"currentDBSizeMB":1,"maxTotalDataSizeMB":500000,"disabled":False}} for n,c in INDEXES]})
        elif p=="/services/saved/searches":
            self._j({"entry":[{"name":n,"content":{"search":s,"disabled":False,"cron_schedule":"*/5 * * * *"}} for n,s in SAVED]})
        else: self._j({"entry":[]})
    def do_POST(self):
        n=int(self.headers.get("Content-Length","0")); body=self.rfile.read(n).decode()
        form=parse_qs(body); spl=(form.get("search",[""])[0])
        p=urlparse(self.path).path
        m=re.match(r"/services/saved/searches/(.+)/dispatch$", p)
        if m:
            from urllib.parse import unquote
            name=unquote(m.group(1))
            ssql=dict(SAVED).get(name,"")
            sid="scheduler__lab__RMD_"+str(abs(hash(name))%10**12)
            JOBS[sid]=ssql
            self._j({"sid":sid}); return
        if "/services/search/jobs/oneshot" in p or "/services/search/jobs/export" in p or p.endswith("/services/search/jobs"):
            self._j({"results":search(spl)}); return
        if "/services/search/jobs" in p:
            self._j({"results":search(spl)})
        else: self._j({"results":[]})

if __name__=="__main__":
    port=int(sys.argv[1]) if len(sys.argv)>1 else 8089
    httpd=ThreadingHTTPServer(("127.0.0.1",port),H)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain("mock_cert.pem","mock_key.pem")
    httpd.socket=ctx.wrap_socket(httpd.socket,server_side=True)
    print(f"mock-splunk https://127.0.0.1:{port} seeded {len(EVENTS)} events",flush=True)
    httpd.serve_forever()
