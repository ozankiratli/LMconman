# The machines tests/install/test_install.sh installs LMconman on: Debian with
# systemd running, first with nothing LMconman needs, then with all of it, then
# with Apache too.

FROM debian:13 AS bare
ENV LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends systemd systemd-sysv dbus python3 \
    && systemctl mask getty.target console-getty.service systemd-logind.service
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]

FROM bare AS ready
RUN apt-get install -y --no-install-recommends postgresql python3-venv gpgv ca-certificates sudo

FROM ready AS proxied
RUN apt-get install -y --no-install-recommends apache2 openssl
