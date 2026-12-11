import os
import sys
import csv
import argparse

# Function to parse BGP summary
def parse_bgp(filename):
    down_neighbors = []
    with open(filename, 'r') as file:
        for line in file:
            parts = line.split()
            if len(parts) > 1 and parts[0].count('.') == 3 and not parts[-1].isdigit():
                # The neighbor is down
                down_neighbors.append((parts[0], parts[-1]))
    return down_neighbors

# Function to parse interfaces
def parse_interfaces(filename, threshold):
    flagged_interfaces = []
    with open(filename, 'r') as file:
        interface = ""
        input_errors, crc_errors, output_errors = 0, 0, 0
        for line in file:
            if "is up" in line or "is down" in line:
                if input_errors > threshold or crc_errors > threshold or output_errors > threshold:
                    flagged_interfaces.append((interface, input_errors, crc_errors, output_errors))
                # Reset values
                interface = line.split(' is ')[0].strip()
                input_errors, crc_errors, output_errors = 0, 0, 0
            elif "input errors" in line:
                input_errors = int(line.split()[0])
                crc_errors = int(line.split()[3].replace(',', ''))
            elif " CRC," in line:
                crc_errors = int(line.split()[2])
            elif "output errors" in line:
                output_errors = int(line.split()[0])
        # Check the last interface
        if input_errors > threshold or crc_errors > threshold or output_errors > threshold:
            flagged_interfaces.append((interface, input_errors, crc_errors, output_errors))
    return flagged_interfaces

# Function to analyze data
def analyze_data(data_dir, threshold, csv_report, md_report):
    devices = {}
    for filename in os.listdir(data_dir):
        if filename.endswith('_bgp.txt'):
            device_name = filename.replace('_bgp.txt', '')
            bgp_issues = parse_bgp(os.path.join(data_dir, filename))
            devices.setdefault(device_name, {'bgp': [], 'interfaces': []})
            devices[device_name]['bgp'] = bgp_issues
        elif filename.endswith('_interfaces.txt'):
            device_name = filename.replace('_interfaces.txt', '')
            interface_issues = parse_interfaces(os.path.join(data_dir, filename), threshold)
            devices.setdefault(device_name, {'bgp': [], 'interfaces': []})
            devices[device_name]['interfaces'] = interface_issues
    # Writing reports
    with open(csv_report, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['device', 'type', 'item', 'detail', 'severity'])
        for device, issues in devices.items():
            for neighbor, status in issues['bgp']:
                writer.writerow([device, 'bgp', neighbor, status, 'down'])
            for interface, inp_err, crc_err, out_err in issues['interfaces']:
                writer.writerow([device, 'interface', interface,
                                 f'input_errors={inp_err},crc_errors={crc_err},output_errors={out_err}',
                                 'high'])
    with open(md_report, 'w') as mdfile:
        for device, issues in devices.items():
            mdfile.write(f'## {device}\n')
            if issues['bgp']:
                mdfile.write('### BGP Issues\n')
                for neighbor, status in issues['bgp']:
                    mdfile.write(f'- Neighbor {neighbor} is {status}\n')
            if issues['interfaces']:
                mdfile.write('### Interface Issues\n')
                for interface, inp_err, crc_err, out_err in issues['interfaces']:
                    mdfile.write(f'- Interface {interface}: input_errors={inp_err}, crc_errors={crc_err}, output_errors={out_err}\n')
    return any(devices.values())

# Main entry point
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Network health triage tool')
    parser.add_argument('--data', default='./data', help='Directory containing device data files')
    parser.add_argument('--threshold', type=int, default=1000, help='Error threshold for interfaces')
    parser.add_argument('--csv', default='report.csv', help='CSV report output file')
    parser.add_argument('--md', default='report.md', help='Markdown report output file')
    
    args = parser.parse_args()
    
    issues_found = analyze_data(args.data, args.threshold, args.csv, args.md)
    
    if issues_found:
        print("Issues were found!")
        sys.exit(1)
    else:
        print("No issues found.")
        sys.exit(0)
