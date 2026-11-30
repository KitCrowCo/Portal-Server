# Reaching your Portal Server from outside - WireGuard
**What you get:** your phone and laptop reach everything at home (Portal Server, admin pages, machines) from anywhere, as if they were on your home network. Nothing at home is shown to the public internet.
**Time:** about 30 minutes. **Skip if:** you only use Portal Server at home.

## Why WireGuard
- **WireGuard** is a small, fast VPN built into Linux. Free software (GPL-2). Your devices connect straight to your home; no company sits in the middle.
- **wg-easy** runs WireGuard in one Docker container with a web page for adding devices and phone QR codes. Free software (check the LICENSE file in its repository).
- **Compared to the alternatives:**
  - *Cloudflare Tunnel* (cloudflared) - publishes a site through Cloudflare's servers. Cloudflare ends the encryption there and can see the traffic. Fine for a site you mean to make public; not for private things.
  - *Tailscale* - easy, but devices find each other through Tailscale's coordination server (a company service you cannot run). The free-software replacement for that server is **Headscale** (see "When this does not work").
- Rule of thumb: **public things through a tunnel or reverse proxy; private things (portal admin, the password vault ([[Information/vaultwarden|Passwords at home]]), machines) only over WireGuard.**

## Before you start
- An always-on machine at home with Docker Engine (a Raspberry Pi is enough; Docker's own steps: docs.docker.com/engine/install).
- Access to your home router's settings page.
- **Check you have a reachable home address:**
  1. In the router's status page, note its *WAN* or *Internet* IP address.
  2. On a phone with Wi-Fi off, search "what is my IP".
  3. Same address: good. Different, or the router's address starts with 100.64 to 100.127, 10., or 192.168.: your provider uses CGNAT and this guide's direct setup will not work. Go to "When this does not work".
- **A name for your home address** (home addresses change): if you own a domain, run `ddclient` (free software) to keep a name such as `vpn.example.org` pointed at home. Without a domain, a free dynamic DNS service works but is a third party that knows your home address.

## 1. Install wg-easy
1. Make a folder and fetch the project's own compose file (read it before running it - it asks for network admin rights, which a VPN needs):
   ```
   mkdir -p ~/docker/wg-easy && cd ~/docker/wg-easy
   curl -o docker-compose.yml https://raw.githubusercontent.com/wg-easy/wg-easy/master/docker-compose.yml
   ```
2. Keep the admin page off the internet. Change its port line so it only listens on the home network address of this machine (example `192.168.1.20`):
   ```
   - "192.168.1.20:51821:51821/tcp"
   ```
   Leave the `51820/udp` line as it is: that is the VPN itself.
3. The admin page refuses to log in over plain `http`. Pick one:
   - **With a reverse proxy (Traefik, Caddy) that gives home pages HTTPS:** add a route to `http://<machine>:51821`. Recommended.
   - **Without one:** add `- INSECURE=true` under `environment:` and only ever open the page from inside your home network.
4. Start it: `docker compose up -d`, then `docker compose logs -f` until it says it is listening (Ctrl+C leaves the log).

## 2. First setup (web page)
1. Open `https://<your route>` or `http://192.168.1.20:51821`.
2. Create the admin account (a strong password; it guards who can join your network).
3. **Host:** your home name (`vpn.example.org`) or home address. **Port:** `51820`.
4. **DNS for devices:** the setup often fills in a public resolver such as `1.1.1.1` (Cloudflare). For privacy and for home names to work, use your router's address or your own resolver (e.g. `192.168.1.1`).

## 3. Open one port on the router
- Router > *Port forwarding* (sometimes *Virtual server* or *NAT*): forward **UDP 51820** to the wg-easy machine's home address.
- This is the only port to open. WireGuard does not answer anything without a valid key, so scanners see nothing.

## 4. Add devices
1. Admin page > *New client*, one per device (e.g. `phone-me`, `laptop-me`). One device, one client, so you can remove one without touching the others.
2. **Phone:** install the WireGuard app (Android: F-Droid or Play Store; iPhone: App Store), tap +, scan the QR code.
3. **Laptop:** download the client's `.conf`; Linux: `sudo nmcli connection import type wireguard file <file>.conf` (or `wg-quick up`); Windows/Mac: the WireGuard app, *Import tunnel from file*.
4. **Split or full tunnel** (*Allowed IPs* in the client or admin settings):
   - *Split* (recommended): only home traffic goes home - your home range and the VPN range, e.g. `192.168.1.0/24, 10.8.0.0/24`.
   - *Full*: `0.0.0.0/0, ::/0` - everything goes through home (useful on public Wi-Fi; slower).
5. **Test:** phone on mobile data, VPN on, open your Portal Server's home address.

## 5. Afterwards
- Remove public routes for anything private (portal admin, vault, machines) from any tunnel or proxy.
- **Lost a device:** admin page > disable or delete that client. Its key stops working at once.
- **Update:** `docker compose pull && docker compose up -d` (the compose file follows major version 15; for a new major version read its upgrade notes first).
- **Undo everything:** `docker compose down`, remove the router forward. Nothing else on the machine changed.
- Add the admin page to Portal Server's external links so it is one tap away.

## When this does not work
- **CGNAT, or many devices across several homes:** run **Headscale** (free coordination server) on a small rented server or a friend's home, and use the Tailscale apps pointed at it. Note: the Tailscale core is open source, but some desktop app parts are not. A separate guide will cover it.
- **Phone connects but pages do not open:** check *Allowed IPs* includes your home range, and DNS points at a resolver that knows your home names.
- **Handshake never happens:** the router forward is missing or points at the wrong machine; or CGNAT.

<details><summary>More detail</summary>

- Keys: each device has its own key pair; wg-easy keeps the server side in its volume `etc_wireguard`. Back that volume up with the rest of the machine.
- wg-easy v15 moved most settings from environment variables to the web page; guides written for v14 (`WG_HOST`, `PASSWORD_HASH`) no longer apply.
- Unattended setup exists (`INIT_ENABLED` and `INIT_*` variables) for scripted installs; remove the password variable after the first start.
</details>
