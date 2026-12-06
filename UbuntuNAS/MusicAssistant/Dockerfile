FROM ghcr.io/music-assistant/server:2.10.15

# Temporary upstream BBC browse fix; remove once the base image includes it.
COPY patches/bbc_live_ids.py /tmp/bbc_live_ids.py
COPY patches/radio_stop_history.py /tmp/radio_stop_history.py
RUN /app/venv/bin/python /tmp/bbc_live_ids.py && \
    /app/venv/bin/python /tmp/radio_stop_history.py && \
    rm /tmp/bbc_live_ids.py /tmp/radio_stop_history.py
