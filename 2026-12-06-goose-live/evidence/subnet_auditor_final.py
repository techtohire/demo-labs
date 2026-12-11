import sys
import json
import ipaddress

def main():
    try:
        with open(sys.argv[1], "r") as f: data = json.load(f)
    except json.JSONDecodeError:
        print("Invalid JSON input")
        sys.exit(1)

    subnets = data.get("subnets", [])
    invalid_cidrs = []
    host_bits_set = []
    seen_site_vlan = set()
    duplicate_site_vlan = set()
    overlapping_cidrs = set()

    valid_networks = []

    for subnet in subnets:
        id_ = subnet.get("id")
        cidr = subnet.get("cidr")
        site = subnet.get("site")
        vlan = subnet.get("vlan")
        
        if not cidr:
            print(f"Missing CIDR for subnet {id_}")
            continue
        
        try:
            network = ipaddress.IPv4Network(cidr, strict=True)
            valid_networks.append((id_, network))
        except ValueError:
            try:
                network = ipaddress.IPv4Network(cidr, strict=False)
                valid_networks.append((id_, network))
                host_bits_set.append((id_, cidr, str(network)))
            except ValueError:
                invalid_cidrs.append((id_, cidr))
                continue
        
    
    # Check for duplicates in (site, vlan)
    for subnet in subnets:
        site = subnet.get("site")
        vlan = subnet.get("vlan")
        if site and vlan:
            key = (site, vlan)
            if key in seen_site_vlan:
                duplicate_site_vlan.add(key)
            else:
                seen_site_vlan.add(key)

    # Check for overlaps among valid networks
    for i in range(len(valid_networks)):
        for j in range(i + 1, len(valid_networks)):
            id1, net1 = valid_networks[i]
            id2, net2 = valid_networks[j]
            if net1.overlaps(net2):
                overlapping_cidrs.add((id1, id2))

    # Print results
    print(f"Invalid CIDRs: {len(invalid_cidrs)}")
    for id_, cidr in invalid_cidrs:
        print(f"\t{id_}: {cidr}")

    print(f"Host bits set CIDRs: {len(host_bits_set)}")
    for id_, original_cidr, normalized_cidr in host_bits_set:
        print(f"\t{id_}: {original_cidr} -> {normalized_cidr}")

    print(f"Duplicate (site, vlan) pairs: {len(duplicate_site_vlan)}")
    for key in duplicate_site_vlan:
        print(f"\t{key}")

    print(f"Overlapping CIDRs: {len(overlapping_cidrs)}")
    for id1, id2 in overlapping_cidrs:
        print(f"\t{id1} and {id2}")

    # Exit with 0 if no issues found
    if (len(invalid_cidrs) == 0 and len(host_bits_set) == 0 and len(duplicate_site_vlan) == 0 and len(overlapping_cidrs) == 0):
        sys.exit(0)
    else:
        sys.exit(1)

if __name__ == "__main__":
    main()