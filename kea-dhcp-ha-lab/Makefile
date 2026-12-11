.PHONY: up down test clean status

COMPOSE := docker compose

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down --remove-orphans

test:
	./tests/run-tests.sh

clean:
	$(COMPOSE) down -v --remove-orphans
	rm -rf logs leases data runtime tmp *.leases *.leases.* *.csv *.csv.* *.log *.pid *.sock *.tmp

status:
	@echo "=== Compose Services ==="
	@$(COMPOSE) ps
	@echo ""
	@echo "=== Kea HA Status ==="
	@for target in "kea-primary:172.28.10.11" "kea-standby:172.28.10.12"; do \
		name=$${target%%:*}; \
		ip=$${target##*:}; \
		echo "--- $$name ($$ip:8000) ---"; \
		if resp=$$($(COMPOSE) exec -T lab-ctl curl -sf --max-time 3 -X POST \
			-H "Content-Type: application/json" \
			-d '{"command":"status-get"}' \
			"http://$$ip:8000/" 2>/dev/null); then \
			echo "$$resp" | $(COMPOSE) exec -T lab-ctl jq '.[0].arguments."high-availability" // .'; \
		else \
			echo "UNREACHABLE (container stopped or API unavailable)"; \
		fi; \
	done
