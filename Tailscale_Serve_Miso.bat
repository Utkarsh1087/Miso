@echo off
echo Starting Miso HTTP (8080) and WebSocket (8081) over Tailscale Serve...
tailscale serve --bg 8080
echo Tailscale Serve active. Run "tailscale serve status" to view your HTTPS URL.
pause
