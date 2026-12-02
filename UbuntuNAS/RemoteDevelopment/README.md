# Ubuntu desktop wake relay

The NAS is always on and shares the desktop's Ethernet broadcast domain, so it
can wake `ubuntu-desktop` for remote development even when the requesting Mac
is connected through Tailscale.

Install for the unprivileged `abhi` account on `ubuntu-nas`:

```console
./setup-wake-relay
```

Wake the desktop and wait for its Tailscale SSH endpoint:

```console
ssh abhi@ubuntu-nas '~/.local/bin/wake-ubuntu-desktop'
```

For a one-command VS Code workflow, create `~/.local/bin/ubuntu-dev` on the Mac:

```sh
#!/bin/sh
set -eu

ssh -q abhi@ubuntu-nas '~/.local/bin/wake-ubuntu-desktop'
exec code --remote ssh-remote+ubuntu-desktop /home/abhi/Development
```

This keeps the actual VS Code SSH transport direct between the Mac and
`ubuntu-desktop`; the NAS is involved only while waking the machine.
The `code` command can be installed from VS Code's Command Palette with
**Shell Command: Install 'code' command in PATH**.
