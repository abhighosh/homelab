# Local Echo voice assistant

Kiosk Satellite performs wake-word recognition on each Echo. After the wake
word, it sends the command to a local Home Assistant Assist pipeline:

Speech-to-Phrase → Home Assistant built-in conversation → Piper → Echo speaker.

No LLM, Whisper, continuous server-side wake-word recognition, cloud speech
service or HACS voice integration is required. Recognition is constrained to
supported commands; arbitrary dictation and arbitrary music search are not
provided. Both endpoints bind only to loopback: HA runs with host networking
and can reach them, but LAN/Tailscale clients cannot directly use these
unauthenticated Wyoming servers.

## Setup

1. In Home Assistant, open your profile and create a Long-Lived Access Token
   named **Local voice recognition**. Store it in the ignored local `.env` as
   `HA_VOICE_TOKEN=...`, without quotes. Do not send it in chat. The upstream
   service needs this to read exposed entity names, aliases and sentence
   definitions. The token carries its issuing user's HA permissions, not a
   narrowly scoped voice-only permission.
2. Start the services:

   ```sh
   cd /home/abhi/Docker/VoiceAssistant
   chmod 600 .env
   docker compose --profile recognition up -d
   ```

3. Add two native **Wyoming Protocol** integrations in HA: host `127.0.0.1`,
   Piper port `10200`, Speech-to-Phrase port `10300`.
4. Add an English voice assistant: built-in Home Assistant conversation,
   Speech-to-Phrase recognition, Piper `en_GB-alan-low` output. No server wake
   word is required because the Echo detects it locally. Keep existing
   assistants unchanged and select this new assistant on the Echo's device.
5. Review **Settings → Voice assistants → Expose**. Only expose the things
   intended for voice control. Dashboard confirmation dialogs do not protect
   actions invoked through voice; leave risky wake/sleep/schedule/boost scripts
   unexposed unless deliberately enabled.
6. Test a spoken time/date query first, then weather and an exposed temperature
   sensor. Set the Echo's HA area appropriately for room-relative commands.

## Deployed pipeline

The native Wyoming integrations are installed for Piper and Speech-to-Phrase.
The separate **Local voice** assistant uses `conversation.home_assistant`,
`stt.speech_to_phrase` (`en`) and `tts.piper` (`en_GB`, `en_GB-alan-low`). It
does not replace the existing preferred assistant. Select **Local voice** for
Assistant 1 under Kiosk Satellite's Voice Satellite → Assistant settings.
Enable Voice Satellite itself, not just its wake-word tester. Assistant
selectors which remain unavailable indicate the kiosk is not advertising its
native voice interface; an ESPHome reload alone does not enable it.

A synthetic 16 kHz speech test successfully exercised STT → built-in intent →
TTS with the harmless question “What time is it?”. Recognition completed in
about 1.1 seconds on this Pi. This does not replace a real microphone test on
the Echo. Existing Assist exposures were preserved, including the mower
schedule switch; review these before relying on voice controls. Dashboard
confirmation dialogs are not applied to voice requests.

The local `.env`, model downloads, training cache and generated speech stay
out of Git. The upstream recognition image passes the token as a process
argument; host/Docker administrators can see it. Neither Docker configuration
nor diagnostic logs should be shared without redacting secrets.

## Resources and maintenance

- Piper uses a low-complexity British English voice, capped at one CPU core;
  recognition is capped at 1.5 CPU cores. Requested memory limits are 384 MiB
  and 1.5 GiB respectively, but this Pi's current kernel does not expose the
  memory cgroup controller, so Docker **cannot enforce these RAM limits**.
  Measure RSS rather than relying on Docker's misleading `0B / 0B` display.
  No kernel/boot settings were changed for this installation.
- CPU work is bursty during a command; initial model download/training and
  retraining after exposure changes can be substantially heavier.
- No periodic retraining is enabled. After changing exposed entities or
  aliases, restart recognition to rebuild its cached grammar:
  `docker compose --profile recognition restart speech-to-phrase`.
- Images are pinned by digest. The recognition image uses the stable 1.4.3
  implementation, rather than silently adopting the newer architectural
  rewrite. Review updates before repinning.
- Piper is started first. Recognition stays behind the `recognition` compose
  profile until its token has been configured.

References: [Kiosk Satellite native voice](https://kiosksatellite.com/docs/voice-satellite/),
[local Assist options](https://www.home-assistant.io/voice_control/voice_remote_local_assistant),
[Speech-to-Phrase Docker setup](https://github.com/OHF-Voice/speech-to-phrase),
[Wyoming Piper](https://github.com/OHF-Voice/wyoming-piper).
