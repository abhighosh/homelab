# Keep this correction tied to the reviewed upstream server image.
FROM ghcr.io/koush/scrypted:latest@sha256:e78b4fcecdd6c61acaaf22b50ccef303c738da58cc0be57afdb116521df52296
COPY patch_cluster_loopback.py /opt/scrypted-local/patch_cluster_loopback.py
RUN python3 /opt/scrypted-local/patch_cluster_loopback.py /server/node_modules/@scrypted/server/python/cluster_setup.py
