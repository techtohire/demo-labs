.PHONY: up down test clean status

COMPOSE := docker compose
ROUTERS := r1 r2 r3 r4

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

clean:
	$(COMPOSE) down --remove-orphans --volumes

status:
	$(COMPOSE) ps
	@for r in $(ROUTERS); do \
		echo "=== $$r interfaces ==="; \
		docker exec $$r ip -o -4 addr show; \
		echo "=== $$r IS-IS neighbors ==="; \
		docker exec $$r vtysh -c "show isis neighbor"; \
		echo "=== $$r IS-IS routes ==="; \
		docker exec $$r vtysh -c "show ip route isis"; \
	done

test:
	./tests/run-tests.sh
