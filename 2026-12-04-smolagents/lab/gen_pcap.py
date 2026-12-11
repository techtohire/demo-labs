#!/usr/bin/env python3
"""Generate a SYNTHETIC incident pcap for a lab network-forensics demo.
All addresses are RFC5737 documentation ranges; all domains are .example; all credentials are FAKE.
Contents: (A) DNS-tunneling exfil, (B) a TCP port scan, (C) cleartext-credential logins (FTP + HTTP
basic-auth), and (D) normal background traffic. Nothing here is real."""
import base64, random
from scapy.all import Ether, IP, TCP, UDP, DNS, DNSQR, DNSRR, Raw, wrpcap
random.seed(1337)

VICTIM="192.0.2.10"; RESOLVER="192.0.2.2"; H2="192.0.2.11"; H3="192.0.2.12"; SRV="192.0.2.20"
C2DNS="203.0.113.53"; FTP="203.0.113.21"; WEB="203.0.113.80"; SCANNER="198.51.100.66"
def mac(ip): o=ip.split('.'); return "02:00:%02x:%02x:%02x:%02x"%(int(o[0])%256,int(o[1])%256,int(o[2])%256,int(o[3])%256)
pkts=[]; t=[1_765_000_000.0]
def add(p, dt=0.02):
    t[0]+=dt; p.time=t[0]; pkts.append(p)
def eth(src,dst): return Ether(src=mac(src),dst=mac(dst))

class Stream:
    """A TCP stream with correct seq/ack bookkeeping so tshark reassembles + dissects every segment."""
    def __init__(self,c,s,cport,sport):
        self.c,self.s,self.cport,self.sport=c,s,cport,sport
        self.cseq=random.randint(1000,900000); self.sseq=random.randint(1000,900000)
        add(eth(c,s)/IP(src=c,dst=s)/TCP(sport=cport,dport=sport,flags="S",seq=self.cseq),0.03)
        self.cseq+=1
        add(eth(s,c)/IP(src=s,dst=c)/TCP(sport=sport,dport=cport,flags="SA",seq=self.sseq,ack=self.cseq),0.02)
        self.sseq+=1
        add(eth(c,s)/IP(src=c,dst=s)/TCP(sport=cport,dport=sport,flags="A",seq=self.cseq,ack=self.sseq),0.01)
    def send(self,data,dt=0.03):   # client -> server
        b=data.encode() if isinstance(data,str) else data
        add(eth(self.c,self.s)/IP(src=self.c,dst=self.s)/TCP(sport=self.cport,dport=self.sport,flags="PA",seq=self.cseq,ack=self.sseq)/Raw(load=b),dt)
        self.cseq+=len(b)
    def recv(self,data,dt=0.03):   # server -> client
        b=data.encode() if isinstance(data,str) else data
        add(eth(self.s,self.c)/IP(src=self.s,dst=self.c)/TCP(sport=self.sport,dport=self.cport,flags="PA",seq=self.sseq,ack=self.cseq)/Raw(load=b),dt)
        self.sseq+=len(b)

# ---------- D) normal background DNS + HTTP + HTTPS ----------
NORMAL=["www.shop.example","mail.corp.example","updates.vendor.example","cdn.media.example","api.weather.example"]
qid=1000
def normal_dns(client,dom,qid):
    sp=random.randint(40000,60000)
    add(eth(client,RESOLVER)/IP(src=client,dst=RESOLVER)/UDP(sport=sp,dport=53)/DNS(id=qid,rd=1,qd=DNSQR(qname=dom,qtype="A")),0.05)
    add(eth(RESOLVER,client)/IP(src=RESOLVER,dst=client)/UDP(sport=53,dport=sp)/DNS(id=qid,qr=1,rd=1,ra=1,qd=DNSQR(qname=dom,qtype="A"),an=DNSRR(rrname=dom,type="A",ttl=300,rdata="203.0.113.%d"%(100+qid%50))),0.03)
