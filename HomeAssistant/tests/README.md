# Home Assistant regression checks

From the repository root:

```sh
python3 -m unittest discover -s HomeAssistant/tests -p 'test_*.py'
```

Use Python with PyYAML and Pillow installed. The snapshot tests use temporary
files, mocked HTTP/WebSocket responses and background image-processing threads.
Some restricted execution environments stall during Python's thread-executor
shutdown even after a test passes; rerun with normal local execution permissions
and a time limit rather than treating a stalled run as a pass.

`dashboard_yaml.load_dashboard` resolves relative `!include` files using a
SafeLoader. Layout tests should use it when inspecting shared styles, rather
than silently ignoring includes or modifying PyYAML's global loader.

Two Hive library checks require the actual Home Assistant Python dependencies.
They explicitly skip on hosts without `apyhiveapi`. Run them in the installed
Home Assistant container as well:

```sh
docker exec -i homeassistant python - < HomeAssistant/tests/test_hive_login_backport.py
```

These Hive checks mock the login response and never send account credentials.

The music generator defaults to all seven currently enrolled Shows. Use
`build_echo_owner_music.py --count N` when changing fleet size. The generated-file
test compares the full result with the committed YAML; do not replace that
check with a partial comparison to hide configuration drift.
