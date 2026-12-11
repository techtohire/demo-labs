.PHONY: up down test clean status

up:
	docker compose up -d --build

down:
	docker compose down

test:
	./tests/run-tests.sh

clean:
	docker compose down -v --remove-orphans

status:
	@echo "=== Containers ==="
	@docker compose ps
	@echo ""
	@echo "=== VIP Ownership (10.88.10.100) ==="
	@for node in lb1 lb2; do \
		if docker compose ps --status running --services 2>/dev/null | grep -qx "$$node"; then \
			if docker compose exec -T "$$node" ip -4 addr show | grep -q "10.88.10.100/"; then \
				echo "$$node: HOLDS VIP 10.88.10.100"; \
			else \
				echo "$$node: standby (no VIP)"; \
			fi; \
		else \
			echo "$$node: NOT RUNNING"; \
		fi; \
	done
	@echo ""
	@echo "=== HAProxy Backend Status ==="
	@for node in lb1 lb2; do \
		echo "--- $$node ---"; \
		if docker compose ps --status running --services 2>/dev/null | grep -qx "$$node"; then \
			docker compose exec -T "$$node" sh -c 'echo "show stat" | socat stdio /var/run/haproxy.sock' \
				| awk -F',' '$$1 == "web_backends" && ($$2 == "web1" || $$2 == "web2" || $$2 == "BACKEND") { printf "  %-8s status=%-6s check=%s\n", $$2, $$18, $$37 }'; \
		else \
			echo "  (not running)"; \
		fi; \
	done
