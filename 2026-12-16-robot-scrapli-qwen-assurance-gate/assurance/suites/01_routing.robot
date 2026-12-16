*** Settings ***
Library    ../NetKeywords.py

*** Test Cases ***
OSPF Adjacency vyos-r1 With frr-core Should Be Full
    OSPF Neighbor Should Be Full    vyos-r1    10.255.0.2

OSPF Adjacency frr-core With vyos-r1 Should Be Full
    OSPF Neighbor Should Be Full    frr-core    10.255.0.1

eBGP Session frr-core With vyos-r2 Should Be Established With Min Prefixes
    BGP Peer Should Be Established With Min Prefixes    frr-core    10.23.0.2    2

eBGP Session vyos-r2 With frr-core Should Be Established With Min Prefixes
    BGP Peer Should Be Established With Min Prefixes    vyos-r2    10.23.0.1    4

vyos-r1 Should Have Route To 10.255.0.2/32
    Route Should Be Present    vyos-r1    10.255.0.2/32

vyos-r1 Should Have Route To 10.255.0.3/32
    Route Should Be Present    vyos-r1    10.255.0.3/32

vyos-r1 Should Have Route To 198.51.100.0/24
    Route Should Be Present    vyos-r1    198.51.100.0/24

frr-core Should Have Route To 10.20.0.0/24
    Route Should Be Present    frr-core    10.20.0.0/24

frr-core Should Have Route To 10.255.0.1/32
    Route Should Be Present    frr-core    10.255.0.1/32

frr-core Should Have Route To 10.255.0.3/32
    Route Should Be Present    frr-core    10.255.0.3/32

frr-core Should Have Route To 198.51.100.0/24
    Route Should Be Present    frr-core    198.51.100.0/24

vyos-r2 Should Have Route To 10.20.0.0/24
    Route Should Be Present    vyos-r2    10.20.0.0/24

vyos-r2 Should Have Route To 10.255.0.1/32
    Route Should Be Present    vyos-r2    10.255.0.1/32

vyos-r2 Should Have Route To 10.255.0.2/32
    Route Should Be Present    vyos-r2    10.255.0.2/32
