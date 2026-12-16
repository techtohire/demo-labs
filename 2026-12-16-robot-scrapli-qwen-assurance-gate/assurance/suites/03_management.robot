*** Settings ***
Library    ../NetKeywords.py

*** Test Cases ***
vyos-r1 SSH Should Listen Only On Management Address
    SSH Listen Address Should Be Only    vyos-r1    10.20.0.1

frr-core SSH Should Listen Only On Management Address
    SSH Listen Address Should Be Only    frr-core    10.12.0.2

vyos-r2 SSH Should Listen Only On Management Address
    SSH Listen Address Should Be Only    vyos-r2    10.23.0.2
