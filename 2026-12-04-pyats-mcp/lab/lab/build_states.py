import importlib.util
spec=importlib.util.spec_from_file_location("mm","make_mock.py"); mm=importlib.util.module_from_spec(spec); spec.loader.exec_module(mm)
HOST="edge-rtr1"

SUMMARY_HEAD = """For address family: IPv4 Unicast
BGP router identifier 192.0.2.1, local AS number 65001
BGP table version is 12, main routing table version 12
6 network entries using 1488 bytes of memory
6 path entries using 816 bytes of memory
3/3 BGP path/bestpath attribute entries using 888 bytes of memory
2 BGP AS-PATH entries using 48 bytes of memory
0 BGP route-map cache entries using 0 bytes of memory
0 BGP filter-list cache entries using 0 bytes of memory
BGP using 3240 total bytes of memory
BGP activity 6/0 prefixes, 6/0 paths, scan interval 60 secs

Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd
"""
LINE_UP   = "203.0.113.2     4        65002      52      55       12    0    0 00:42:11        3\n"
LINE_IDLE = "203.0.113.2     4        65002      70      75       12    0    0 00:01:12 Idle\n"
LINE_B    = "198.51.100.2    4        65003      60      61       12    0    0 00:40:02        2\n"

SUMMARY_PRE  = SUMMARY_HEAD + LINE_UP   + LINE_B
SUMMARY_POST = SUMMARY_HEAD + LINE_IDLE + LINE_B

NBR_PRE  = open("nbr_pre.txt").read()
NBR_POST = open("nbr_post.txt").read()

def cmds_for(summary, nbr):
    return {
      "show bgp all summary": summary,
      "show bgp all": "",
      "show bgp all detail": "",
      "show bgp all neighbors": nbr,
      "show ip bgp all dampening parameters": "",
      "show ip bgp template peer-policy": "",
      "show ip bgp template peer-session": "",
      "show vrf detail | inc \\(VRF": "",
    }

mm.build(HOST, cmds_for(SUMMARY_PRE,  NBR_PRE ), "mock_pre/%s.yaml"%HOST)
mm.build(HOST, cmds_for(SUMMARY_POST, NBR_POST), "mock_post/%s.yaml"%HOST)
print("rebuilt pre/post with summary+neighbors")
