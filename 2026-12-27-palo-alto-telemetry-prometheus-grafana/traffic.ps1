param([Parameter(Mandatory)][ValidateSet('Check','TCP','Reverse','UDP','Ping','Download')][string]$Test,
      [int]$Seconds=60)
$ErrorActionPreference = 'Stop'
$server = '10.74.30.10'
$routes = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -PolicyStore ActiveStore)
$routes | Format-Table InterfaceAlias,NextHop,RouteMetric
if ($routes.Count -ne 1 -or $routes[0].NextHop -ne '10.74.10.1') { throw 'Check the trust gateway' }
if (Get-NetRoute -DestinationPrefix '::/0' -ErrorAction SilentlyContinue) { throw 'Unexpected IPv6 default route' }
if (@(Get-NetAdapter | Where-Object Status -eq Up).Count -ne 1) { throw 'Use only one connected NIC' }
switch ($Test) {
    Check {
        Resolve-DnsName example.org -Type A
        ping.exe -n 4 $server
        if ($LASTEXITCODE) { throw 'Server unreachable' }
        curl.exe -4 -fsSI --max-time 20 https://example.org/
    }
    TCP { iperf3.exe -c $server -t $Seconds -i 5 }
    Reverse { iperf3.exe -c $server -R -t $Seconds -i 5 }
    UDP { iperf3.exe -c $server -u -b 5M -l 1000 -t $Seconds -i 5 }
    Ping { ping.exe -n $Seconds -l 1200 $server }
    Download {
        curl.exe -4 -fsSL --max-time 60 -o NUL -w "Public download %{size_download} bytes\n" https://www.rfc-editor.org/rfc/rfc9110.txt
        if ($LASTEXITCODE) { throw 'Public transfer failed' }
        $end = (Get-Date).AddSeconds($Seconds)
        do {
            curl.exe -fsS --max-time 20 --limit-rate 1M -o NUL -w "HTTP %{http_code}  %{size_download} bytes\n" "http://$server/sample.bin"
            if ($LASTEXITCODE) { throw 'Server transfer failed' }
        } while ((Get-Date) -lt $end)
    }
}
if ($LASTEXITCODE) { throw "Test failed with exit code $LASTEXITCODE" }
