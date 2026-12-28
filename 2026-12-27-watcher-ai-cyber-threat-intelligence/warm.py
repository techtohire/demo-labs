import os,json,urllib.request as http
model=os.environ["LLM_MODEL"]
print("One completion request to",model,"with a 720 second timeout",flush=True)
data=dict(model=model,messages=[dict(role="user",content="Reply only OK")],stream=False,think=False,options=dict(num_predict=12))
req=http.Request(os.environ["OLLAMA_BASE_URL"].rstrip("/")+"/api/chat",json.dumps(data).encode(),{"Content-Type":"application/json"})
with http.urlopen(req,timeout=720) as r:
 result=json.load(r)
 print(r.status,result["model"],result["message"]["content"][:60])
 assert result["model"]==model
