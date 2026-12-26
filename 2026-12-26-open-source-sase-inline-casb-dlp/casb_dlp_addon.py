"""Small lab policy for synthetic CloudDocs traffic."""
import json
import re
from datetime import datetime, timezone
from mitmproxy import http

patterns = {
    'SSN': r'\b\d{3}-\d{2}-\d{4}\b',
    'AWS_KEY_ID': r'\bAKIA[A-Z0-9]{16}\b',
    'GITHUB_TOKEN': r'\bghp_[a-zA-Z0-9]{36}\b',
    'STRIPE_SECRET': r'\bsk_live_[a-zA-Z0-9]{24,}\b',
}


def luhn(number):
    total = 0
    for i, digit in enumerate(reversed(number)):
        n = int(digit) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def detect(text):
    for number in re.findall(r'(?<!\w)(?:[0-9][ -]?){15}[0-9](?!\d)', text):
        if luhn(re.sub('[ -]', '', number)):
            return 'CARD_LUHN'
    for label, pattern in patterns.items():
        if re.search(pattern, text):
            return label


def block(flow, policy, reason):
    event = dict(time=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                 policy=policy, reason=reason, status=403,
                 method=flow.request.method, host=flow.request.host,
                 path=flow.request.path.split('?')[0])
    with open('/logs/sase-alerts.jsonl','a') as log:
        print(json.dumps(event), file=log)
    flow.response = http.Response.make(
        403, json.dumps(dict(policy=policy, reason=reason)),
        {'Content-Type':'application/json'})


def request(flow: http.HTTPFlow):
    r = flow.request
    if r.host != 'saas-app':
        return
    r.headers['Restrict-Access-To-Tenants'] = 'team.example'
    r.headers['X-GoogApps-Allowed-Domains'] = 'team.example'
    path = r.path.split('?')[0]
    if ((r.method == 'POST' and path == '/api/upload') or
            (r.method == 'PUT' and path.startswith('/api/files/'))):
        return block(flow, 'CASB', 'File uploads disabled for this workspace')
    match = detect(r.get_text(strict=False) or '')
    if match:
        block(flow, 'DLP', 'Sensitive data: ' + match)
