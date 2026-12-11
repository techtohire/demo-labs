#!/usr/bin/env python3
"""Start a moto mock AWS server on loopback and seed deliberately risky resources.
100% mock; no real cloud. Keeps the server alive until killed."""
import boto3, json, sys, time
from moto.server import ThreadedMotoServer

PORT = 5055
EP = f"http://127.0.0.1:{PORT}"
REGION = "us-east-1"

def c(svc):
    return boto3.client(svc, region_name=REGION, endpoint_url=EP,
                        aws_access_key_id="test", aws_secret_access_key="test")

def seed():
    ec2 = c("ec2"); s3 = c("s3"); iam = c("iam")
    # VPC + risky security group: SSH(22), RDP(3389), Postgres(5432) open to 0.0.0.0/0
    vpc = ec2.create_vpc(CidrBlock="203.0.113.0/24")["Vpc"]["VpcId"]
    sg = ec2.create_security_group(GroupName="edge-sg", Description="edge", VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[
        {"IpProtocol":"tcp","FromPort":22,"ToPort":22,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]},
        {"IpProtocol":"tcp","FromPort":3389,"ToPort":3389,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]},
        {"IpProtocol":"tcp","FromPort":5432,"ToPort":5432,"IpRanges":[{"CidrIp":"0.0.0.0/0"}]},
    ])
    # Subnet + an EC2 instance using edge-sg, so the SG is genuinely in-use (attaches an ENI)
    subnet = ec2.create_subnet(VpcId=vpc, CidrBlock="203.0.113.0/25")["Subnet"]["SubnetId"]
    ec2.run_instances(ImageId="ami-0abcdef1234567890", MinCount=1, MaxCount=1,
                      InstanceType="t3.micro", SubnetId=subnet, SecurityGroupIds=[sg])
    # Unencrypted EBS volume
    vol = ec2.create_volume(AvailabilityZone=REGION+"a", Size=20, Encrypted=False)["VolumeId"]
    # Public S3 bucket, no public access block, public-read ACL
    b = "edge-public-assets-lab"
    s3.create_bucket(Bucket=b)
    try: s3.put_bucket_acl(Bucket=b, ACL="public-read")
    except Exception as e: print("acl warn", e)
    # IAM user with console access but no MFA, plus access keys
    iam.create_user(UserName="svc-deploy")
    try: iam.create_login_profile(UserName="svc-deploy", Password="Lab-Pass-123!", PasswordResetRequired=False)
    except Exception as e: print("login warn", e)
    iam.create_access_key(UserName="svc-deploy")
    # account password policy weak? skip
    print(json.dumps({"vpc":vpc,"sg":sg,"volume":vol,"bucket":b,"iam_user":"svc-deploy"}))

if __name__ == "__main__":
    srv = ThreadedMotoServer(ip_address="127.0.0.1", port=PORT)
    srv.start()
    print(f"moto server on {EP}", flush=True)
    seed()
    print("SEEDED", flush=True)
    try:
        while True: time.sleep(3600)
    except KeyboardInterrupt:
        srv.stop()
