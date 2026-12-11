.PHONY: up down test clean status

ROUTERS := rr1 c1 c2 c3

up:
	docker compose up -d --build

down:
	docker compose down

clean:
	docker compose down --volumes --remove-orphans

test:
	./tests/run-tests.sh

status:
	@echo "=== Container Status ==="
	@docker compose ps
	@for r in $(ROUTERS); do \
		echo ""; \
		echo "=== bird-$$r: birdc show protocols ==="; \
		docker exec bird-$$r birdc show protocols; \
	done
