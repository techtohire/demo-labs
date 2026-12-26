// Enterprise SASE Edge Traffic Steering PAC File (Fallback when Tunnel Client is unavailable)
// Steers web traffic to the nearest Anycast SASE PoP while keeping RFC 1918 & real-time VoIP direct.
function FindProxyForURL(url, host) {
  // 1. Bypass plain hostnames and internal RFC 1918 / link-local destinations
  if (isPlainHostName(host) ||
      shExpMatch(host, "*.corp.internal") ||
      isInNet(host, "10.0.0.0", "255.0.0.0") ||
      isInNet(host, "172.16.0.0", "255.240.0.0") ||
      isInNet(host, "192.168.0.0", "255.255.0.0") ||
      isInNet(host, "127.0.0.0", "255.0.0.0")) {
    return "DIRECT";
  }

  // 2. Bypass latency-sensitive real-time UDP/media & SASE IdP bootstrap endpoints
  if (dnsDomainIs(host, ".zoom.us") ||
      dnsDomainIs(host, ".teams.microsoft.com") ||
      dnsDomainIs(host, ".okta.com") ||
      host === "sase-enroll.corp.internal") {
    return "DIRECT";
  }

  // 3. Steer all remaining HTTP/HTTPS traffic to nearest Anycast SASE SWG PoP (Fail-Open Backup)
  return "PROXY swg-anycast.sase.example.net:8080; DIRECT";
}
