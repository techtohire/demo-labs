import sys

def normalize_lines(lines):
    """Remove blank lines and comment lines, but preserve indentation and '!' separators."""
    norm = []
    for line in lines:
        # Remove blank lines and comment lines, but keep '!' and indentation
        s = line.rstrip('\n')
        if not s.strip():
            continue
        if s.strip().startswith('!'):
            norm.append('!')
            continue
        norm.append(s)
    return norm

def parse_interfaces(lines):
    """
    Parse interface blocks into a dict:
    {interface_name: {attribute: value, ...}}
    """
    interfaces = {}
    current = None
    attrs = {}
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        # Start of interface block
        if stripped.startswith('interface '):
            if current:
                interfaces[current] = attrs
            current = stripped[len('interface '):].strip()
            attrs = {}
        elif current is not None:
            # End of interface block: a non-indented line or a '!' line
            if (not line.startswith(' ')) or stripped == '!':
                interfaces[current] = attrs
                current = None
                attrs = {}
            else:
                # Admin state
                if stripped == 'shutdown':
                    attrs['admin_state'] = 'shutdown'
                elif stripped == 'no shutdown':
                    attrs['admin_state'] = 'no shutdown'
                elif stripped.startswith('ip address '):
                    attrs['ip address'] = stripped[len('ip address '):].strip()
                elif stripped.startswith('description '):
                    attrs['description'] = stripped[len('description '):].strip()
                # else: ignore other lines for drift
    if current:
        interfaces[current] = attrs
    return interfaces

def extract_globals(lines):
    """Return set of global config lines (not in interface blocks)."""
    globals_set = set()
    in_iface = False
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        # Start of interface block
        if stripped.startswith('interface '):
            in_iface = True
            continue
        # End of interface block: a non-indented line or a '!' line
        if in_iface:
            if (not line.startswith(' ')) or stripped == '!':
                in_iface = False
        if not in_iface and stripped != '!':
            # Only add lines that are not part of interface blocks and not '!'
            globals_set.add(stripped)
    return globals_set

def compare_configs(intended_text: str, running_text: str) -> dict:
    """
    Compare intended and running configs.
    Returns dict with keys: missing, extra, changed.
    """
    intended_lines = normalize_lines(intended_text.splitlines())
    running_lines = normalize_lines(running_text.splitlines())

    # Parse interfaces
    intended_ifaces = parse_interfaces(intended_lines)
    running_ifaces = parse_interfaces(running_lines)

    # Global lines (not in interface blocks)
    intended_globals = extract_globals(intended_lines)
    running_globals = extract_globals(running_lines)

    # Handle ntp server drift as 'changed', not missing/extra
    def extract_ntp_server(globals_set):
        for line in globals_set:
            if line.startswith('ntp server '):
                return line[len('ntp server '):].strip()
        return None

    intended_ntp = extract_ntp_server(intended_globals)
    running_ntp = extract_ntp_server(running_globals)

    # Remove ntp server lines from globals before diffing
    intended_globals_no_ntp = set(l for l in intended_globals if not l.startswith('ntp server '))
    running_globals_no_ntp = set(l for l in running_globals if not l.startswith('ntp server '))

    missing = sorted(list(intended_globals_no_ntp - running_globals_no_ntp))
    extra = sorted(list(running_globals_no_ntp - intended_globals_no_ntp))

    changed = []
    # For each interface present in both
    for iface in set(intended_ifaces.keys()).union(running_ifaces.keys()):
        i_attrs = intended_ifaces.get(iface, {})
        r_attrs = running_ifaces.get(iface, {})
        all_keys = set(i_attrs.keys()).union(r_attrs.keys())
        for key in all_keys:
            i_val = i_attrs.get(key)
            r_val = r_attrs.get(key)
            if i_val != r_val:
                changed.append({
                    'interface': iface,
                    'attribute': key,
                    'intended': i_val,
                    'running': r_val
                })

    # If ntp server is present in either config, and differs, report as changed
    if intended_ntp is not None or running_ntp is not None:
        if intended_ntp != running_ntp:
            changed.append({
                'interface': None,
                'attribute': 'ntp_server',
                'intended': intended_ntp,
                'running': running_ntp
            })

    return {'missing': missing, 'extra': extra, 'changed': changed}

def print_drift_report(drift):
    if not drift['missing'] and not drift['extra'] and not drift['changed']:
        print("No drift detected.")
        return
    if drift['missing']:
        print("Missing global lines (in intended, not in running):")
        for line in drift['missing']:
            print(f"  - {line}")
    if drift['extra']:
        print("Extra global lines (in running, not in intended):")
        for line in drift['extra']:
            print(f"  + {line}")
    if drift['changed']:
        print("Changed interface attributes:")
        for ch in drift['changed']:
            print(f"  * Interface {ch['interface']}: {ch['attribute']}: intended='{ch['intended']}' running='{ch['running']}'")

def main():
    if len(sys.argv) != 3:
        print("Usage: python driftcheck.py <intended_file> <running_file>")
        sys.exit(2)
    with open(sys.argv[1]) as f:
        intended = f.read()
    with open(sys.argv[2]) as f:
        running = f.read()
    drift = compare_configs(intended, running)
    print_drift_report(drift)
    if drift['missing'] or drift['extra'] or drift['changed']:
        sys.exit(1)
    sys.exit(0)

if __name__ == "__main__":
    main()
