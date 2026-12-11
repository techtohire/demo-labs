.PHONY: up down test clean status

COMPOSE := docker compose -p powerdns-lab -f docker-compose.yml

up:
	./scripts/provision.sh

down:
	$(COMPOSE) down

test:
	./tests/run-tests.sh

clean:
	$(COMPOSE) down -v --remove-orphans
	rm -rf data generated

status:
	$(COMPOSE) ps
