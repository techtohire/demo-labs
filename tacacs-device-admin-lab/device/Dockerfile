FROM ubuntu:24.04 AS pam-builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    curl \
    dpkg-dev \
    libpam0g-dev \
    libssl-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src
RUN curl -fsSL https://github.com/kravietz/pam_tacplus/releases/download/v1.7.0/pam_tacplus-1.7.0.tar.gz \
    | tar -xz \
    && cd pam_tacplus-1.7.0 \
    && MULTIARCH="$(dpkg-architecture -qDEB_HOST_MULTIARCH)" \
    && ./configure --prefix=/usr --libdir="/usr/lib/${MULTIARCH}" --disable-static \
    && make -j"$(nproc)" \
    && make install DESTDIR=/pam-out dist_man_MANS= man_MANS= \
    && ls -la "/pam-out/usr/lib/${MULTIARCH}/security/pam_tacplus.so"

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    iproute2 \
    iputils-ping \
    libpam0g \
    libssl3t64 \
    openssh-client \
    openssh-server \
    python3 \
    python3-pip \
    sshpass \
    sudo \
    && rm -rf /var/lib/apt/lists/*

COPY --from=pam-builder /pam-out/usr /usr
RUN ldconfig

RUN pip3 install --no-cache-dir --break-system-packages tacacs_plus

COPY tacacs-shell.py /usr/local/bin/tacacs-shell
COPY device-config.sh /usr/local/sbin/device-config
COPY entrypoint.sh /usr/local/bin/entrypoint.sh

RUN chmod 0755 /usr/local/bin/tacacs-shell /usr/local/sbin/device-config /usr/local/bin/entrypoint.sh \
    && chown root:root /usr/local/bin/tacacs-shell /usr/local/sbin/device-config /usr/local/bin/entrypoint.sh \
    && echo "/usr/local/bin/tacacs-shell" >> /etc/shells

# Create local NSS stub accounts with locked local passwords so authentication
# MUST be performed via pam_tacplus.so against tacacs-server.
RUN useradd -m -s /usr/local/bin/tacacs-shell netadmin \
    && useradd -m -s /usr/local/bin/tacacs-shell netro \
    && passwd -l netadmin \
    && passwd -l netro

# Allow netadmin to invoke the root-owned device-config helper via sudo.
# netro is never given sudo privilege AND is denied earlier at TACACS+ command authorization.
RUN printf '%s\n' \
    'netadmin ALL=(root) NOPASSWD: /usr/local/sbin/device-config' \
    > /etc/sudoers.d/tacacs-device \
    && chmod 0440 /etc/sudoers.d/tacacs-device \
    && visudo -cf /etc/sudoers.d/tacacs-device

# Initial root-owned device configuration file (0644: readable by all, writable only by root)
RUN mkdir -p /etc/device-lab /etc/tacacs-lab /run/sshd \
    && printf '%s\n' \
        '# Simulated Network Device Running Configuration' \
        'hostname edge-rtr-01.lab.internal' \
        'description Lab Edge Router' \
        'banner Authorized TACACS+ Administrative Access Only' \
        > /etc/device-lab/running-config.conf \
    && chown root:root /etc/device-lab/running-config.conf \
    && chmod 0644 /etc/device-lab/running-config.conf

# Configure SSHD for PAM-backed TACACS+ authentication
RUN rm -f /etc/ssh/sshd_config.d/*.conf \
    && printf '%s\n' \
        'UsePAM yes' \
        'PasswordAuthentication yes' \
        'KbdInteractiveAuthentication yes' \
        'PermitRootLogin no' \
        'UseDNS no' \
        > /etc/ssh/sshd_config.d/00-tacacs-lab.conf \
    && ssh-keygen -A \
    && sshd -t

EXPOSE 22/tcp

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
