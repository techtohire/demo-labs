.PHONY: certs up down test clean status

COMPOSE := docker compose
RADIUS_CONTAINER := eap-tls-freeradius
NETWORK_NAME := freeradius-eap-tls-lab-net

certs:
	@./scripts/setup-ca.sh

up:
	@if [ ! -f certs/server/server.crt ] || [ ! -f certs/ca-store/ca.crl ]; then \
		./scripts/setup-ca.sh; \
	fi
	@$(COMPOSE) up -d --build
	@echo "==> Waiting for FreeRADIUS ($(RADIUS_CONTAINER)) to become ready..."
	@ready=0; \
	for i in $$(seq 1 30); do \
		if docker logs $(RADIUS_CONTAINER) 2>&1 | grep >/dev/null "Ready to process requests"; then \
			ready=1; \
			break; \
		fi; \
		sleep 0.5; \
	done; \
	if [ "$$ready" -ne 1 ]; then \
		echo "ERROR: FreeRADIUS did not report 'Ready to process requests' in time." >&2; \
		docker logs $(RADIUS_CONTAINER) 2>&1 | tail -n 40 >&2; \
		exit 1; \
	fi
	@echo "==> FreeRADIUS is ready."

down:
	@$(COMPOSE) down --remove-orphans

test:
	@./tests/run-tests.sh

clean:
	@$(COMPOSE) down -v --remove-orphans
	@rm -rf certs
	@echo "==> Cleaned containers, network, volumes, and generated certs/."

status:
	@$(COMPOSE) ps
	@echo ""
	@if docker network inspect $(NETWORK_NAME) >/dev/null 2>&1; then \
		docker network inspect $(NETWORK_NAME) --format 'Network: {{.Name}} | Driver: {{.Driver}} | Subnet: {{range .IPAM.Config}}{{.Subnet}}{{end}}'; \
		docker network inspect $(NETWORK_NAME) --format '{{range .Containers}}  - {{.Name}}: {{.IPv4Address}}{{"\n"}}{{end}}'; \
	else \
		echo "Network $(NETWORK_NAME) is not active."; \
	fi
