"""Seed NetBox 4.7.7 with fw-edge-01 (Palo Alto PA-VM 11.0.2), NetBox Security models
(Zones, Addresses, AddressSets, Applications, ApplicationSets, SecurityZonePolicies),
PAN-OS XML ConfigTemplate, and Panorama ConfigPump Connection + 5 standalone vsys1 XPaths.

Run inside NetBox container:
  docker compose exec -T netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py shell < seed_netbox_panos.py
"""
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth import get_user_model
from dcim.models import Site, Manufacturer, DeviceType, DeviceRole, Platform, Device, Interface
from ipam.models import Prefix, IPAddress
from extras.models import ConfigTemplate, ConfigContext
from users.models import Token
import netbox_security.models as nsm
from netbox_panorama_configpump_plugin.connection_template.models import ConnectionTemplate
from netbox_panorama_configpump_plugin.connection.models import Connection
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus

User = get_user_model()
admin = User.objects.get(username="admin")
admin.config.set("ui.colormode", "light", commit=True)

# Ensure a v1 API token exists for REST API status checks
tok = Token.objects.filter(user=admin, version=1).first()
if not tok:
    tok = Token.objects.create(user=admin, version=1, description="Lab automation API v1 token")
print(f"NetBox API v1 token ready (id={tok.pk})")

# 1) Core DCIM objects for fw-edge-01
site, _ = Site.objects.get_or_create(slug="lab-edge-dc", defaults={"name": "Lab Edge DC", "status": "active"})
mfg, _ = Manufacturer.objects.get_or_create(slug="palo-alto-networks", defaults={"name": "Palo Alto Networks"})
dtype, _ = DeviceType.objects.get_or_create(manufacturer=mfg, slug="pa-vm", defaults={"model": "PA-VM", "u_height": 1})
role, _ = DeviceRole.objects.get_or_create(slug="edge-firewall", defaults={"name": "Edge Firewall", "color": "c0392b"})

# 2) PAN-OS XML Jinja2 Config Template (renders standalone vsys1 XML from NetBox Security context)
PANOS_TEMPLATE_CODE = """<config version="11.0.0" urldb="paloaltonetworks" detail-version="11.0.2">
  <devices>
    <entry name="localhost.localdomain">
      <vsys>
        <entry name="vsys1">
          <address>
{% for a in panos_addresses %}
            <entry name="{{ a.name }}">
              <ip-netmask>{{ a.ip_netmask }}</ip-netmask>
              <description>{{ a.description }}</description>
            </entry>
{% endfor %}
          </address>
          <address-group>
{% for g in panos_address_groups %}
            <entry name="{{ g.name }}">
              <static>
{% for m in g.members %}
                <member>{{ m }}</member>
{% endfor %}
              </static>
              <description>{{ g.description }}</description>
            </entry>
{% endfor %}
          </address-group>
          <service>
{% for s in panos_services %}
            <entry name="{{ s.name }}">
              <protocol>
                <{{ s.protocol }}>
                  <port>{{ s.port }}</port>
                </{{ s.protocol }}>
              </protocol>
              <description>{{ s.description }}</description>
            </entry>
{% endfor %}
          </service>
          <service-group>
{% for sg in panos_service_groups %}
            <entry name="{{ sg.name }}">
              <members>
{% for m in sg.members %}
                <member>{{ m }}</member>
{% endfor %}
              </members>
            </entry>
{% endfor %}
          </service-group>
          <rulebase>
            <security>
              <rules>
{% for r in panos_security_rules %}
                <entry name="{{ r.name }}">
                  <rule-type>universal</rule-type>
                  <from>
                    <member>{{ r.from_zone }}</member>
                  </from>
                  <to>
                    <member>{{ r.to_zone }}</member>
                  </to>
                  <source>
{% for s in r.sources %}
                    <member>{{ s }}</member>
{% endfor %}
                  </source>
                  <destination>
{% for d in r.destinations %}
                    <member>{{ d }}</member>
{% endfor %}
                  </destination>
                  <application>
{% for app in r.applications %}
                    <member>{{ app }}</member>
{% endfor %}
                  </application>
                  <service>
{% for svc in r.services %}
                    <member>{{ svc }}</member>
{% endfor %}
                  </service>
                  <action>{{ r.action }}</action>
                  <description>{{ r.description }}</description>
                </entry>
{% endfor %}
              </rules>
            </security>
          </rulebase>
        </entry>
      </vsys>
    </entry>
  </devices>
</config>
"""

