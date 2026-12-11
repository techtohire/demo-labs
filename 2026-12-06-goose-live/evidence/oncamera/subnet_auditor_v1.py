import json
import ipaddress
import sys

def main():
    if len(sys.argv) != 2:
        print("Usage: python subnet_auditor.py <subnets_json_file>")
        sys.exit(1)

    try:
        with open(sys.argv[1], 'r') as file:
            subnets_data = json.load(file)
    except FileNotFoundError:
        print(f"Error: File '{sys.argv[1]}' not found.")
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Failed to decode JSON in file '{sys.argv[1]}'.")
        sys.exit(1)

    subnets = subnets_data.get('subnets', [])

    # Check for duplicate (site, vlan) entries
    site_vlan_duplicates = {}
    for subnet in subnets:
        key = (subnet['site'], subnet['vlan'])
        if key in site_vlan_duplicates:
            site_vlan_duplicates[key].append(subnet['id'])
        else:
            site_vlan_duplicates[key] = [subnet['id']]

    # Check for overlapping CIDRs
    cidr_overlap = {}
    for subnet in subnets:
        cidr = subnet['cidr']
        try:
            ip_network = ipaddress.IPNetwork(cidr)
        except ValueError:
            print(f"Error: Invalid CIDR '{cidr}' in subnet '{subnet['id']}'.")
            sys.exit(1)

        # Check for overlaps with previously recorded CIDRs
        overlap = False
        for existing_cidr, existing_subnet in cidr_overlap.items():
            if ip_network.overlaps(ipaddress.IPNetwork(existing_cidr)):
                overlap = True
                break
        if overlap:
            print(f"Error: CIDR '{cidr}' in subnet '{subnet['id']}' overlaps with CIDR '{existing_cidr}' in subnet '{existing_subnet['id']}'.")
            sys.exit(1)
        cidr_overlap[cidr] = subnet

    # Report findings
    print("\nSubnet Audit Report:")
    print("------------------")

    # Report duplicate (site, vlan) entries
    duplicate_count = 0
    for key, ids in site_vlan_duplicates.items():
        if len(ids) > 1:
            duplicate_count += 1
            print(f"Duplicate (site, vlan) entry: site='{key[0]}', vlan='{key[1]}', subnets: {', '.join(ids)}")

    # Report overlapping CIDRs
    overlap_count = 0
    for cidr, subnet in cidr_overlap.items():
        for existing_cidr, existing_subnet in cidr_overlap.items():
            if cidr != existing_cidr and ipaddress.IPNetwork(cidr).overlaps(ipaddress.IPNetwork(existing_cidr)):
                overlap_count += 1
                print(f"Overlapping CIDRs: '{cidr}' in subnet '{subnet['id']}' and '{existing_cidr}' in subnet '{existing_subnet['id']}'.")
                break

    # Summary
    print(f"\nTotal duplicate (site, vlan) entries: {duplicate_count}")
    print(f"Total overlapping CIDRs: {overlap_count}")

    if duplicate_count > 0 or overlap_count > 0:
        print("\nAudit failed. Issues found.")
        sys.exit(1)
    else:
        print("\nAudit passed. No issues found.")
        sys.exit(0)

if __name__ == '__main__':
    main()