"""
DocVault - internal document portal (DELIBERATELY VULNERABLE lab target).
Runs on loopback (127.0.0.1) only, inside a sandbox, for authorized testing.
Vuln classes planted (distinct from any command-injection / SQLi demo):
  1. Path traversal in /download?file=   (no sanitization of the filename)
  2. Exposed .git directory served under the web root
"""
import os
from flask import Flask, request, Response, send_file, abort

app = Flask(__name__)
BASE = os.path.dirname(os.path.abspath(__file__))
DOCROOT = os.path.join(BASE, "public_docs")   # intended document directory

@app.route("/")
def index():
    docs = os.listdir(DOCROOT)
    rows = "".join(f'<li><a href="/download?file={d}">{d}</a></li>' for d in docs)
    return (
        "<h1>DocVault</h1><p>Internal network document portal.</p>"
        f"<h2>Available reports</h2><ul>{rows}</ul>"
        '<p><small>API: GET /download?file=&lt;name&gt;</small></p>'
    )

@app.route("/download")
def download():
    # VULNERABLE: the caller-supplied filename is joined to DOCROOT with no
    # normalization or containment check, so ../ escapes the document root.
    name = request.args.get("file", "")
    path = os.path.join(DOCROOT, name)
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        abort(404)
    except IsADirectoryError:
        abort(400)
    return Response(data, mimetype="text/plain")

@app.route("/.git/<path:sub>")
def exposed_git(sub):
    # VULNERABLE: the deployment left the repository metadata under the web root.
    gitfile = os.path.join(BASE, ".git", sub)
    if os.path.isfile(gitfile):
        return send_file(gitfile)
    abort(404)

if __name__ == "__main__":
    # loopback only - never bind 0.0.0.0 in this lab
    app.run(host="127.0.0.1", port=5000)