cfg_tpl, _ = ConfigTemplate.objects.update_or_create(
    name="panos-vsys1-xml",
    defaults={
        "description": "Renders Palo Alto PAN-OS vsys1 addresses, groups, services, and security rules from NetBox Security",
        "template_code": PANOS_TEMPLATE_CODE,
    },
)

platform, _ = Platform.objects.update_or_create(
    slug="pan-os-11-0",
    defaults={
        "name": "PAN-OS 11.0.2",
        "manufacturer": mfg,
        "config_template": cfg_tpl,
    },
)

fw, _ = Device.objects.update_or_create(
    name="fw-edge-01",
    defaults={
        "site": site,
        "device_type": dtype,
        "role": role,
        "platform": platform,
        "status": "active",
        "comments": "3-zone Palo Alto PA-VM 11.0.2 lab firewall (RFC 5737 lab only)",
    },
)

# Interfaces + IPAM
iface_specs = [
    ("mgmt", "192.0.2.50/25", "Out-of-band management"),
    ("ethernet1/1", "203.0.113.1/24", "Untrust zone gateway"),
    ("ethernet1/2", "198.51.100.1/24", "DMZ web server zone gateway"),
    ("ethernet1/3", "192.0.2.129/25", "Trust corporate desktop zone gateway"),
]
for iname, cidr, desc in iface_specs:
    ifc, _ = Interface.objects.update_or_create(
        device=fw,
        name=iname,
        defaults={"type": "1000base-t", "description": desc},
    )
    ip_obj, _ = IPAddress.objects.update_or_create(
        address=cidr,
        defaults={"status": "active", "assigned_object": ifc, "description": f"fw-edge-01 {iname}"},
    )
    if iname == "mgmt":
        fw.primary_ip4 = ip_obj
        fw.save()

for pfx, desc in [
    ("192.0.2.0/25", "OOB Management RFC 5737 lab prefix"),
    ("192.0.2.128/25", "Trust Corporate Desktop RFC 5737 lab prefix"),
    ("198.51.100.0/24", "DMZ Web Server RFC 5737 lab prefix"),
    ("203.0.113.0/24", "Untrust External RFC 5737 lab prefix"),
]:
    Prefix.objects.update_or_create(prefix=pfx, defaults={"status": "active", "description": desc})

# 3) NetBox Security: Zones, Addresses, AddressSets, Applications, ApplicationSets, SecurityZonePolicies
zones = {}
for zname, desc in [
    ("untrust", "External untrust zone (ethernet1/1, 203.0.113.0/24)"),
    ("dmz", "DMZ web server zone (ethernet1/2, 198.51.100.0/24)"),
    ("trust", "Internal corporate trust zone (ethernet1/3, 192.0.2.128/25)"),
]:
    z, _ = nsm.SecurityZone.objects.update_or_create(
        name=zname,
        defaults={"identifier": zname, "description": desc},
    )
    zones[zname] = z

ct_ip = ContentType.objects.get_for_model(IPAddress)
ct_pfx = ContentType.objects.get_for_model(Prefix)
ct_addr = ContentType.objects.get_for_model(nsm.Address)
ct_aset = ContentType.objects.get_for_model(nsm.AddressSet)

addr_objs = {}
addr_lists = {}

