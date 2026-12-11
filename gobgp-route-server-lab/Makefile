.PHONY: up down test clean status

up:
	docker compose up -d

down:
	docker compose down --remove-orphans

clean:
	docker compose down -v --remove-orphans

status:
	docker compose ps
	@echo ""
	@echo "=== GoBGP Route Server Neighbors ==="
	@docker exec gobgp-rs gobgp neighbor || true
	@echo ""
	@echo "=== FRR Client1 BGP Summary ==="
	@docker exec frr-client1 vtysh -c "show bgp summary" || true
	@echo ""
	@echo "=== FRR Client2 BGP Summary ==="
	@docker exec frr-client2 vtysh -c "show bgp summary" || true

test:
	./tests/run-tests.sh
