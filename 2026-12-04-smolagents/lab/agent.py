#!/usr/bin/env python3
"""A smolagents CodeAgent (gpt-4.1) performs network forensics on a SYNTHETIC lab pcap.
The agent WRITES AND RUNS ITS OWN Python code in smolagents' local executor, using a tshark tool and
scapy, to identify each finding with packet evidence and write an incident summary. The pcap is a lab
capture only (RFC5737 addresses, .example domains, FAKE credentials)."""
import os, subprocess, shlex
from smolagents import CodeAgent, OpenAIServerModel, tool

PCAP = os.path.join(os.path.dirname(__file__), "incident.pcap")

@tool
def tshark(args: str) -> str:
    """Run tshark (read-only) against the incident pcap and return its stdout.

    Args:
        args: tshark arguments AFTER the input file, e.g.
            '-Y "dns.flags.response==0" -T fields -e dns.qry.name'
            or '-q -z io,phs'. Do not pass -r; the pcap is supplied automatically.
    """
    cmd = ["tshark", "-r", PCAP] + shlex.split(args)
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    out = (p.stdout or "") + (p.stderr or "")
    return out[:8000] if len(out) > 8000 else out

model = OpenAIServerModel(model_id="gpt-4.1", api_key=os.environ["OPENAI_API_KEY"])
agent = CodeAgent(
    tools=[tshark],
    model=model,
    additional_authorized_imports=["scapy", "scapy.all", "scapy.*", "collections",
                                    "re", "base64", "math", "statistics", "json"],
    max_steps=12,
)

TASK = f"""You are a network forensics analyst. Investigate the packet capture at {PCAP}.
It is a LAB capture (synthetic; RFC5737 documentation IPs, .example domains, fake credentials) and it
contains a security incident mixed into normal background traffic.

Using the `tshark` tool and/or scapy (via rdpcap), WRITE AND RUN your own Python code to investigate.
Identify and PROVE, with concrete packet evidence (counts, source/destination IPs and ports, domain
names, decoded credentials), each of the following:
  1. A DNS-tunneling data-exfiltration channel (which host, which external nameserver, the zone used,
     how many queries, and why the query names look like tunneling).
  2. A TCP port scan (which source scanned which target, how many ports, which ports answered open).
  3. At least one cleartext-credential login (FTP USER/PASS and/or an HTTP basic-auth header) -
     recover and decode the credentials.
  4. Characterize the normal background traffic so it is clearly separated from the malicious activity.

Then produce a concise INCIDENT SUMMARY: the attacker/victim hosts, each finding with its evidence,
and recommended next steps. Base every claim on output you actually produced from the pcap."""

if __name__ == "__main__":
    result = agent.run(TASK)
    print("\n" + "=" * 72 + "\nFINAL ANSWER\n" + "=" * 72)
    print(result)
