.PHONY: up down test clean status

COMPOSE := docker compose

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

test:
	./tests/run-tests.sh

clean:
	$(COMPOSE) down -v --remove-orphans
	rm -f *.tmp *.log *.csv *.leases

status:
	@echo "=== Containers ==="
	@$(COMPOSE) ps
	@echo ""
	@echo "=== kea-pd-server (eth0) ==="
	@docker exec kea-pd-server ip -6 addr show dev eth0 2>/dev/null || echo "(not running)"
	@echo ""
	@echo "=== kea-pd-client1 (eth0 / lan0) ==="
	@docker exec kea-pd-client1 sh -c 'ip -6 addr show dev eth0; ip -6 addr show dev lan0' 2>/dev/null || echo "(not running)"
	@echo ""
	@echo "=== kea-pd-client2 (eth0 / lan0) ==="
	@docker exec kea-pd-client2 sh -c 'ip -6 addr show dev eth0; ip -6 addr show dev lan0' 2>/dev/null || echo "(not running)"
	@echo ""
	@echo "=== Kea IPv6 Leases (/var/lib/kea/kea-leases6.csv) ==="
	@docker exec kea-pd-server cat /var/lib/kea/kea-leases6.csv 2>/dev/null || echo "(unavailable)"
