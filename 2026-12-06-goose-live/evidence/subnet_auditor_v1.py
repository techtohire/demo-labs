import json
import ipaddress
import sys

def load_subnets(json_file):
    try:
        with open(json_file, 'r') as f:
            data = json.load(f)
        return data.get('subnets', [])
    except Exception as e:
        print(f"Error loading JSON file: {e}")
        sys.exit(1)

def check_duplicate_site_vlan(subnets):
    site_vlan_map = {}
    duplicates = []
    for subnet in subnets:
        key = (subnet['site'], subnet['vlan'])
        if key in site_vlan_map:
            duplicates.append((site_vlan_map[key], subnet))
        else:
            site_vlan_map[key] = subnet
    return duplicates

def check_overlapping_cidrs(subnets):
    cidr_list = []
    overlapping = []
    for subnet in subnets:
        try:
            network = ipaddress.IPv4Network(subnet['cidr'], strict=False)
            cidr_list.append((network, subnet))
        except ValueError:
            print(f"Invalid CIDR: {subnet['cidr']}")
            sys.exit(1)
    
    for i in range(len(cidr_list)):
        for j in range(i + 1, len(cidr_list)):
            if cidr_list[i][0].overlaps(cidr_list[j][0]):
                overlapping.append((cidr_list[i][1], cidr_list[j][1]))
    return overlapping

def main(json_file):
    subnets = load_subnets(json_file)
    
    duplicates = check_duplicate_site_vlan(subnets)
    overlapping = check_overlapping_cidrs(subnets)
    
    print("\nAudit Report:")
    if duplicates:
        print(f"\nDuplicate (site, vlan) entries found: {len(duplicates)}")
        for dup in duplicates:
            print(f"- {dup[0]['id']} (site: {dup[0]['site']}, vlan: {dup[0]['vlan']}) and {dup[1]['id']} (site: {dup[1]['site']}, vlan: {dup[1]['vlan']})")
    if overlapping:
        print(f"\nOverlapping CIDRs found: {len(overlapping)}")
        for overlap in overlapping:
            print(f"- {overlap[0]['id']} ({overlap[0]['cidr']}) and {overlap[1]['id']} ({overlap[1]['cidr']})")
    
    if duplicates or overlapping:
        print("\nAudit failed. Issues found.")
        sys.exit(1)
    else:
        print("\nAudit passed. No issues found.")
        sys.exit(0)

if __name__ == '__main__':
    if len(sys.argv) != 2:
        print("Usage: python subnet_auditor.py <json_file>")
        sys.exit(1)
    main(sys.argv[1])