// SPDX-License-Identifier: GPL-2.0
// Production-Pattern Linux eBPF XDP Line-Rate DDoS Filter (Driver Native Mode)
// Drops blocklisted IPv4 sources and UDP/123 NTP amplification BEFORE sk_buff allocation!
#include <linux/bpf.h>
#include <linux/if_ether.h>
#include <linux/ip.h>
#include <linux/udp.h>
#include <linux/in.h>
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_endian.h>

// O(1) Hash Map populated from userspace via bpftool or Go/Python control plane
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 100000);
    __type(key, __u32);   // IPv4 source address (network byte order)
    __type(value, __u64); // Drop hit counter or policy flag
} blocked_ipv4_map SEC(".maps");

// Lock-free Per-CPU statistics array (zero atomic cache-line contention at 14.88 Mpps!)
struct {
    __uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
    __uint(max_entries, 5); // Indexed by XDP action (ABORTED=0, DROP=1, PASS=2, TX=3, REDIRECT=4)
    __type(key, __u32);
    __type(value, __u64);
} xdp_stats_map SEC(".maps");

static __always_inline void record_stat(__u32 action) {
    __u64 *cnt = bpf_map_lookup_elem(&xdp_stats_map, &action);
    if (cnt) {
        *cnt += 1;
    }
}

SEC("xdp")
int xdp_ddos_filter(struct xdp_md *ctx) {
    void *data     = (void *)(long)ctx->data;
    void *data_end = (void *)(long)ctx->data_end;

    // 1. Mandatory eBPF Verifier Bounds Check for Ethernet Header
    struct ethhdr *eth = data;
    if ((void *)(eth + 1) > data_end) {
        record_stat(XDP_PASS);
        return XDP_PASS;
    }

    // Pass non-IPv4 frames (ARP, IPv6, LLDP) straight to normal Linux stack
    if (eth->h_proto != bpf_htons(ETH_P_IP)) {
        record_stat(XDP_PASS);
        return XDP_PASS;
    }

    // 2. Mandatory eBPF Verifier Bounds Check for IPv4 Header
    struct iphdr *ip = (void *)(eth + 1);
    if ((void *)(ip + 1) > data_end) {
        record_stat(XDP_PASS);
        return XDP_PASS;
    }

    // Validate IPv4 header length (ihl * 4 >= 20 bytes)
    __u32 ip_hdr_len = ip->ihl * 4;
    if (ip_hdr_len < sizeof(*ip) || (void *)ip + ip_hdr_len > data_end) {
        record_stat(XDP_DROP);
        return XDP_DROP;
    }

    // 3. O(1) Source IP Blocklist Lookup -> Instant XDP_DROP before sk_buff!
    __u32 src_ip = ip->saddr;
    if (bpf_map_lookup_elem(&blocked_ipv4_map, &src_ip)) {
        record_stat(XDP_DROP);
        return XDP_DROP;
    }

    // 4. Drop Volumetric UDP/123 NTP Amplification Responses at Line Rate
    if (ip->protocol == IPPROTO_UDP) {
        struct udphdr *udp = (void *)ip + ip_hdr_len;
        if ((void *)(udp + 1) > data_end) {
            record_stat(XDP_PASS);
            return XDP_PASS;
        }
        if (udp->source == bpf_htons(123)) {
            record_stat(XDP_DROP);
            return XDP_DROP;
        }
    }

    // Legitimate traffic enters the standard Linux network stack (nftables / sockets)
    record_stat(XDP_PASS);
    return XDP_PASS;
}

char _license[] SEC("license") = "GPL";