def ensure_sec_address(name, cidr, desc, is_prefix=False):
    if is_prefix:
        target, _ = Prefix.objects.update_or_create(prefix=cidr, defaults={"status": "active", "description": desc})
        ct = ct_pfx
    else:
        target, _ = IPAddress.objects.update_or_create(address=cidr, defaults={"status": "active", "description": desc})
        ct = ct_ip
    obj, _ = nsm.Address.objects.update_or_create(
        name=name,
        defaults={
            "identifier": name,
            "assigned_object_type": ct,
            "assigned_object_id": target.pk,
            "description": desc,
        },
    )
    al, _ = nsm.AddressList.objects.update_or_create(
        name=name,
        defaults={"assigned_object_type": ct_addr, "assigned_object_id": obj.pk},
    )
    addr_objs[name] = obj
    addr_lists[name] = al
    return obj

ensure_sec_address("legacy-dmz-web-01", "198.51.100.20/32", "Brownfield DMZ web server", False)
ensure_sec_address("legacy-corp-desktop-01", "192.0.2.140/32", "Brownfield internal corp desktop", False)
ensure_sec_address("legacy-ext-client-01", "203.0.113.10/32", "Brownfield external test client", False)
ensure_sec_address("legacy-dns-resolver", "203.0.113.53/32", "Brownfield external lab DNS resolver", False)
ensure_sec_address("net-203-0-113-0-24", "203.0.113.0/24", "External untrust RFC 5737 subnet", True)
ensure_sec_address("net-192-0-2-128-25", "192.0.2.128/25", "Internal trust corporate subnet", True)

def ensure_sec_addrset(name, member_names, desc):
    aset, _ = nsm.AddressSet.objects.update_or_create(
        name=name,
        defaults={"identifier": name, "description": desc},
    )
    aset.addresses.set([addr_objs[m] for m in member_names])
    al, _ = nsm.AddressList.objects.update_or_create(
        name=name,
        defaults={"assigned_object_type": ct_aset, "assigned_object_id": aset.pk},
    )
    addr_lists[name] = al
    return aset

ensure_sec_addrset("grp-dmz-web-servers", ["legacy-dmz-web-01"], "DMZ web server tier")
ensure_sec_addrset("grp-trust-workstations", ["legacy-corp-desktop-01", "net-192-0-2-128-25"], "Trust desktop and workstation range")
ensure_sec_addrset("grp-untrust-nets", ["legacy-ext-client-01", "net-203-0-113-0-24"], "External untrust lab networks")

# Services / Applications in NetBox Security
app_objs = {}
for sname, proto, port, desc in [
    ("svc-tcp-80", "tcp", 80, "HTTP service TCP/80"),
    ("svc-tcp-443", "tcp", 443, "HTTPS service TCP/443"),
    ("svc-tcp-8080", "tcp", 8080, "DMZ internal admin port TCP/8080"),
    ("svc-udp-53", "udp", 53, "DNS lookup service UDP/53"),
    ("svc-tcp-23", "tcp", 23, "Legacy cleartext Telnet TCP/23"),
]:
    app, _ = nsm.Application.objects.update_or_create(
        name=sname,
        defaults={
            "identifier": sname,
            "protocol": [proto],
            "destination_ports": [port],
            "description": desc,
        },
    )
    app_objs[sname] = app

appset_objs = {}
for gname, members, desc in [
    ("grp-web-ports", ["svc-tcp-80", "svc-tcp-443"], "HTTP and HTTPS web ports"),
    ("grp-blocked-legacy", ["svc-tcp-23"], "Blocked legacy cleartext protocols"),
]:
    aset, _ = nsm.ApplicationSet.objects.update_or_create(
        name=gname,
        defaults={"identifier": gname, "description": desc},
    )
    aset.applications.set([app_objs[m] for m in members])
    appset_objs[gname] = aset

