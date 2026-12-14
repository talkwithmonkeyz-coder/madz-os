# Madz OS in the browser: QEMU runs the OS, noVNC streams its screen over the web.
FROM debian:trixie-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
      qemu-system-x86 qemu-utils seabios ovmf \
      novnc websockify \
      ca-certificates curl procps \
    && rm -rf /var/lib/apt/lists/*

COPY start.sh /usr/local/bin/start.sh
RUN chmod +x /usr/local/bin/start.sh

# Web port (noVNC). The OS disk + ISO live under /data (mount a volume there).
EXPOSE 8080
VOLUME ["/data"]
ENTRYPOINT ["/usr/local/bin/start.sh"]
