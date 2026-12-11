SHELL := /usr/bin/env bash
.PHONY: up down test clean status

up:
	docker compose build red-host
	docker compose up -d
	@echo "Waiting for vrf-router VRFs and FRR daemons to become ready..."
	@for i in $$(seq 1 30); do \
		if docker compose exec -T vrf-router sh -c '\
			ip link show dev vrf-red >/dev/null 2>&1 && \
			ip link show dev vrf-blue >/dev/null 2>&1 && \
			ip link show dev eth-red >/dev/null 2>&1 && \
			ip link show dev eth-red-svc >/dev/null 2>&1 && \
			ip link show dev eth-blue >/dev/null 2>&1 && \
			ip link show dev eth-blue-svc >/dev/null 2>&1 && \
			vtysh -c "show daemons" 2>/dev/null | grep -qw zebra && \
			vtysh -c "show daemons" 2>/dev/null | grep -qw staticd && \
			vtysh -c "show ip route vrf vrf-blue" 2>/dev/null | grep -q "S>\* 203\.0\.113\.0/24"' && \
		docker compose exec -T red-host ip -4 addr show dev eth0 2>/dev/null | grep -q "198\.51\.100\.10/24" && \
		docker compose exec -T red-svc ip -4 addr show dev eth0 2>/dev/null | grep -q "203\.0\.113\.10/24" && \
		docker compose exec -T blue-host ip -4 addr show dev eth0 2>/dev/null | grep -q "198\.51\.100\.20/24" && \
		docker compose exec -T blue-svc ip -4 addr show dev eth0 2>/dev/null | grep -q "192\.0\.2\.20/24"; then \
			echo "vrf-router is ready."; \
			exit 0; \
		fi; \
		sleep 1; \
	done; \
	echo "ERROR: vrf-router did not become ready within 30s" >&2; \
	docker compose logs vrf-router >&2; \
	exit 1

down:
	docker compose down

clean:
	docker compose down --volumes --remove-orphans

test:
	./tests/run-tests.sh

status:
	@echo "=== Containers ==="
	docker compose ps
	@echo ""
	@echo "=== VRF Devices on vrf-router ==="
	docker compose exec -T vrf-router ip -d link show type vrf
	@echo ""
	@echo "=== VRF Slave Interfaces on vrf-router ==="
	docker compose exec -T vrf-router ip -br addr show
	@echo ""
	@echo "=== Policy Rules on vrf-router ==="
	docker compose exec -T vrf-router ip rule show
	@echo ""
	@echo "=== FRR Route Table: vrf-red ==="
	docker compose exec -T vrf-router vtysh -c "show ip route vrf vrf-red"
	@echo ""
	@echo "=== FRR Route Table: vrf-blue ==="
	docker compose exec -T vrf-router vtysh -c "show ip route vrf vrf-blue"
