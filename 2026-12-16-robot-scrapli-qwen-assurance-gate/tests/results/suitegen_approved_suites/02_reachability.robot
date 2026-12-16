*** Settings ***
Library    ../NetKeywords.py

*** Test Cases ***
vyos-r1 Should Ping frr-core Loopback
    Ping From Device Should Succeed    vyos-r1    10.255.0.2

vyos-r1 Should Ping vyos-r2 Loopback
    Ping From Device Should Succeed    vyos-r1    10.255.0.3

vyos-r2 Should Ping vyos-r1 Loopback
    Ping From Device Should Succeed    vyos-r2    10.255.0.1

vyos-r2 Should Ping frr-core Loopback
    Ping From Device Should Succeed    vyos-r2    10.255.0.2

client1 Should Ping Far-side LAN Gateway
    Ping From Device Should Succeed    client1    198.51.100.1

client1 Should Ping vyos-r2 Loopback
    Ping From Device Should Succeed    client1    10.255.0.3
