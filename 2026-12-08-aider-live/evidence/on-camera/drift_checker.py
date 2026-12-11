import sys

def parse_config(text):
    config = {
        'ntp_servers': set(),
        'logging_hosts': set(),
        'interfaces': {},
        'static_routes': []
    }
    current_section = None
    current_interface = None
    in_route = False
    route_destination = None
    route_mask = None
    route_next_hop = None

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('!'):
            continue
        if line == 'end':
            current_section = None
            current_interface = None
            in_route = False
            route_destination = None
            route_mask = None
            route_next_hop = None
            continue
        if line.startswith('router bgp'):
            current_section = 'router_bgp'
            continue
        if line.startswith('ip route'):
            in_route = True
            parts = line.split()
            route_destination = parts[2]
            route_mask = parts[3]
            route_next_hop = parts[4]
            config['static_routes'].append((route_destination, route_mask, route_next_hop))
            continue
        if line.startswith('interface'):
            current_interface = line.split()[-1]
            current_section = 'interface'
            config['interfaces'][current_interface] = {
                'ip_address': None,
                'shutdown': False
            }
            continue
        if line.startswith('ntp server'):
            config['ntp_servers'].add(line.split()[-1])
            continue
        if line.startswith('logging host'):
            config['logging_hosts'].add(line.split()[-1])
            continue
        if in_route:
            if line.startswith('ip route'):
                parts = line.split()
                route_destination = parts[2]
                route_mask = parts[3]
                route_next_hop = parts[4]
                config['static_routes'].append((route_destination, route_mask, route_next_hop))
            elif line.startswith('no shutdown'):
                in_route = False
            elif line.startswith('shutdown'):
                in_route = False
            else:
                in_route = False
        elif line.startswith('ip address'):
            if current_interface:
                config['interfaces'][current_interface]['ip_address'] = ' '.join(line.split()[2:4])
        elif line.startswith('shutdown'):
            if current_interface:
                config['interfaces'][current_interface]['shutdown'] = True
        elif line.startswith('no shutdown'):
            if current_interface:
                config['interfaces'][current_interface]['shutdown'] = False
        elif line.startswith('ip route') or line.startswith('router') or line.startswith('ntp') or line.startswith('logging') or line == 'end':
            current_interface = None

    return config

def compare_configs(intended_text, running_text):
    intended = parse_config(intended_text)
    running = parse_config(running_text)

    drift = []

    # Check NTP servers
    intended_servers = set(intended['ntp_servers'])
    running_servers = set(running['ntp_servers'])
    drift.extend(f"Missing NTP server: {s}" for s in intended_servers - running_servers)
    drift.extend(f"Extra NTP server: {s}" for s in running_servers - intended_servers)

    # Check logging hosts
    intended_hosts = set(intended['logging_hosts'])
    running_hosts = set(running['logging_hosts'])
    drift.extend(f"Missing logging host: {h}" for h in intended_hosts - running_hosts)
    drift.extend(f"Extra logging host: {h}" for h in running_hosts - intended_hosts)

    # Check interfaces
    for interface in intended['interfaces']:
        running_interface = running['interfaces'].get(interface)
        if not running_interface:
            drift.append(f"Missing interface: {interface}")
            continue

        # Check IP address
        intended_ip = intended['interfaces'][interface]['ip_address']
        running_ip = running_interface['ip_address']
        if intended_ip != running_ip:
            drift.append(f"Interface {interface} ip address mismatch: intended {intended_ip}, running {running_ip}")

        # Check shutdown state
        intended_shutdown = intended['interfaces'][interface]['shutdown']
        running_shutdown = running_interface['shutdown']
        if intended_shutdown != running_shutdown:
            state = "shutdown" if running_shutdown else "no shutdown"
            drift.append(f"Interface {interface} admin state mismatch: intended {('no shutdown' if not intended_shutdown else 'shutdown')}, running {state}")

    # Check static routes
    intended_routes = set(intended['static_routes'])
    running_routes = set(running['static_routes'])
    
    for route in intended_routes:
        if route not in running_routes:
            drift.append(f"Missing static route: {route[0]} {route[1]} via {route[2]}")
    
    for route in running_routes:
        if route not in intended_routes:
            drift.append(f"Extra static route: {route[0]} {route[1]} via {route[2]}")

    return sorted(drift)

def main():
    if len(sys.argv) != 3:
        print("Usage: python drift_checker.py <intended_file> <running_file>")
        return
    
    intended_file = sys.argv[1]
    running_file = sys.argv[2]
    
    with open(intended_file, 'r') as f:
        intended_text = f.read()
    
    with open(running_file, 'r') as f:
        running_text = f.read()
    
    drift = compare_configs(intended_text, running_text)
    
    if not drift:
        print("No drift detected.")
    else:
        for item in drift:
            print(item)

if __name__ == '__main__':
    main()