def http_get(client,host,path="/",auth=None):
    st=Stream(client,WEB,random.randint(40000,60000),80)
    req="GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: curl/8.5.0\r\nAccept: */*\r\n"%(path,host)
    if auth: req+="Authorization: Basic %s\r\n"%auth
    req+="\r\n"; st.send(req)
    st.recv("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 12\r\n\r\nhello world\n")
for i in range(14):
    normal_dns(random.choice([VICTIM,H2,H3]),random.choice(NORMAL),qid); qid+=1
    if i%2==0: http_get(random.choice([H2,H3]),random.choice(NORMAL))
for i in range(10):
    c=random.choice([VICTIM,H2,H3]); st=Stream(c,WEB,random.randint(40000,60000),443)
    st.send(bytes([0x16,0x03,0x01])+random.randbytes(64))

# ---------- A) DNS tunneling exfil ----------
ZONE="t.exfil.example"
secret=b"CONFIDENTIAL:employee-records-batch-0001;ssn-and-salary-table-dump-follows;"*6
chunks=[secret[i:i+30] for i in range(0,len(secret),30)]
dnsid=20000
for i,ch in enumerate(chunks):
    label=base64.b32encode(ch).decode().rstrip("=").lower()
    qname="%s.%03d.%s"%(label,i,ZONE); sp=random.randint(40000,60000)
    add(eth(VICTIM,C2DNS)/IP(src=VICTIM,dst=C2DNS)/UDP(sport=sp,dport=53)/DNS(id=dnsid,rd=1,qd=DNSQR(qname=qname,qtype="TXT")),0.04)
    add(eth(C2DNS,VICTIM)/IP(src=C2DNS,dst=VICTIM)/UDP(sport=53,dport=sp)/DNS(id=dnsid,qr=1,rd=1,ra=1,qd=DNSQR(qname=qname,qtype="TXT"),an=DNSRR(rrname=qname,type="TXT",ttl=1,rdata="ok%d"%i)),0.03)
    dnsid+=1

# ---------- B) port scan ----------
OPEN={22,80}
ports=sorted(set([20,21,22,23,25,53,80,110,111,135,139,143,443,445,993,995,1433,1521,2049,3306,3389,5432,5900,6379,8080,8443,9200]+list(range(1,25))))
sp=44444
for i,pt in enumerate(ports):
    add(eth(SCANNER,SRV)/IP(src=SCANNER,dst=SRV)/TCP(sport=sp,dport=pt,flags="S",seq=i*1000),0.004)
    if pt in OPEN: add(eth(SRV,SCANNER)/IP(src=SRV,dst=SCANNER)/TCP(sport=pt,dport=sp,flags="SA",seq=7000,ack=i*1000+1),0.003)
    else: add(eth(SRV,SCANNER)/IP(src=SRV,dst=SCANNER)/TCP(sport=pt,dport=sp,flags="RA",seq=0,ack=i*1000+1),0.003)
    sp+=1

# ---------- C1) cleartext FTP login ----------
ft=Stream(VICTIM,FTP,51000,21)
ft.recv("220 corp-archive FTP server (lab) ready\r\n")
ft.send("USER svc-backup\r\n")
ft.recv("331 Password required for svc-backup\r\n")
ft.send("PASS L@b-ftp-Passw0rd!\r\n")
ft.recv("230 User svc-backup logged in\r\n")
ft.send("RETR /backups/payroll-2026.csv\r\n")
ft.recv("150 Opening data connection\r\n")

# ---------- C2) HTTP basic-auth ----------
cred=base64.b64encode(b"admin:Labp@ss-w0rd-123").decode()
http_get(VICTIM,"intranet.corp.example","/admin",auth=cred)

pkts.sort(key=lambda p:float(p.time))
wrpcap("lab/incident.pcap",pkts)
print("wrote lab/incident.pcap:",len(pkts),"packets | exfil queries:",len(chunks),"| scan ports:",len(ports))
