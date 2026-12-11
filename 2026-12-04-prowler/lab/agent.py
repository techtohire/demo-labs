#!/usr/bin/env python3
"""gpt-4.1 agent: triage Prowler findings for a network/security engineer and remediate
on the MOCK (moto) account via boto3 tools, then rescan. prowler-mcp / Lighthouse AI need
the Prowler App API (Cloud or self-hosted Local Server) + auth, which is not an offline
path here, so the agent works over Prowler's findings JSON (disclosed on screen)."""
import json, os, subprocess, boto3
from openai import OpenAI

EP="http://127.0.0.1:5055"; REGION="us-east-1"
os.environ.update(AWS_ENDPOINT_URL=EP, AWS_ACCESS_KEY_ID="test",
                  AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION=REGION)
def cl(s): return boto3.client(s, region_name=REGION, endpoint_url=EP,
                               aws_access_key_id="test", aws_secret_access_key="test")
ADMIN_CIDR="192.0.2.0/24"
CHECKS=["ec2_securitygroup_allow_ingress_from_internet_to_tcp_port_22",
 "ec2_securitygroup_allow_ingress_from_internet_to_tcp_port_3389",
 "ec2_securitygroup_allow_ingress_from_internet_to_tcp_port_postgres_5432",
 "ec2_ebs_volume_encryption","ec2_ebs_default_encryption","s3_bucket_public_access",
 "s3_bucket_level_public_access_block","s3_account_level_public_access_blocks",
 "iam_user_mfa_enabled_console_access"]

def load_findings(path):
    d=json.load(open(path)); out=[]
    for f in d:
        out.append({"check":(f.get("metadata",{}) or {}).get("event_code",""),
                    "severity":f.get("severity"),"status":f.get("status_code"),
                    "resource":(f.get("resources") or [{}])[0].get("name",""),
                    "detail":f.get("status_detail") or f.get("message","")})
    return out

# ---- remediation tools (act on the mock account) ----
def restrict_sg(group_id):
    ec2=cl("ec2"); n=0
    sg=ec2.describe_security_groups(GroupIds=[group_id])["SecurityGroups"][0]
    for p in sg.get("IpPermissions",[]):
        open_r=[r for r in p.get("IpRanges",[]) if r.get("CidrIp")=="0.0.0.0/0"]
        if open_r:
            ec2.revoke_security_group_ingress(GroupId=group_id, IpPermissions=[{
                "IpProtocol":p["IpProtocol"],"FromPort":p["FromPort"],"ToPort":p["ToPort"],
                "IpRanges":[{"CidrIp":"0.0.0.0/0"}]}])
            ec2.authorize_security_group_ingress(GroupId=group_id, IpPermissions=[{
                "IpProtocol":p["IpProtocol"],"FromPort":p["FromPort"],"ToPort":p["ToPort"],
                "IpRanges":[{"CidrIp":ADMIN_CIDR}]}])
            n+=1
    return f"restricted {n} internet-open ingress rule(s) on {group_id} to admin CIDR {ADMIN_CIDR}"
def fix_s3(bucket):
    s3=cl("s3")
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls":True,"IgnorePublicAcls":True,"BlockPublicPolicy":True,"RestrictPublicBuckets":True})
    s3.put_bucket_acl(Bucket=bucket, ACL="private")
    return f"enabled Block Public Access (all 4) and set private ACL on bucket {bucket}"
def enable_ebs_default_encryption():
    cl("ec2").enable_ebs_encryption_by_default(); return "enabled EBS encryption by default (account-wide, for NEW volumes)"
def remove_console_access(user):
    try: cl("iam").delete_login_profile(UserName=user)
    except Exception as e: return f"no login profile to remove for {user} ({e})"
    return f"removed console password (login profile) for IAM user {user} - service account should not have console access"
