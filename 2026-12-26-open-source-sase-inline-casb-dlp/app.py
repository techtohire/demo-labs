import json, ssl, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

host = sys.argv[1]
cert = '/public/' + host + '.crt'
subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','2',
                '-subj','/CN='+host,'-addext','subjectAltName=DNS:'+host,
                '-keyout','/tmp/key','-out',cert], check=True)
headers = ['Restrict-Access-To-Tenants','X-GoogApps-Allowed-Domains']
files = ['Roadmap.pdf','Team notes.md','Budget.csv']

class App(BaseHTTPRequestHandler):
    def send(self, status, data, html=False):
        body = (data if html else json.dumps(data)).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html' if html else 'application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            return self.send(200, PAGE, True)
        if self.path != '/api/files':
            return self.send(404,{})
        self.send(200,dict(origin=host,tls=self.connection.version(),files=files,
                           received={k:self.headers.get(k) for k in headers}))

    def write_api(self):
        self.rfile.read(int(self.headers.get('Content-Length',0)))
        if self.command == 'POST' and self.path == '/api/messages':
            return self.send(200,dict(origin=host,message='accepted'))
        if ((self.command == 'POST' and self.path == '/api/upload') or
                (self.command == 'PUT' and self.path.startswith('/api/files/'))):
            return self.send(201,dict(origin=host,upload='accepted'))
        self.send(404,{})

    do_POST = do_PUT = write_api

PAGE = """<!doctype html><title>CloudDocs SaaS Workspace</title>
<style>
body{margin:6vh auto;max-width:1100px;background:#f8fafc;color:#102448;font:22px Segoe UI,sans-serif}
section{padding:26px 36px;margin:22px 0;border:1px solid #d6e1eb;border-radius:15px;background:white}
h1{font-size:46px;margin:14px 0}b{color:#00766e}button{background:#183d94;color:white;padding:14px 24px;border:none;border-radius:8px;font:inherit;cursor:pointer;margin-right:12px}
li{padding:9px}pre{font:21px Consolas,monospace;white-space:pre-wrap}
</style>
<b>CLOUDDOCS &nbsp; / &nbsp; LAB WORKSPACE</b><h1>CloudDocs SaaS Workspace</h1>
<section><b>Shared files</b><ul id="list"></ul>
<button onclick="readFiles()">Refresh files</button>
<button onclick="post('upload','sample file')">Upload sample</button>
<button onclick="post('messages','Team update')">Send note</button>
<button onclick="post('messages','000-12-3456')">Test DLP</button></section>
<section><b>Tenant headers received by CloudDocs</b><pre id="tenant"></pre></section>
<section><b>Latest response</b><pre id="result"></pre></section>
<script>
async function call(path,opts){
 const r=await fetch('/api/'+path,opts), j=await r.json();
 result.textContent=r.status+'  '+r.statusText+'   /api/'+path+'\\n'+(j.reason||j.message||j.origin);
 return j
}
async function readFiles(){
 const j=await call('files');
 list.replaceChildren(...j.files.map(f=>{let li=document.createElement('li');li.textContent=f;return li}));
 tenant.textContent=Object.entries(j.received).map(([k,v])=>k+'    '+(v||'absent')).join('\\n')
}
function post(path,text){return call(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})})}
readFiles()
</script>"""
server = ThreadingHTTPServer(('',443),App)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
ctx.load_cert_chain(cert,'/tmp/key')
server.socket = ctx.wrap_socket(server.socket,server_side=True)
server.serve_forever()
