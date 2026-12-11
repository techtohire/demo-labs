.PHONY: up down test clean status

SIGNED_ZONE := generated/zones/db.lab.example.signed

up:
	@if [ ! -f "$(SIGNED_ZONE)" ]; then \
		./scripts/setup.sh; \
	fi
	docker compose up -d
	@echo "==> Waiting for auth and resolver to answer DNS queries..."
	@for i in $$(seq 1 30); do \
		if docker compose exec -T auth dig @127.0.0.1 +time=1 +tries=1 +short lab.example SOA 2>/dev/null | grep -q "ns1.lab.example." && \
		   docker compose exec -T resolver dig @127.0.0.1 +time=1 +tries=1 +short lab.example SOA 2>/dev/null | grep -q "ns1.lab.example."; then \
			echo "==> Lab is up and answering queries."; \
			exit 0; \
		fi; \
		sleep 0.5; \
	done; \
	echo "ERROR: Timed out waiting for auth and resolver to answer queries." >&2; \
	docker compose logs --tail=50 >&2; \
	exit 1

down:
	docker compose down

test:
	./tests/run-tests.sh

clean:
	docker compose down -v --remove-orphans
	rm -rf generated

status:
	docker compose ps
