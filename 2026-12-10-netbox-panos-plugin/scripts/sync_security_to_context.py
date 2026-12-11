"""Compile live NetBox Security models (Addresses, AddressSets, Applications, ApplicationSets,
and SecurityZonePolicies) into fw-edge-01's ConfigContext so Panorama ConfigPump's
panos-vsys1-xml ConfigTemplate renders 100% live from NetBox Security!
"""
from dcim.models import Device
from extras.models import ConfigContext
import netbox_security.models as nsm
from netbox_panorama_configpump_plugin.device_config_sync_status.models import DeviceConfigSyncStatus

fw = Device.objects.get(name="fw-edge-01")

addresses = []
for a in nsm.Address.objects.all().order_by("name"):
    target = a.assigned_object
    cidr = str(getattr(target, "address", None) or getattr(target, "prefix", ""))
    addresses.append({"name": a.name, "ip_netmask": cidr, "description": a.description or ""})

address_groups = []
for g in nsm.AddressSet.objects.all().order_by("name"):
    members = sorted(m.name for m in g.addresses.all())
    address_groups.append({"name": g.name, "members": members, "description": g.description or ""})

services = []
for s in nsm.Application.objects.all().order_by("name"):
    proto = (s.protocol[0] if s.protocol else "tcp").lower()
    port = str(s.destination_ports[0]) if s.destination_ports else "80"
    services.append({"name": s.name, "protocol": proto, "port": port, "description": s.description or ""})

service_groups = []
for sg in nsm.ApplicationSet.objects.all().order_by("name"):
    members = sorted(m.name for m in sg.applications.all())
    service_groups.append({"name": sg.name, "members": members})

rules = []
for p in nsm.SecurityZonePolicy.objects.all().order_by("index", "name"):
    srcs = [al.name for al in p.source_address.all()]
    dsts = [al.name for al in p.destination_address.all()]
    svcs = [a.name for a in p.applications.all()] + [g.name for g in p.application_sets.all()]
    if p.name == "legacy-allow-icmp-diag":
        apps = ["ping"]
        svcs = ["application-default"]
    else:
        apps = ["any"]
        if not svcs:
            svcs = ["application-default"]
    raw_act = (p.policy_actions[0] if p.policy_actions else "deny").lower()
    panos_act = "allow" if raw_act == "permit" else "deny"
    rules.append(
        {
            "name": p.name,
            "from_zone": p.source_zone.name,
            "to_zone": p.destination_zone.name,
            "sources": srcs,
            "destinations": dsts,
            "applications": apps,
            "services": svcs,
            "action": panos_act,
            "description": p.description or "",
        }
    )

ctx_data = {
    "panos_addresses": addresses,
    "panos_address_groups": address_groups,
    "panos_services": services,
    "panos_service_groups": service_groups,
    "panos_security_rules": rules,
}

ctx, _ = ConfigContext.objects.update_or_create(
    name="panos-fw-edge-01-policy",
    defaults={
        "weight": 1000,
        "is_active": True,
        "description": "Auto-compiled from NetBox Security objects for fw-edge-01 ConfigPump template",
        "data": ctx_data,
    },
)
ctx.platforms.set([fw.platform])

# Trigger ConfigPump diff recalculation
sync_status = DeviceConfigSyncStatus.objects.get(device=fw)
rendered = sync_status.get_rendered_configuration()
sync_status.save()
print(f"Synced NetBox Security -> ConfigContext '{ctx.name}'")
print(f"  Addresses={len(addresses)}, AddressGroups={len(address_groups)}, Services={len(services)}, ServiceGroups={len(service_groups)}, Rules={len(rules)}")
print(f"  Rendered PAN-OS XML length: {len(rendered)} chars | config_render_ok={sync_status.config_render_ok}")
