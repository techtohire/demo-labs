import pytest
from driftcheck import compare_configs

def test_identical_configs():
    cfg = """
    !
    hostname router1
    !
    interface GigabitEthernet0/1
     description Uplink
     ip address 198.51.100.1 255.255.255.0
     no shutdown
    !
    """
    drift = compare_configs(cfg, cfg)
    assert drift['missing'] == []
    assert drift['extra'] == []
    assert drift['changed'] == []

def test_missing_and_extra_global():
    intended = """
    hostname router1
    service timestamps debug datetime msec
    !
    """
    running = """
    hostname router1
    !
    banner motd ^CUnauthorized access prohibited^C
    """
    drift = compare_configs(intended, running)
    assert drift['missing'] == ['service timestamps debug datetime msec']
    assert drift['extra'] == ['banner motd ^CUnauthorized access prohibited^C']
    assert drift['changed'] == []

def test_interface_ip_change():
    intended = """
    interface GigabitEthernet0/1
     ip address 198.51.100.1 255.255.255.0
     no shutdown
    !
    """
    running = """
    interface GigabitEthernet0/1
     ip address 198.51.100.2 255.255.255.0
     no shutdown
    !
    """
    drift = compare_configs(intended, running)
    assert drift['missing'] == []
    assert drift['extra'] == []
    assert drift['changed'] == [
        {'interface': 'GigabitEthernet0/1', 'attribute': 'ip address',
         'intended': '198.51.100.1 255.255.255.0', 'running': '198.51.100.2 255.255.255.0'}
    ]

def test_interface_admin_state_flip():
    intended = """
    interface GigabitEthernet0/2
     ip address 192.0.2.10 255.255.255.0
     no shutdown
    !
    """
    running = """
    interface GigabitEthernet0/2
     ip address 192.0.2.10 255.255.255.0
     shutdown
    !
    """
    drift = compare_configs(intended, running)
    # Only admin_state should be reported as changed
    assert drift['missing'] == []
    assert drift['extra'] == []
    assert drift['changed'] == [
        {'interface': 'GigabitEthernet0/2', 'attribute': 'admin_state',
         'intended': 'no shutdown', 'running': 'shutdown'}
    ]

def test_ntp_server_change():
    intended = """
    ntp server 203.0.113.123
    """
    running = """
    ntp server 203.0.113.200
    """
    drift = compare_configs(intended, running)
    # The ntp server line should not appear in missing or extra
    assert drift['missing'] == []
    assert drift['extra'] == []
    # It should appear in changed with attribute 'ntp_server' and interface None
    assert drift['changed'] == [
        {'interface': None, 'attribute': 'ntp_server', 'intended': '203.0.113.123', 'running': '203.0.113.200'}
    ]

def test_global_line_after_interface_block():
    intended = """
    interface GigabitEthernet0/0
     ip address 192.0.2.1 255.255.255.0
     no shutdown
    !
    logging host 203.0.113.50
    ntp server 203.0.113.123
    """
    running = """
    interface GigabitEthernet0/0
     ip address 192.0.2.1 255.255.255.0
     no shutdown
    !
    ntp server 203.0.113.123
    """
    drift = compare_configs(intended, running)
    assert 'logging host 203.0.113.50' in drift['missing']
