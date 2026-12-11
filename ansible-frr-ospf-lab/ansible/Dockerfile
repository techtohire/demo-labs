# Official Docker CLI image provides the static docker binary compatible with Docker Engine 29.x
FROM docker:29-cli AS docker-cli

# Official Python image as the base for the Ansible control runner
FROM python:3.12-slim

COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker

RUN pip install --no-cache-dir ansible-core \
    && ansible-galaxy collection install community.docker

WORKDIR /work/ansible
CMD ["ansible-playbook", "--version"]
