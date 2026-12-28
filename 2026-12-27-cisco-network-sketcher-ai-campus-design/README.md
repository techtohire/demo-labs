# From plain English to a campus design

A campus is a group of nearby buildings or rooms that share a network. This small wired example joins two routers through one switch. A router can move traffic between networks. A switch connects devices on a local network. Here the routers share a network, so the test checks the path through the switch. It does not test routing between networks.

[Cisco Network Sketcher](https://github.com/cisco-open/network-sketcher) is the free, open-source design tool. Model Context Protocol (MCP) gives our Python client a standard way to use that tool. The separate Qwen artificial intelligence model proposes the names, connections and addresses. The client checks its choices and translates them into a small set of permitted design changes. The model never gets a device console.

## Prepare a working copy

Copy these Python files to a new folder. Open Windows PowerShell there. Run each line separately and check the result before continuing. Use Python 3.12 and Git, the tool that downloads a copy of the source.

1. Check Python with `python --version`.
2. Check Git with `git --version`.
3. Download Cisco's code with `git clone https://github.com/cisco-open/network-sketcher cisco`.
4. Select the tested revision with `git -C cisco checkout aeabe5534d1ab3d6f88142ae106a5f87d65e6e9d`.
5. Make a private package folder with `python -m venv env`.
6. Put its Python first for this window with `$env:Path="$PWD\env\Scripts;$env:Path"`.
7. Install the packages with `python -m pip install "mcp==1.30.0" -r cisco/network-sketcher_local_mcp/requirements_mcp.txt`. This version of Cisco's server needs a name that changed in MCP 2.
8. Check the package requirements with `python -m pip check`. A clean result checks package versions. The next section also tests startup.

## Ask for a plan

Set the model service address for this window. Replace the example with your own trusted OpenAI-compatible service that offers qwen4-uncensored:latest and supports tool calls.

`$env:OPENAI_API_BASE="https://model.example.org/v1"`

Supply MODEL_KEY through your own environment if needed. Keep it out of files and recordings. Only use invented lab data. Network Sketcher runs as a child program on this computer. The client talks to it through ordinary input and output. No web server is needed.

1. Run `python campus.py new` to create a blank design under design. Use a new folder for a new run. You can set DESIGN_DIR before starting.
2. Run `python campus.py plan` to send the request and review the model's proposed connections. Left and right name the two routers. The drawing places them above and below the switch. The slash in 0/0 separates two parts of a port name. A port is a cable socket.
3. Check design/plan.json before continuing. Each router needs a different Internet Protocol (IP) address. The /24 ending means the first 24 bits identify the network. The last number identifies a device here. One-letter names caused a sorting error in this Cisco revision. Choose longer names.

## Create the design

Each command opens the saved design again. Stop on an error and read design/server.log locally. It can contain private paths. Do not publish it.

1. `python campus.py site` creates one area called Campus.
2. `python campus.py devices` puts the switch between the routers.
3. `python campus.py links` adds both cables. GigabitEthernet is the port type. Each switch port must appear just once.
4. `python campus.py group` puts both switch ports in virtual local area network (VLAN) 10. A VLAN keeps a group of devices together on a switch.
5. `python campus.py addresses` adds the router addresses.
6. `python campus.py views` builds two local browser files. Open the combined diagram and the device table. Layer 1 shows cables. Layer 2 shows which ports share a group. Layer 3 shows the network and router addresses.
7. `python campus.py excel` exports the master workbook.
8. `python device.py` uses Cisco's separate export command for the device workbook. Open [DEVICE]Campus.xlsx in Excel. Look at the first three sheets in order.
9. `python check.py` compares the model proposal with the exported cable pairs, group and addresses. Run views again after edits so the check reads a fresh export.
10. `python configs.py` writes three command lists for review. It sends nothing to equipment.

## Check a separate practice lab

The example folder contains command lists from one actual model proposal. They are proposed settings. A file comparison alone cannot show that traffic passes.

Use an isolated Graphical Network Simulator 3 (GNS3) version 2 project named network-sketcher- followed by a unique suffix. Use licensed Cisco Internetwork Operating System virtual router (IOSv) and layer 2 switch (IOSvL2) templates. Keep the existing acceleration settings. No public connection is needed. Use the names and ports in your own plan. These are the example connections.

| Router | Router port | Switch | Switch port |
| --- | --- | --- | --- |
| Alpha | 0/0 | Switch | 0/0 |
| Bravo | 0/0 | Switch | 0/1 |

With the project open on the local server, run `python compare.py YOUR-PROJECT-ID`. Replace the last part with the project's unique identifier. This read-only check expects the first two adapters to map to 0/0 and 0/1. It checks wiring only.

Use the local text console for each device. Enter one line at a time. Start with switch.txt, then left.txt and right.txt. Save the final checks until all three are ready.

- **enable** gives access to setup commands. **configure terminal** opens the settings. **hostname** gives the device its name.
- **vlan 10** creates the group. **exit** moves back one level.
- **interface** selects one socket. **switchport mode access** makes it serve one group. **switchport access vlan 10** selects that group.
- **ip address** sets the router address and the mask. The mask shows which part identifies the network.
- **no shutdown** turns the selected port on. **end** leaves setup.
- **show vlan brief** should list both switch ports together. **show ip interface brief** should show both status columns up on the connected router port.
- **show cdp neighbors** uses Cisco Discovery Protocol to list devices directly attached to each port. Wait for the names to appear. Check each local and remote port against the table.
- **ping** asks the other router to reply. If the first request times out, allow time for the switch to start forwarding and try again. If replies still fail, check the cable ends, port state, group, addresses and masks in that order.

Never use the example settings directly on a working network. Check address ownership, available ports, backup paths, change approval, a backup of current settings and a way to undo the change. Agree on a test and a time to stop. Remove your practice project when finished.
