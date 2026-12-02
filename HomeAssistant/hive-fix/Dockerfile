# Temporary official Hive-library backport; do not upgrade HA as part of this.
FROM ghcr.io/home-assistant/home-assistant:2026.7.2

COPY requirements.txt /tmp/hive-fix-requirements.txt
RUN uv pip install --system --no-cache --no-deps --require-hashes \
        -r /tmp/hive-fix-requirements.txt \
    && sed -i 's/pyhive-integration==1.0.9/pyhive-integration==1.0.10/' \
        /usr/src/homeassistant/homeassistant/components/hive/manifest.json \
    && python -c 'import json; from importlib.metadata import version; assert version("pyhive-integration") == "1.0.10"; assert "pyhive-integration==1.0.10" in json.load(open("/usr/src/homeassistant/homeassistant/components/hive/manifest.json"))["requirements"]'
