COMPOSE ?= docker compose

.PHONY: up down test clean status

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

clean:
	$(COMPOSE) down --remove-orphans --volumes

status:
	$(COMPOSE) ps
	@for r in r1 r2 r3 r4; do \
		echo "=== $$r OSPFv3 neighbors ==="; \
		$(COMPOSE) exec -T $$r vtysh -c "show ipv6 ospf6 neighbor" || true; \
	done

test:
	./tests/run-tests.sh
