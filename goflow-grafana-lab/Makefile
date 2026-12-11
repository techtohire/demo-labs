.PHONY: up down test clean status traffic

MODE ?= primary

up:
	docker compose up -d --build

down:
	docker compose down

clean:
	docker compose down -v --remove-orphans

status:
	docker compose ps

traffic:
	./traffic/generate-traffic.sh $(MODE)

test:
	./tests/run-tests.sh