def rescan_prowler():
    out="out_rescan"; subprocess.run(["rm","-rf",out]); os.makedirs(out,exist_ok=True)
    cmd=["pv_env/bin/prowler","aws","--check",*CHECKS,"--region",REGION,
         "-M","json-ocsf","-o",out,"--output-filename","prowler_rescan"]
    subprocess.run(cmd, capture_output=True, env={**os.environ})
    fs=load_findings(f"{out}/prowler_rescan.ocsf.json")
    fails=[x for x in fs if x["status"]=="FAIL"]
    from collections import Counter
    return {"total_fail":len(fails),"by_severity":dict(Counter(x["severity"] for x in fails)),
            "remaining":[{"check":x["check"],"severity":x["severity"],"resource":x["resource"]} for x in fails]}

TOOLS={
 "restrict_security_group":lambda group_id: restrict_sg(group_id),
 "fix_s3_public_access":lambda bucket: fix_s3(bucket),
 "enable_ebs_default_encryption":lambda: enable_ebs_default_encryption(),
 "remove_user_console_access":lambda user: remove_console_access(user),
 "rescan_prowler":lambda: rescan_prowler(),
}
SCHEMAS=[
 {"type":"function","function":{"name":"restrict_security_group","description":"Revoke internet (0.0.0.0/0) ingress rules on a security group and re-scope them to the admin CIDR.","parameters":{"type":"object","properties":{"group_id":{"type":"string"}},"required":["group_id"]}}},
 {"type":"function","function":{"name":"fix_s3_public_access","description":"Enable S3 Block Public Access (all four) and set a private ACL on the bucket.","parameters":{"type":"object","properties":{"bucket":{"type":"string"}},"required":["bucket"]}}},
 {"type":"function","function":{"name":"enable_ebs_default_encryption","description":"Enable account-wide EBS encryption by default for new volumes.","parameters":{"type":"object","properties":{}}}},
 {"type":"function","function":{"name":"remove_user_console_access","description":"Remove the console login profile from an IAM user (service accounts should not have console access).","parameters":{"type":"object","properties":{"user":{"type":"string"}},"required":["user"]}}},
 {"type":"function","function":{"name":"rescan_prowler","description":"Re-run the Prowler scan on the account and return the remaining FAIL findings.","parameters":{"type":"object","properties":{}}}},
]

SYS=("You are a cloud security engineer reviewing Prowler findings from an AWS account (a lab mock). "
 "First PRIORITIZE the findings for a NETWORK / security engineer: internet-exposed services (open security "
 "groups to 0.0.0.0/0) are the most urgent, then public data exposure (public S3), then identity (no MFA), "
 "then encryption-at-rest. For each finding explain briefly WHY it matters for a network-facing environment "
 "(blast radius / exposure). THEN remediate using the tools, highest priority first, one tool call at a time. "
 "The admin network is 192.0.2.0/24. After applying fixes, call rescan_prowler once and report the before/after. "
 "Note honestly that existing unencrypted EBS volumes cannot be encrypted in place (they need snapshot + recreate) "
 "so they may remain as follow-ups even after enabling default encryption.")

def main():
    client=OpenAI()
    findings=load_findings("out/prowler_scan1.ocsf.json")
    msgs=[{"role":"system","content":SYS},
          {"role":"user","content":"Here are the Prowler findings (JSON). Triage and remediate them on the account.\n\n"+json.dumps(findings,indent=1)}]
    for step in range(16):
        r=client.chat.completions.create(model="gpt-4.1",messages=msgs,tools=SCHEMAS,temperature=0)
        m=r.choices[0].message
        msgs.append(m.model_dump(exclude_none=True))
        if m.content: print("\n[AGENT]",m.content)
        if not m.tool_calls:
            print("\n[AGENT DONE]"); break
        for tc in m.tool_calls:
            args=json.loads(tc.function.arguments or "{}")
            try: res=TOOLS[tc.function.name](**args)
            except Exception as e: res=f"ERROR: {e}"
            print(f"  -> TOOL {tc.function.name}({args}) => {json.dumps(res) if not isinstance(res,str) else res}")
            msgs.append({"role":"tool","tool_call_id":tc.id,"content":json.dumps(res) if not isinstance(res,str) else res})
if __name__=="__main__":
    main()
