"""Run in a private work folder, outside the source folder."""
import json, secrets, sys, time, urllib.request, urllib.parse
from pathlib import Path

web = "http://127.0.0.1:13080"
proxy = "http://127.0.0.1:13081/proxies"
headers = {"Content-Type":"application/json"}

def call(url, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(url, body, headers, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"{}")

def setup():
    account = Path("private.json")
    if account.exists():
        raise SystemExit("Use a clean work folder and a new lab.")
    user = dict(email="teacher@example.org", password=secrets.token_hex(18)+"Aa7!")
    with account.open("x") as file:
        account.chmod(0o600)
        json.dump(user,file)
    call(web+"/api/v1/register",dict(**user,name="Teacher",orgName="Order lab",orgId=""))
    query = urllib.parse.urlencode(dict(email=user["email"],ref=web))
    org = call(web+"/api/v2/sessions/context?"+query)["data"]["orgs"][0]["id"]
    session = call(web+"/api/v2/sessions/email_password",dict(**user,orgId=org))["data"]
    headers["Authorization"] = "Bearer "+session["accessToken"]
    roles = call(web+"/api/v1/roles")["data"]
    viewer = next(r["id"] for r in roles if r["name"]=="signoz-viewer")
    url = web+"/api/v1/service_accounts"
    url += "/"+call(url,dict(name="reader"))["data"]["id"]
    call(url+"/roles",dict(id=viewer))
    key = call(url+"/keys",dict(name="lab",expiresAt=int(time.time())+86400))
    user["key"] = key["data"]["key"]
    account.write_text(json.dumps(user))
    print("Created a lab login and a viewer key.")

def main(action):
    if action=="setup":
        setup()
    elif action=="route":
        route = call(proxy,dict(name="link",listen="0.0.0.0:9000",upstream="stock:8000"))
        print("Orders can reach",route["upstream"],"through",route["listen"])
    elif action=="slow":
        rule = dict(name="wait",type="latency",stream="upstream",attributes=dict(latency=450,jitter=0))
        result = call(proxy+"/link/toxics",rule)
        print("Added",result["attributes"]["latency"],"milliseconds toward Stock")
    elif action=="clear":
        call(proxy+"/link/toxics/wait",method="DELETE")
        print("Rules left on the link",len(call(proxy+"/link/toxics")))
    else:
        raise SystemExit("Choose setup, route, slow or clear")

if __name__=="__main__":
    main(sys.argv[1])
