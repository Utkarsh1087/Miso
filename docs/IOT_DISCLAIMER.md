# IoT & Smart-Home Safety Notice

Enabling MQTT, Zigbee2MQTT, or Home Assistant device control allows Miso to toggle real physical appliances and lighting on your local network.

- Never connect safety-critical equipment (heaters, stoves, locks, medical devices) to automated AI triggers.
- Always verify device topics in `config/scenes.json` before enabling.
- You can accept or revoke IoT control at any time from the `/tools` web page.
