import pytest
import os
from netcheck import parse_bgp, parse_interfaces, analyze_data

DATA_DIR = './data'

# Ensure the test data directory exists
def test_data_dir_exists():
    assert os.path.exists(DATA_DIR), 'Data directory does not exist'

# Test parsing BGP data
def test_parse_bgp():
    filename = os.path.join(DATA_DIR, 'core-rtr-1_bgp.txt')
    expected = [('198.51.100.6', 'Idle')]
    assert parse_bgp(filename) == expected

# Test parsing interfaces data
def test_parse_interfaces():
    filename = os.path.join(DATA_DIR, 'core-rtr-1_interfaces.txt')
    threshold = 1000
    expected = [('GigabitEthernet0/1', 15234, 9876, 455)]
    assert parse_interfaces(filename, threshold) == expected

# Test overall analysis function
def test_analyze_data():
    csv_report = 'report.csv'
    md_report = 'report.md'
    threshold = 1000
    issues_found = analyze_data(DATA_DIR, threshold, csv_report, md_report)
    assert issues_found
    
    # Validate the expected findings in the output files
    with open(csv_report, 'r') as csvfile:
        csv_content = csvfile.read()
        assert 'core-rtr-1,bgp,198.51.100.6,Idle,down' in csv_content
        assert 'core-rtr-1,interface,GigabitEthernet0/1,"input_errors=15234,crc_errors=9876,output_errors=455",high' in csv_content
    
    with open(md_report, 'r') as mdfile:
        md_content = mdfile.read()
        assert '## core-rtr-1' in md_content
        assert '- Neighbor 198.51.100.6 is Idle' in md_content
        assert '- Interface GigabitEthernet0/1: input_errors=15234, crc_errors=9876, output_errors=455' in md_content
