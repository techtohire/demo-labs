import sys
import json
import ipaddress

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 subnet_auditor.py <inventory_file>")
        sys.exit(1)

    inventory_file = sys.argv[1]
    try:
        with open(inventory_file, 'r') as f:
            inventory = json.load(f)
    except FileNotFoundError:
        print(f"Error: File '{inventory_file}' not found.")
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON in file '{inventory_file}'.")
        sys.exit(1)

    subnets = inventory.get('subnets', [])
    invalid_cidrs = []
    host_bits_set = []
    duplicate_site_vlan = set()
    seen_site_vlan = set()
    overlapping_cidrs = set()

    for subnet in subnets:
        id = subnet.get('id')
        site = subnet.get('site')
        vlan = subnet.get('vlan')
        cidr = subnet.get('cidr')
        gateway = subnet.get('gateway')
        device = subnet.get('device')

        if not cidr:
            print(f"Warning: Missing CIDR for subnet with id '{id}'.")
            continue

        try:
            network = ipaddress.IPv4Network(cidr, strict=True)
        except ValueError:
            try:
                network = ipaddress.IPv4Network(cidr, strict=False)
                host_bits_set.append((id, cidr, str(network)))
            except ValueError:
                invalid_cidrs.append((id, cidr))
                continue

        subnet['network'] = network
        if site and vlan:
            key = (site, vlan)
            if key in seen_site_vlan:
                duplicate_site_vlan.add(key)
            else:
                duplicate_site_vlan.add(key)

        for other_subnet in subnets:
            if subnet is other_subnet:
                continue
            other_id = other_subnet.get('id')
            other_network = other_subnet.get('network')
            if other_network and network.overlaps(other_network):
                overlapping_cidrs.add((id, other_id))

    print(f"Invalid CIDRs: {len(invalid_cidrs)}")
    for id, cidr in invalid_cidrs:
        print(f"  - {id}: {cidr}")

    print(f"Host bits set CIDRs: {len(host_bits_set)}")
    for id, cidr, normalized_cidr in host_bits_set:
        print(f"  - {id}: {cidr} -> {normalized_cidr}")

    print(f"Duplicate (site, vlan) pairs: {len(duplicate_site_vlan)}")
    for key in duplicate_site_vlan:
        print(f"  - {key}")

    print(f"Overlapping CIDRs: {len(overlapping_cidrs)}")
    for id1, id2 in overlapping_cidrs:
        print(f"  - {id1} and {id2}")

    if len(invalid_cidrs) == 0 and len(host_bits_set) == 0 and len(duplicate_site_vlan) == 0 and len(overlapping_cidrs) == 0:
        print("All checks passed.")
        sys.exit(0)
    else:
        print("Some issues found.")
        sys.exit(1)

if __name__ == '__main__':
    main()