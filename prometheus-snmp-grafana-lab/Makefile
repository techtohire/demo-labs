.PHONY: up down test clean

up:
	docker compose up -d --build

down:
	docker compose down

test:
	./tests/run-tests.sh

clean:
	docker compose down -v --remove-orphans
