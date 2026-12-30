#!/usr/bin/env python3
"""567-labs/instructor Structured LLM Firewall Change Agent with Pydantic validation & auto-retry."""
import ipaddress, json, sys, urllib.request
import instructor
from openai import OpenAI
from pydantic import BaseModel, validator

FORBIDDEN_WAN_PORTS = {22, 23, 3389, 445}

class FirewallRulePlan(BaseModel):
    src_cidr: str
    dst_ip: str
    dst_port: int
    protocol: str
    justification: str

    @validator("src_cidr")
    def forbid_wildcard(cls, v):
        net = ipaddress.ip_network(v, strict=False)
        if net.prefixlen == 0 or v.strip() == "0.0.0.0/0":
            raise ValueError("0.0.0.0/0 wide-open wildcard rules are forbidden; use a specific /32 host CIDR.")
        if net.prefixlen < 24:
            raise ValueError(f"Prefix /{net.prefixlen} is too broad; require /24 or narrower.")
        return str(net)

    @validator("dst_ip")
    def valid_dst(cls, v):
        ipaddress.ip_address(v)
        return v

    @validator("dst_port")
    def forbid_admin_ports(cls, v):
        if v in FORBIDDEN_WAN_PORTS:
            raise ValueError(f"Port {v} is a forbidden management port for WAN ingress.")
        if not (1 <= v <= 65535):
            raise ValueError("Port out of range.")
        return v

    @validator("protocol")
    def valid_proto(cls, v):
        if v.lower() not in ("tcp", "udp"):
            raise ValueError("Protocol must be tcp or udp.")
        return v.lower()

def main():
    prompt = sys.argv[1]
    apply_flag = "--apply" in sys.argv
    client = instructor.from_openai(
        OpenAI(base_url="http://172.16.110.20:8000/v1", api_key="lab-local-key"),
        mode=instructor.Mode.JSON,
    )
    try:
        plan = client.chat.completions.create(
            model="netops-llm-local",
            response_model=FirewallRulePlan,
            max_retries=3,
            messages=[
                {"role": "system", "content": "Output a strict JSON FirewallRulePlan matching the schema."},
                {"role": "user", "content": prompt},
            ],
        )
        out = {"status": "VALIDATED", "plan": plan.dict()}
        if apply_flag:
            req = urllib.request.Request(
                "http://10.110.10.1:9000/v1/apply-rule",
                data=json.dumps(plan.dict()).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                out["firewall"] = json.loads(r.read().decode())
        print(json.dumps(out))
    except Exception as e:
        print(json.dumps({"status": "REJECTED", "error": str(e)}))
        raise SystemExit(2)

if __name__ == "__main__":
    main()
