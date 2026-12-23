FROM ghcr.io/music-assistant/server:2.11.1

# BBC service IDs and Spotify/Soloist track transitions are fixed upstream.
# Retain the reviewed radio-history snapshot and bounded resolution deadline.
COPY patches/radio_stop_history.py /tmp/radio_stop_history.py
COPY patches/play_request_timeout.py /tmp/play_request_timeout.py
RUN /app/venv/bin/python /tmp/radio_stop_history.py && \
    /app/venv/bin/python /tmp/play_request_timeout.py && \
    rm /tmp/radio_stop_history.py /tmp/play_request_timeout.py
