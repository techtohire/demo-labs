.PHONY: up down test clean status evidence

up:
	docker compose up -d
	./scripts/setup-fabric.sh

down:
	./scripts/teardown-fabric.sh

test:
	./tests/run-tests.sh

clean: down
	rm -rf tests/output evidence

status:
	docker compose ps
	@echo ""
	@echo "=== evpn-leaf1: BGP L2VPN EVPN Summary ==="
	docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn summary"
	@echo ""
	@echo "=== evpn-leaf2: BGP L2VPN EVPN Summary ==="
	docker exec evpn-leaf2 vtysh -c "show bgp l2vpn evpn summary"

evidence:
	@echo "=== evpn-leaf1: show bgp l2vpn evpn summary ==="
	docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn summary"
	@echo ""
	@echo "=== evpn-leaf2: show bgp l2vpn evpn summary ==="
	docker exec evpn-leaf2 vtysh -c "show bgp l2vpn evpn summary"
	@echo ""
	@echo "=== evpn-leaf1: show evpn vni ==="
	docker exec evpn-leaf1 vtysh -c "show evpn vni"
	@echo ""
	@echo "=== evpn-leaf2: show evpn vni ==="
	docker exec evpn-leaf2 vtysh -c "show evpn vni"
	@echo ""
	@echo "=== evpn-leaf1: show bgp l2vpn evpn route ==="
	docker exec evpn-leaf1 vtysh -c "show bgp l2vpn evpn route"
	@echo ""
	@echo "=== evpn-leaf2: show bgp l2vpn evpn route ==="
	docker exec evpn-leaf2 vtysh -c "show bgp l2vpn evpn route"
	@echo ""
	@echo "=== evpn-leaf1: bridge fdb show dev vxlan10010 ==="
	docker exec evpn-leaf1 bridge fdb show dev vxlan10010
	@echo ""
	@echo "=== evpn-leaf2: bridge fdb show dev vxlan10010 ==="
	docker exec evpn-leaf2 bridge fdb show dev vxlan10010
	@echo ""
	@echo "=== evpn-leaf1: ip -s link show vxlan10010 ==="
	docker exec evpn-leaf1 ip -s link show vxlan10010
	@echo ""
	@echo "=== evpn-leaf2: ip -s link show vxlan10010 ==="
	docker exec evpn-leaf2 ip -s link show vxlan10010
