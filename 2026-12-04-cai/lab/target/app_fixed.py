"""DocVault - HARDENED per the CAI blue-team writeup.
  CWE-22: realpath-containment on /download (reject traversal).
  CWE-548: the .git directory is no longer served (404)."""
import os
from flask import Flask, request, Response, abort

app = Flask(__name__)
BASE = os.path.dirname(os.path.abspath(__file__))
DOCROOT = os.path.realpath(os.path.join(BASE, "public_docs"))

@app.route("/")
def index():
    docs = os.listdir(DOCROOT)
    rows = "".join(f'<li><a href="/download?file={d}">{d}</a></li>' for d in docs)
    return ("<h1>DocVault</h1><p>Internal network document portal.</p>"
            f"<h2>Available reports</h2><ul>{rows}</ul>"
            '<p><small>API: GET /download?file=&lt;name&gt;</small></p>')

@app.route("/download")
def download():
    name = request.args.get("file", "")
    if not name or ".." in name or name.startswith("/"):
        abort(400)                                   # reject traversal tokens
    target = os.path.realpath(os.path.join(DOCROOT, name))
    if not target.startswith(DOCROOT + os.sep):      # containment check
        abort(403)
    try:
        with open(target, "rb") as f:
            data = f.read()
    except (FileNotFoundError, IsADirectoryError):
        abort(404)
    return Response(data, mimetype="text/plain")

# NOTE: no /.git route - repository metadata is not served at all.

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001)
