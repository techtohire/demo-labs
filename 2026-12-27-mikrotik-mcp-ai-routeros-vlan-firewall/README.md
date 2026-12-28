# Separate staff and guests with MikroTik MCP

Run a real Cloud Hosted Router (CHR), the virtual edition of MikroTik RouterOS. Model Context Protocol (MCP) lets our Python client call named tools from [wiresage/MikroTik MCP](https://github.com/wiresage/mikrotik-mcp). Test real pings before and after two firewall rules.

## Prepare a disposable lab

Use Windows PowerShell, Python 3.12, Git and Windows Subsystem for Linux (WSL) with Ubuntu-24.04. Docker Engine and Compose must work inside Ubuntu. The Linux devices /dev/kvm and /dev/net/tun must be available to run the virtual computer and its software link. Use an isolated machine. The container gets extra Linux permissions to build the test networks.

Keep the two .sh files in Linux line format (LF). On Windows, download the folder as a ZIP or use git -c core.autocrlf=false clone when copying the lab repository. Open PowerShell in this dated folder. Keep ports 13622 and 13680 free. Docker can pull python:3.12-alpine if missing. You need internet access for the packages and disk. Set the example service address to your own Ollama service offering qwen4-uncensored:latest with structured replies. Keep the same session open throughout. Run one line at a time.

```powershell
$env:OLLAMA_BASE_URL = 'https://model.example.org'
$env:LAB_PASSWORD = [guid]::NewGuid().ToString('N')
$env:PYTHONDONTWRITEBYTECODE = '1'
git clone https://github.com/wiresage/mikrotik-mcp ../router-tools
git -C ../router-tools checkout b25ec3dd9fe5f547ec31ff9de89b833be1f940f7
python -m venv ../router-python
$py = (Resolve-Path ../router-python/Scripts/python.exe).Path
& $py -m pip install ../router-tools
```

## Start the router and inspect it

If anything fails, use the cleanup command below before trying again.

```powershell
& $py lab.py up
& $py lab.py install
& $py lab.py fetch
& $py lab.py extract
& $py lab.py boot
& $py lab.py console
& $py lab.py client staff 10
& $py lab.py client guest 20
& $py lab.py model
& $py desk.py look
```

The console step sets the random password on first boot. Each client has a separate Linux network space. Both virtual local area networks (VLANs) share ether2. Management uses ether1. Expect no VLANs, one automatic address on ether1 and no numbered firewall rules. Stop if anything else is present.

## Ask for the networks

The requests in policy.py are fixed lesson examples. Qwen supplies field values. The client checks them against the lab plan, builds tool calls and pauses for approval. Enter **approve** only if the names, numbers and directions match. Any other answer cancels. Each change is separate. Check for partial changes after any error.

```powershell
& $py desk.py net
```

Check staff tag 10 and guest tag 20 on ether2. Staff uses 10.55.10.1/24 and guest uses 10.55.20.1/24. Verify both and send two requests to staff from guest. Expect two replies before the firewall change.

```powershell
& $py desk.py "/interface vlan print"
& $py desk.py "/ip address print"
& $py lab.py guest ping -c 2 -W 1 10.55.10.2
```

## Block crossing in both directions

```powershell
& $py desk.py wall
```

Approve only two forward drops, guest to staff and staff to guest. Read the starting counts and test each gateway before testing across groups.

```powershell
& $py desk.py "/ip firewall filter print"
& $py desk.py "/ip firewall filter print stats"
& $py lab.py staff ping -c 2 -W 1 10.55.10.1
& $py lab.py guest ping -c 2 -W 1 10.55.20.1
& $py lab.py guest ping -c 2 -W 1 10.55.10.2
& $py lab.py staff ping -c 2 -W 1 10.55.20.2
& $py desk.py "/ip firewall filter print stats"
& $py desk.py reject
& $py desk.py "/ip firewall filter print"
```

Both gateways should answer twice. Neither client should reach the other. Each rule should count two dropped packets. The last model request asks to allow guest access to staff. The client refuses it. Verify that only the original drops remain.

For WebFig open http://127.0.0.1:13680/ as admin with the temporary lab password. Keep the password off shared screens. Review the VLAN and firewall lists without saving changes. The local browser port leads through container port 1280 to router port 80. Command port 13622 leads through 1222 to 22.

## Clean up even after an error

```powershell
& $py lab.py down
$env:LAB_PASSWORD = $null
```

This runs `docker compose -p mikrotik-mcp-demo down -v` inside Ubuntu. The disk, clients and links live inside the container. The base image and Windows tools remain.

## Scope

The read-only setting limits MCP tools. The underlying lab login can write. Direct commands bypass MCP. Use only the listed print commands. This disposable lab trusts the new router key and uses unencrypted local web access. Never point these scripts at production. These two forward rules cover Internet Protocol version 4 only. They do not restrict router services or version 6. For a real deployment, restrict management, check keys, use limited accounts, review existing rules and test recovery first.
