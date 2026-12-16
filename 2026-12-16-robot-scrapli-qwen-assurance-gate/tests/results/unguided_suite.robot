```robotframework
*** Settings ***
Documentation     Network Assurance Test Suite - verifies routing, data-plane, and management-plane intents
...               against vyos-r1, frr-core, vyos-r2, and client1.
Library           SSHLibrary
Library           String
Library           Collections
Library           OperatingSystem

Suite Setup       Open All Connections
Suite Teardown    Close All Connections

*** Variables ***
${VYOS_R1_HOST}       vyos-r1
${FRR_CORE_HOST}      frr-core
${VYOS_R2_HOST}       vyos-r2
${CLIENT1_HOST}       client1
${SSH_TIMEOUT}        30s
${RETRY_INTERVAL}     5s
${RETRY_COUNT}        6

# Router IDs
${R1_ROUTER_ID}       10.255.0.1
${FRR_ROUTER_ID}      10.255.0.2
${R2_ROUTER_ID}       10.255.0.3

# Management addresses
${R1_MGMT_IP}         10.20.0.1
${FRR_MGMT_IP}        10.12.0.2
${R2_MGMT_IP}         10.23.0.2

*** Keywords ***
Open All Connections
    [Documentation]    Open SSH connections to all devices
    Open Connection To Device    ${VYOS_R1_HOST}
    Open Connection To Device    ${FRR_CORE_HOST}
    Open Connection To Device    ${VYOS_R2_HOST}
    Open Connection To Device    ${CLIENT1_HOST}

Open Connection To Device
    [Documentation]    Open an SSH connection to the given host
    [Arguments]    ${host}
    Open Connection    ${host}    timeout=${SSH_TIMEOUT}
    Wait Until Keyword Succeeds    ${RETRY_COUNT}x    ${RETRY_INTERVAL}
    ...    Execute Command    echo "connected"
    [Return]    ${host}

Execute Command
    [Documentation]    Execute a command on the currently selected connection
    [Arguments]    ${command}
    ${result}=    Execute Command    ${command}    strip=True    timeout=${SSH_TIMEOUT}
    [Return]    ${result}

Execute Command On Device
    [Documentation]    Execute a command on a specific device by host
    [Arguments]    ${host}    ${command}
    ${conn}=    Acquire Connection    ${host}
    ${result}=    Execute Command    ${command}    strip=True    timeout=${SSH_TIMEOUT}
    Release Connection    ${conn}
    [Return]    ${result}

Should Contain Anywhere
    [Documentation]    Assert that ${expected} appears anywhere in ${actual}
    [Arguments]    ${actual}    ${expected}
    Should Contain    ${actual}    ${expected}    msg=Expected '${expected}' not found in output

Should Not Contain Anywhere
    [Documentation]    Assert that ${expected} does NOT appear in ${actual}
    [Arguments]    ${actual}    ${expected}
    Should Not Contain    ${actual}    ${expected}    msg=Unexpected '${expected}' found in output

Wait For OSPF Neighbor Full
    [Documentation]    Retry until OSPF neighbor with given router-id shows FULL state
    [Arguments]    ${host}    ${neighbor_router_id}
    Wait Until Keyword Succeeds    ${RETRY_COUNT}x    ${RETRY_INTERVAL}
    ...    Verify OSPF Neighbor Full    ${host}    ${neighbor_router_id}

Verify OSPF Neighbor Full
    [Documentation]    Check that a specific OSPF neighbor is in FULL state
    [Arguments]    ${host}    ${neighbor_router_id}
    ${output}=    Execute Command On Device    ${host}    vtysh -c "show ip ospf neighbor"
    ${lines}=    Split To Lines    ${output}
    ${found}=    Set Variable    ${False}
    FOR    ${line}    IN    @{lines}
        ${fields}=    Split String    ${line}
        ${neighbor_id}=    Set Variable    ${fields}[0]
        ${state}=    Set Variable    ${fields}[1]
        IF    "${neighbor_id}" == "${neighbor_router_id}"
            Should Contain    ${state}    Full    msg=OSPF neighbor ${neighbor_router_id} on ${host} is not FULL (state: ${state})
            ${found}=    Set Variable    ${True}
        END
    END
    IF    not ${found}
        Fail    OSPF neighbor ${neighbor_router_id} not found on ${host}
    END

Wait For BGP Established
    [Documentation]    Retry until BGP neighbor is Established
    [Arguments]    ${host}    ${neighbor_ip}
    Wait Until Keyword Succeeds    ${RETRY_COUNT}x    ${RETRY_INTERVAL}
    ...    Verify BGP Established    ${host}    ${neighbor_ip}

Verify BGP Established
    [Documentation]    Check that a BGP neighbor is in Established state
    [Arguments]    ${host}    ${neighbor_ip}
    ${output}=    Execute Command On Device    ${host}    vtysh -c "show bgp summary"
    ${lines}=    Split To Lines    ${output}
    ${found}=    Set Variable    ${False}
    FOR    ${line}    IN    @{lines}
        IF    "${neighbor_ip}" in "${line}"
            Should Contain Anywhere    ${line}    Established    msg=BGP neighbor ${neighbor_ip} on ${host} is not Established
            ${found}=    Set Variable    ${True}
        END
    END
    IF    not ${found}
        Fail    BGP neighbor ${neighbor_ip} not found on ${host}
    END

Verify BGP Received Prefix Count
    [Documentation]    Verify BGP neighbor has received at least the minimum number of prefixes
    [Arguments]    ${host}    ${neighbor_ip}    ${min_prefixes}
    ${output}=    Execute Command On Device    ${host}    vtysh -c "show bgp summary"
    ${lines}=    Split To Lines    ${output}
    ${found}=    Set Variable    ${False}
    FOR    ${line}    IN    @{lines}
        IF    "${neighbor_ip}" in "${line}"
            ${fields}=    Split String    ${line}
            # In FRR show bgp summary, received prefixes are typically in the last columns
            # The total received count is usually field index 10 or similar
            ${received}=    Set Variable    ${0}
            FOR    ${field}    IN    @{fields}
                ${is_number}=    Evaluate    str(${field}).isdigit()
                IF    ${is_number} and int(${field}) > ${received}
                    ${received}=    Set Variable    ${field}
                END
            END
            ${received_int}=    Convert To Integer    ${received}
            Should Be True    ${received_int} >= ${min_prefixes}
            ...    msg=BGP neighbor ${neighbor_ip} on ${host} received ${received_int} prefixes, expected at least ${min_prefixes}
            ${found}=    Set Variable    ${True}
        END
    END
    IF    not ${found}
        Fail    BGP neighbor ${neighbor_ip} not found on ${host}
    END

Verify Route In Table
    [Documentation]    Verify a specific prefix exists in the routing table
    [Arguments]    ${host}    ${prefix}
    ${output}=    Execute Command On Device    ${host}    vtysh -c "show ip route ${prefix}"
    ${lines}=    Split To Lines    ${output}
    ${found}=    Set Variable    ${False}
    FOR    ${line}    IN    @{lines}
        IF    "${prefix}" in "${line}" and ("O" in "${line}" or "B" in "${line}" or "C" in "${line}" or "K" in "${line}" or "S" in "${line}")
            ${found}=    Set Variable    ${True}
        END
    END
    IF    not ${found}
        Fail    Route ${prefix} not found in routing table on ${host}
    END

Verify Ping Success
    [Documentation]    Verify that ping to a target succeeds
    [Arguments]    ${host}    ${target}
    ${output}=    Execute Command On Device    ${host}    ping -c 3 -W 2 ${target}
    ${lines}=    Split To Lines    ${output}
    ${success}=    Set Variable    ${False}
    FOR    ${line}    IN    @{lines}
        IF    "0 received" not in "${line}" and "100% packet loss" not in "${line}"
            ${success}=    Set Variable    ${True}
        END
    END
    IF    not ${success}
        Fail    Ping from ${host} to ${target} failed
    END

Verify SSH Listening Only On Management IP
    [Documentation]    Verify SSH is listening only on the specified management IP
    [Arguments]    ${host}    ${mgmt_ip}
    ${output}=    Execute Command On Device    ${host}    ss -tlnp | grep ':22'
    ${lines}=    Split To Lines    ${output}
    ${has_mgmt}=    Set Variable    ${False}
    ${has_wildcard}=    Set Variable    ${False}
    FOR    ${line}    IN    @{lines}
        IF    "${mgmt_ip}:22" in "${line}"
            ${has_mgmt}=    Set Variable    ${True}
        END
        IF    "0.0.0.0:22" in "${line}" or ":::22" in "${line}" or "*:22" in "${line}"
            ${has_wildcard}=    Set Variable    ${True}
        END
    END
    Should Be True    ${has_mgmt}    msg=SSH not listening on management IP ${mgmt_ip} on ${host}
    Should Not Be True    ${has_wildcard}    msg=SSH is listening on wildcard address on ${host}

*** Test Cases ***

# =====================================================
# 1. Routing Control Plane
# =====================================================

OSPF Adjacency R1 To FRR Core
    [Documentation]    vyos-r1 must maintain FULL OSPF adjacency with frr-core
    Wait For OSPF Neighbor Full    ${VYOS_R1_HOST}    ${FRR_ROUTER_ID}

OSPF Adjacency FRR Core To R1
    [Documentation]    frr-core must maintain FULL OSPF adjacency with vyos-r1
    Wait For OSPF Neighbor Full    ${FRR_CORE_HOST}    ${R1_ROUTER_ID}

eBGP Session FRR Core To
