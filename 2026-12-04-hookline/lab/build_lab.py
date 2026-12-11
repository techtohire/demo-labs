"""Build three SYNTHETIC .eml lab samples (clean / credential-phish / BEC).
All domains are reserved (.example / .test). All IPs are RFC5737 documentation ranges.
No real person, company, URL or infrastructure is referenced."""
from email.message import EmailMessage
from pathlib import Path

LAB = Path("lab"); LAB.mkdir(exist_ok=True)

def write(name, msg, extra_headers):
    # email lib lowercases/normalizes some; add raw headers by hand for Received/Auth
    raw = msg.as_bytes()
    # prepend extra headers (Received, Authentication-Results, Return-Path) before the first header
    head, _, body = raw.partition(b"\n\n")
    inject = ("".join(extra_headers)).encode()
    (LAB / name).write_bytes(inject + head + b"\n\n" + body)
    print("wrote", name, (LAB/name).stat().st_size, "bytes")

# ---------- 1. CLEAN: internal IT maintenance notice ----------
m = EmailMessage()
m["From"] = "Northwind IT Service Desk <servicedesk@northwind-traders.example>"
m["To"] = "all-staff@northwind-traders.example"
m["Subject"] = "Scheduled storage maintenance this weekend"
m["Date"] = "Mon, 01 Dec 2026 09:14:00 -0800"
m["Message-ID"] = "<20261201171400.a1b2c3@northwind-traders.example>"
m.set_content(
    "Hello team,\n\n"
    "The file storage cluster will undergo routine firmware maintenance on Saturday\n"
    "from 22:00 to 23:30. No action is needed on your part. Shared drives may be\n"
    "briefly unavailable during that window.\n\n"
    "Details and the maintenance calendar are on the intranet:\n"
    "https://intranet.northwind-traders.example/it/maintenance\n\n"
    "Thanks,\nNorthwind IT Service Desk\n"
)
write("01-clean.eml", m, [
    "Return-Path: <servicedesk@northwind-traders.example>\n",
    "Received: from mx1.northwind-traders.example (mx1.northwind-traders.example [192.0.2.10])\n"
    "\tby mail.northwind-traders.example with ESMTPS; Mon, 01 Dec 2026 09:14:01 -0800\n",
    "Authentication-Results: mail.northwind-traders.example;\n"
    "\tspf=pass smtp.mailfrom=northwind-traders.example;\n"
    "\tdkim=pass header.d=northwind-traders.example;\n"
    "\tdmarc=pass header.from=northwind-traders.example\n",
])

# ---------- 2. CREDENTIAL PHISH: lookalike .test domain + password form ----------
m = EmailMessage()
m["From"] = "Northwind IT Security <no-reply@n0rthwind-traders.test>"
m["Reply-To"] = "security-helpdesk@mail-support-team.test"
m["To"] = "all-staff@northwind-traders.example"
m["Subject"] = "Action required: your password will expire in 24 hours"
m["Date"] = "Thu, 03 Dec 2026 02:41:00 -0800"
m["Message-ID"] = "<9f8e7d6c@n0rthwind-traders.test>"
m.set_content("Your password will expire. Verify your account immediately. (plain-text fallback)")
html = (
    "<html><body>"
    "<p>Dear user,</p>"
    "<p>Our records show your <b>Northwind Traders</b> mailbox password will expire within 24 hours. "
    "To avoid suspension of your account, you must verify your identity immediately.</p>"
    "<form action=\"https://n0rthwind-traders.test/verify\" method=\"post\">"
    "Email: <input type=\"text\" name=\"email\"><br>"
    "Password: <input type=\"password\" name=\"password\"><br>"
    "<button type=\"submit\">Sign in and keep my account</button>"
    "</form>"
    "<p>If the form does not load, reset your password here: "
    "<a href=\"https://n0rthwind-traders.test/verify\">https://portal.northwind-traders.example/reset</a></p>"
    "<p>Northwind IT Security Team</p>"
    "</body></html>"
)
m.add_alternative(html, subtype="html")
write("02-credential-phish.eml", m, [
    "Return-Path: <bounce@n0rthwind-traders.test>\n",
    "Received: from unknown (host-203-0-113-45.example-isp.test [203.0.113.45])\n"
    "\tby mail.northwind-traders.example with ESMTP; Thu, 03 Dec 2026 02:41:03 -0800\n",
    "Authentication-Results: mail.northwind-traders.example;\n"
    "\tspf=fail smtp.mailfrom=n0rthwind-traders.test;\n"
    "\tdkim=fail header.d=n0rthwind-traders.test;\n"
    "\tdmarc=fail header.from=n0rthwind-traders.test\n",
])

# ---------- 3. BEC: CEO wire-fraud, display-name spoof, text only ----------
m = EmailMessage()
m["From"] = "Jane Whitfield CEO j.whitfield@northwind-traders.example <office.exec1842@consultant-mail.test>"
m["Reply-To"] = "jane.whitfield.private@secure-reply-desk.test"
m["To"] = "ap-team@northwind-traders.example"
m["Subject"] = "Confidential - urgent wire needed before 2pm"
m["Date"] = "Thu, 03 Dec 2026 07:05:00 -0800"
m["Message-ID"] = "<ceo-urgent-7731@consultant-mail.test>"
m.set_content(
    "Hi,\n\n"
    "Are you at your desk? I am in back-to-back board meetings and cannot take calls.\n"
    "We need to urgently process a confidential vendor payment today before 2pm for an\n"
    "acquisition that has not been announced yet. Please keep this strictly between us.\n\n"
    "Wire EUR 48,750 to the beneficiary below and confirm once done:\n"
    "  Beneficiary: Meridian Consulting Partners\n"
    "  IBAN: (I will send in a follow-up once you confirm you can action this now)\n\n"
    "This is time sensitive - please action immediately and reply to confirm.\n\n"
    "Sent from my mobile\nJane\n"
)
write("03-bec-wire-fraud.eml", m, [
    "Return-Path: <office.exec1842@consultant-mail.test>\n",
    "Received: from mail.consultant-mail.test (mail.consultant-mail.test [198.51.100.77])\n"
    "\tby mail.northwind-traders.example with ESMTPS; Thu, 03 Dec 2026 07:05:02 -0800\n",
    "Authentication-Results: mail.northwind-traders.example;\n"
    "\tspf=pass smtp.mailfrom=consultant-mail.test;\n"
    "\tdkim=pass header.d=consultant-mail.test;\n"
    "\tdmarc=pass header.from=consultant-mail.test\n",
])
print("done")
