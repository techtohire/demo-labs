"""NetBox Custom Script: Compile NetBox Security models into PAN-OS ConfigContext."""
from dcim.models import Device
from extras.models import ConfigContext
from extras.scripts import Script, ObjectVar
import netbox_security.models as nsm
from netbox_panorama_configpump_plugin.device_config_sync_status.models import (
    DeviceConfigSyncStatus,
)


class SyncPanosSecurityContext(Script):
    class Meta:
        name = "Sync NetBox Security to PAN-OS Context"
        description = (
            "Compile NetBox Security Zones, Addresses, Address Sets, Applications, "
            "Application Sets, and Security Zone Policies into the firewall's "
            "ConfigContext and recalculate Panorama ConfigPump XML diffs."
        )
        commit_default = True

    firewall = ObjectVar(
        model=Device,
        description="Target Palo Alto firewall modeled in NetBox DCIM (defaults to fw-edge-01)",
        required=False,
    )

    def run(self, data, commit):
        fw = data.get("firewall") or Device.objects.get(name="fw-edge-01")

        addresses = []
        for a in nsm.Address.objects.all().order_by("name"):
            target = a.assigned_object
            cidr = str(getattr(target, "address", None) or getattr(target, "prefix", ""))
            addresses.append(
                {"name": a.name, "ip_netmask": cidr, "description": a.description or ""}
            )

        address_groups = []
        for g in nsm.AddressSet.objects.all().order_by("name"):
            members = sorted(m.name for m in g.addresses.all())
            address_groups.append(
                {"name": g.name, "members": members, "description": g.description or ""}
            )

        services = []
        for s in nsm.Application.objects.all().order_by("name"):
            proto = (s.protocol[0] if s.protocol else "tcp").lower()
            port = str(s.destination_ports[0]) if s.destination_ports else "80"
            services.append(
                {
                    "name": s.name,
                    "protocol": proto,
                    "port": port,
                    "description": s.description or "",
                }
            )

        service_groups = []
        for sg in nsm.ApplicationSet.objects.all().order_by("name"):
            members = sorted(m.name for m in sg.applications.all())
            service_groups.append({"name": sg.name, "members": members})

        rules = []
        for p in nsm.SecurityZonePolicy.objects.all().order_by("index", "name"):
            srcs = [al.name for al in p.source_address.all()]
            dsts = [al.name for al in p.destination_address.all()]
            svcs = [a.name for a in p.applications.all()] + [
                g.name for g in p.application_sets.all()
            ]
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

        ctx_name = f"panos-{fw.name}-policy"
        ctx, _ = ConfigContext.objects.update_or_create(
            name=ctx_name,
            defaults={
                "weight": 1000,
                "is_active": True,
                "description": f"Auto-compiled from NetBox Security models for {fw.name}",
                "data": ctx_data,
            },
        )
        if fw.platform:
            ctx.platforms.set([fw.platform])

        self.log_success(
            f"Updated ConfigContext '{ctx.name}' for {fw.name}: "
            f"{len(addresses)} addresses, {len(address_groups)} address groups, "
            f"{len(services)} services, {len(service_groups)} service groups, "
            f"{len(rules)} security rules."
        )

        sync_status = DeviceConfigSyncStatus.objects.filter(device=fw).first()
        if sync_status:
            rendered = sync_status.get_rendered_configuration()
            sync_status.save()
            self.log_info(
                f"Rendered PAN-OS XML: {len(rendered)} chars | "
                f"config_render_ok={sync_status.config_render_ok}"
            )
            self.log_info(
                f"ConfigPump Diff vs live {fw.name}: "
                f"+{sync_status.lines_added} added / "
                f"-{sync_status.lines_removed} removed / "
                f"~{sync_status.lines_changed} changed"
            )
            return (
                f"Synced {len(rules)} rules ({len(rendered)} chars XML). "
                f"Diff: +{sync_status.lines_added} / -{sync_status.lines_removed} / ~{sync_status.lines_changed}"
            )
        return f"Updated ConfigContext '{ctx.name}' with {len(rules)} rules."
