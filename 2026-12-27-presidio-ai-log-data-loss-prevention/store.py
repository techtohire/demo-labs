import http.server as http
import json
import sqlite3
import sys

db = sqlite3.connect('/data/events.db')
db.execute('''CREATE TABLE IF NOT EXISTS events (
    stamp TEXT, sensor TEXT, action TEXT, port INTEGER,
    rule TEXT PRIMARY KEY, detail TEXT)''')

class Receiver(http.BaseHTTPRequestHandler):
    def do_POST(self):
        rows = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        with db:
            db.executemany('INSERT OR REPLACE INTO events VALUES (?,?,?,?,?,?)', rows)
        self.send_response(204)
        self.end_headers()

if len(sys.argv) == 1:
    http.HTTPServer(('', 23571), Receiver).serve_forever()
else:
    query = sys.argv[1]
    print(query)
    for row in db.execute(query):
        print('  '.join(map(str, row)))
