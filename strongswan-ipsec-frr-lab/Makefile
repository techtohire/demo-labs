.PHONY: up down test clean

up:
	docker compose build gw-a site-a-host
	docker compose up -d

down:
	docker compose down -v --remove-orphans

test:
	./tests/run-tests.sh

clean:
	docker compose down -v --remove-orphans --rmi local