# Security Zone Policies (ordered 1..7)
policies_spec = [
    (1, "legacy-allow-icmp-diag", "trust", "dmz", ["legacy-corp-desktop-01"], ["grp-dmz-web-servers"], [], [], ["permit"], "Brownfield pre-NetBox ICMP diagnostic rule"),
    (2, "inbound-ext-to-dmz-web", "untrust", "dmz", ["legacy-ext-client-01"], ["grp-dmz-web-servers"], [], ["grp-web-ports"], ["permit"], "[NETBOX-01] Inbound HTTP/HTTPS to DMZ web group"),
    (3, "deny-ext-to-dmz-admin", "untrust", "dmz", ["net-203-0-113-0-24"], ["grp-dmz-web-servers"], ["svc-tcp-8080"], [], ["deny"], "[NETBOX-02] Block untrust access to DMZ admin port 8080"),
    (4, "internal-trust-to-dmz-web", "trust", "dmz", ["legacy-corp-desktop-01"], ["grp-dmz-web-servers"], [], ["grp-web-ports"], ["permit"], "[NETBOX-03] Internal corp desktop access to DMZ web server"),
    (5, "outbound-trust-to-untrust-web", "trust", "untrust", ["legacy-corp-desktop-01"], ["legacy-ext-client-01"], [], ["grp-web-ports"], ["permit"], "[NETBOX-04] Corp desktop outbound HTTP/HTTPS web access"),
    (6, "outbound-trust-to-untrust-dns", "trust", "untrust", ["legacy-corp-desktop-01"], ["legacy-dns-resolver"], ["svc-udp-53"], [], ["permit"], "[NETBOX-05] Corp desktop outbound DNS lookup"),
    (7, "deny-trust-telnet-outbound", "trust", "untrust", ["grp-trust-workstations"], ["grp-untrust-nets"], [], ["grp-blocked-legacy"], ["deny"], "[NETBOX-06] Explicitly block cleartext Telnet outbound"),
]

for idx, pname, sz, dz, srcs, dsts, apps, asets, actions, desc in policies_spec:
    pol, _ = nsm.SecurityZonePolicy.objects.update_or_create(
        name=pname,
        defaults={
            "index": idx,
            "identifier": pname,
            "source_zone": zones[sz],
            "destination_zone": zones[dz],
            "policy_actions": actions,
            "description": desc,
        },
    )
    pol.source_address.set([addr_lists[s] for s in srcs])
    pol.destination_address.set([addr_lists[d] for d in dsts])
    pol.applications.set([app_objs[a] for a in apps])
    pol.application_sets.set([appset_objs[a] for a in asets])

# 4) Panorama ConfigPump ConnectionTemplate, Connection, and standalone vsys1 XPaths
ctpl, _ = ConnectionTemplate.objects.update_or_create(
    name="fw-edge-01-api",
    defaults={
        "panorama_url": "https://192.0.2.50",
        "token_key": "FW_EDGE_01_TOKEN",
        "request_timeout": 90,
        "file_name_prefix": "netbox",
        "description": "Direct PAN-OS 11.0.2 XML API connection to fw-edge-01 (RFC 5737 lab only)",
    },
)
ctpl.platforms.set([platform])

conn, _ = Connection.objects.update_or_create(
    name="edge-firewall-sync",
    defaults={"connection_template": ctpl},
)

VSYS = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"
MANUAL_XPATHS = [
    f"{VSYS}/address",
    f"{VSYS}/address-group",
    f"{VSYS}/service",
    f"{VSYS}/service-group",
    f"{VSYS}/rulebase/security/rules",
]

sync_status, _ = DeviceConfigSyncStatus.objects.update_or_create(
    device=fw,
    connection=conn,
    defaults={
        "deduce_xpaths": False,
        "manual_xpath_entries": MANUAL_XPATHS,
    },
)

print("NETBOX_SEEDED_OK:")
print(f"  Device          : {fw.name} (id={fw.pk}, primary_ip={fw.primary_ip4})")
print(f"  SecurityZones   : {nsm.SecurityZone.objects.count()}")
print(f"  Addresses       : {nsm.Address.objects.count()}")
print(f"  AddressSets     : {nsm.AddressSet.objects.count()}")
print(f"  Services (Apps) : {nsm.Application.objects.count()}")
print(f"  ServiceGroups   : {nsm.ApplicationSet.objects.count()}")
print(f"  ZonePolicies    : {nsm.SecurityZonePolicy.objects.count()}")
print(f"  ConfigPump Sync : id={sync_status.pk}, xpaths={len(sync_status.manual_xpath_entries)}")
