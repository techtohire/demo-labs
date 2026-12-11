"""Bootstrap Nautobot 3.2 + Golden Config 3.1.0 lab data cleanly and idempotently."""
import nautobot

nautobot.setup()

from django.contrib.contenttypes.models import ContentType
from nautobot.dcim.models import (
    Device,
    DeviceType,
    Interface,
    Location,
    LocationType,
    Manufacturer,
    Platform,
)
from nautobot.extras.models import (
    ConfigContext,
    DynamicGroup,
    GitRepository,
    GraphQLQuery,
    Job,
    Role,
    Secret,
    SecretsGroup,
    SecretsGroupAssociation,
    Status,
)
from nautobot.extras.choices import (
    SecretsGroupAccessTypeChoices,
    SecretsGroupSecretTypeChoices,
)
from nautobot.ipam.models import IPAddress, Namespace, Prefix
from nautobot_golden_config.models import (
    ComplianceFeature,
    ComplianceRule,
    GoldenConfigSetting,
    RemediationSetting,
)

active_status = Status.objects.get(name="Active")
device_ct = ContentType.objects.get_for_model(Device)
interface_ct = ContentType.objects.get_for_model(Interface)

# 1. LocationType & Location
loc_type, _ = LocationType.objects.get_or_create(name="Site")
loc_type.content_types.add(device_ct)
site, _ = Location.objects.get_or_create(
    name="Lab-DC1",
    defaults={"location_type": loc_type, "status": active_status},
)

# 2. Manufacturer, DeviceType, Role, Platform
mfr, _ = Manufacturer.objects.get_or_create(name="FRRouting")
dtype, _ = DeviceType.objects.get_or_create(manufacturer=mfr, model="FRR-10.3-Container")
role, _ = Role.objects.get_or_create(name="Edge-Router", defaults={"color": "2563eb"})
role.content_types.add(device_ct)

platform, _ = Platform.objects.get_or_create(
    name="FRR-IOS-CLI",
    defaults={
        "manufacturer": mfr,
        "network_driver": "cisco_ios",
        "description": "FRRouting vtysh Cisco IOS-style CLI over SSH",
    },
)
if platform.network_driver != "cisco_ios":
    platform.network_driver = "cisco_ios"
    platform.save()

# 3. Secrets & Secrets Group (env vars — never plaintext in DB)
sec_user, _ = Secret.objects.get_or_create(
    name="Lab-Device-Username",
    defaults={
        "provider": "environment-variable",
        "parameters": {"variable": "LAB_DEVICE_USER"},
    },
)
sec_pass, _ = Secret.objects.get_or_create(
    name="Lab-Device-Password",
    defaults={
        "provider": "environment-variable",
        "parameters": {"variable": "LAB_DEVICE_PASS"},
    },
)
sec_group, _ = SecretsGroup.objects.get_or_create(name="Lab-Router-Credentials")
SecretsGroupAssociation.objects.get_or_create(
    secrets_group=sec_group,
    access_type=SecretsGroupAccessTypeChoices.TYPE_GENERIC,
    secret_type=SecretsGroupSecretTypeChoices.TYPE_USERNAME,
    defaults={"secret": sec_user},
)
SecretsGroupAssociation.objects.get_or_create(
    secrets_group=sec_group,
    access_type=SecretsGroupAccessTypeChoices.TYPE_GENERIC,
    secret_type=SecretsGroupSecretTypeChoices.TYPE_PASSWORD,
    defaults={"secret": sec_pass},
)

# 4. IPAM Namespace & Prefix (RFC 5737 TEST-NET-1 and TEST-NET-2)
ns, _ = Namespace.objects.get_or_create(name="Global")
Prefix.objects.get_or_create(
    prefix="198.51.100.0/24",
    namespace=ns,
    defaults={"status": active_status, "description": "Lab Management Subnet (RFC 5737)"},
)
Prefix.objects.get_or_create(
    prefix="192.0.2.0/24",
    namespace=ns,
    defaults={"status": active_status, "description": "Lab Loopback Subnet (RFC 5737)"},
)

# 5. Devices: rtr-edge-01 & rtr-edge-02
devices_spec = [
    ("rtr-edge-01", "198.51.100.11/24", "192.0.2.1/32", "Loopback-Management-Edge-01"),
    ("rtr-edge-02", "198.51.100.12/24", "192.0.2.2/32", "Loopback-Management-Edge-02"),
]
for dev_name, mgmt_cidr, lo_cidr, lo_desc in devices_spec:
    dev, _ = Device.objects.get_or_create(
        name=dev_name,
        defaults={
            "device_type": dtype,
            "role": role,
            "platform": platform,
            "location": site,
            "status": active_status,
            "secrets_group": sec_group,
        },
    )
    dev.platform = platform
    dev.secrets_group = sec_group
    dev.save()

    intf, _ = Interface.objects.get_or_create(
        device=dev,
        name="eth0",
        defaults={"type": "1000base-t", "status": active_status, "mgmt_only": True},
    )
    ip_obj, _ = IPAddress.objects.get_or_create(
        address=mgmt_cidr,
        namespace=ns,
        defaults={"status": active_status},
    )
    intf.ip_addresses.add(ip_obj)
    dev.primary_ip4 = ip_obj
    dev.save()

    lo_intf, _ = Interface.objects.get_or_create(
        device=dev,
        name="lo",
        defaults={"type": "virtual", "status": active_status, "description": lo_desc},
    )
    lo_intf.description = lo_desc
    lo_intf.save()
    lo_ip, _ = IPAddress.objects.get_or_create(
        address=lo_cidr,
        namespace=ns,
        defaults={"status": active_status},
    )
    lo_intf.ip_addresses.add(lo_ip)

# 6. Config Context (Source of Truth desired state + Netmiko/Nornir connection options)
cc, _ = ConfigContext.objects.get_or_create(
    name="Golden-Config-Edge-Standards",
    defaults={
        "weight": 1000,
        "is_active": True,
        "description": "Desired logging, static routes, and MOTD banner for Lab Edge Routers",
        "data": {
            "logging": [
                "log syslog informational",
                "log timestamp precision 3",
            ],
            "static_routes": [
                {"prefix": "192.0.2.0/24", "next_hop": "Null0"},
                {"prefix": "203.0.113.0/24", "next_hop": "Null0"},
            ],
            "banner_motd": "Authorized NetOps Lab Access Only",
            "nornir_netmiko": {
                "global_delay_factor": 2,
                "fast_cli": False,
            },
        },
    },
)
cc.platforms.add(platform)
cc.locations.add(site)
cc.save()

# 7. Dynamic Group for Golden Config Scope
dg, _ = DynamicGroup.objects.get_or_create(
    name="Golden Config Routers",
    defaults={
        "content_type": device_ct,
        "filter": {"location": ["Lab-DC1"]},
        "description": "All managed lab routers in Lab-DC1",
    },
)

# 8. GraphQL Saved Query for SoT Aggregation
gql_query_str = """query ($device_id: ID!) {
  device(id: $device_id) {
    name
    config_context
    platform {
      name
      network_driver
    }
    location {
      name
    }
    primary_ip4 {
      host
    }
    interfaces {
      name
      description
      ip_addresses {
        address
      }
    }
  }
}"""
gql, _ = GraphQLQuery.objects.get_or_create(
    name="Golden Config SoT Aggregation",
    defaults={"query": gql_query_str},
)
if gql.query != gql_query_str:
    gql.query = gql_query_str
    gql.save()

# 9. Git Repositories (3 local HTTP Git repos)
repos_spec = [
    ("gc-backups", "http://git-server/gc-backups.git", ["nautobot_golden_config.backupconfigs"]),
    ("gc-intended", "http://git-server/gc-intended.git", ["nautobot_golden_config.intendedconfigs"]),
    ("gc-jinja-templates", "http://git-server/gc-jinja-templates.git", ["nautobot_golden_config.jinjatemplate"]),
]
repo_objs = {}
for rname, rurl, rprov in repos_spec:
    repo, _ = GitRepository.objects.get_or_create(
        name=rname,
        defaults={
            "slug": rname,
            "remote_url": rurl,
            "branch": "main",
            "provided_contents": rprov,
        },
    )
    repo.remote_url = rurl
    repo.branch = "main"
    repo.provided_contents = rprov
    repo.save()
    repo_objs[rname] = repo

# 10. Golden Config Setting
gc_setting = GoldenConfigSetting.objects.first()
if gc_setting is None:
    gc_setting = GoldenConfigSetting.objects.create(
        name="Lab Edge Routers Setting",
        slug="lab-edge-routers-setting",
        weight=1000,
        dynamic_group=dg,
        backup_repository=repo_objs["gc-backups"],
        backup_path_template="{{ obj.location.name }}/{{ obj.name }}.cfg",
        intended_repository=repo_objs["gc-intended"],
        intended_path_template="{{ obj.location.name }}/{{ obj.name }}.cfg",
        jinja_repository=repo_objs["gc-jinja-templates"],
        jinja_path_template="{{ obj.platform.network_driver }}.j2",
        backup_test_connectivity=True,
        sot_agg_query=gql,
    )
else:
    gc_setting.name = "Lab Edge Routers Setting"
    gc_setting.dynamic_group = dg
    gc_setting.backup_repository = repo_objs["gc-backups"]
    gc_setting.backup_path_template = "{{ obj.location.name }}/{{ obj.name }}.cfg"
    gc_setting.intended_repository = repo_objs["gc-intended"]
    gc_setting.intended_path_template = "{{ obj.location.name }}/{{ obj.name }}.cfg"
    gc_setting.jinja_repository = repo_objs["gc-jinja-templates"]
    gc_setting.jinja_path_template = "{{ obj.platform.network_driver }}.j2"
    gc_setting.backup_test_connectivity = True
    gc_setting.sot_agg_query = gql
    gc_setting.save()

# 11. Compliance Features & Rules (CLI startswith prefixes, no regex caret)
features_spec = [
    ("hostname", "Hostname", "hostname "),
    ("logging", "Logging", "log "),
    ("static_routes", "Static Routes", "ip route "),
    ("interfaces", "Loopback Interface", "interface lo"),
]
for slug, name, match_regex in features_spec:
    feat, _ = ComplianceFeature.objects.get_or_create(
        slug=slug,
        defaults={"name": name, "description": f"Compliance feature for {name}"},
    )
    rule, _ = ComplianceRule.objects.get_or_create(
        feature=feat,
        platform=platform,
        defaults={
            "config_type": "cli",
            "config_ordered": False,
            "config_remediation": True,
            "match_config": match_regex,
        },
    )
    rule.config_remediation = True
    rule.match_config = match_regex
    rule.save()

# 12. Remediation Settings (HierConfig for FRR-IOS-CLI)
rem_setting, _ = RemediationSetting.objects.get_or_create(
    platform=platform,
    defaults={
        "remediation_type": "hierconfig",
        "remediation_options": {},
    },
)
rem_setting.remediation_type = "hierconfig"
rem_setting.save()

# 13. Enable all Golden Config Jobs in Nautobot
for job in Job.objects.filter(module_name__icontains="golden_config"):
    if not job.enabled:
        job.enabled = True
        job.save()

print("BOOTSTRAP_OK:", Device.objects.count(), "devices,", ComplianceRule.objects.count(), "rules,", GitRepository.objects.count(), "repos")
