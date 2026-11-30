# Passwords at home - Vaultwarden
**What you get:** a password manager for you and your household, kept on your own machine, filling in passwords on phones and browsers.
**Time:** about 30 minutes. **Needs first:** Docker; HTTPS for home pages (a reverse proxy such as Traefik); WireGuard for use away from home ([[Information/wireguard|Reaching your Portal Server from outside]]).

## What it is
- **Vaultwarden** is a small server that speaks the same language as Bitwarden's apps. Free software (AGPL-3). It is not made by Bitwarden; it is a separate, community project.
- **The apps** are Bitwarden's own (browser extension, phone, desktop) - free software (GPL-3). You point them at your server instead of Bitwarden's.
- Your vault is encrypted on your device with your master password before it is sent. The server stores only encrypted data.
- **The master password cannot be recovered.** Nobody, including you as server owner, can reset it. Write it down and keep it somewhere safe at home.

## 1. Admin password (hashed)
The admin page (`/admin`) manages users. Make its password a hash so the plain password is never stored:
```
docker run --rm -it vaultwarden/server /vaultwarden hash --preset owasp
```
Type a password twice; copy the line starting `$argon2id$`.

## 2. Files
Folder `~/docker/vaultwarden/` with two files.

`.env` (keep it private; single quotes matter because the hash contains `$`):
```
VW_DOMAIN=https://vault.home.example.org
VW_ADMIN_TOKEN='$argon2id$v=19$m=...paste the whole line...'
```

`docker-compose.yml`:
```
services:
  vaultwarden:
    image: vaultwarden/server:latest
    container_name: vaultwarden
    restart: unless-stopped
    environment:
      - DOMAIN=${VW_DOMAIN}
      - ADMIN_TOKEN=${VW_ADMIN_TOKEN}
      - SIGNUPS_ALLOWED=true
      - SHOW_PASSWORD_HINT=false
    volumes:
      - ./data:/data
    ports:
      - "192.168.1.20:8088:80"
```
- Port line: this machine's home address. If the reverse proxy runs on the same machine, use `127.0.0.1:8088:80` instead.
- `SIGNUPS_ALLOWED=true` is only for the first account (step 4 turns it off).

## 3. HTTPS route
Browsers only allow the vault's encryption on HTTPS pages, so the vault must be reached through the proxy. Traefik with a file-based config:
```
http:
  routers:
    vault:
      rule: "Host(`vault.home.example.org`)"
      entryPoints: [websecure]
      service: vault
      tls: {}
  services:
    vault:
      loadBalancer:
        servers:
          - url: "http://192.168.1.20:8088"
```
Do not publish this route through a public tunnel; reach it at home or over WireGuard.

Start: `docker compose up -d`.

## 4. Accounts
1. Open `https://vault.home.example.org`, *Create account*, use your email and master password.
2. Close sign-ups: set `SIGNUPS_ALLOWED=false`, run `docker compose up -d`.
3. **Household:** open `/admin` (admin password from step 1) > *Users* > *Invite*. Invite emails need mail settings (SMTP); without them, briefly turn sign-ups back on while each person registers, then off again.
4. **Shared passwords** (streaming, utilities): in the web vault, *New organization*, invite household members, put shared items in it. Personal items stay personal.

## 5. Apps
- Browser extension or phone app > on the login screen, choose *self-hosted* (the server region picker) > Server URL `https://vault.home.example.org`.
- Away from home: turn WireGuard on. The apps keep an encrypted copy, so you can still read passwords offline; changes sync when you are back.
- **Push updates are off by default and best left off.** Turning them on routes notices through Bitwarden's relay (a company service you cannot run, needs an ID from bitwarden.com/host). Without them the apps sync when opened or when you pull down to refresh.

## 6. Bring passwords in, take them out
- **In:** web vault > *Tools* > *Import data* (browsers, Google, other managers' exports). Delete the export file afterwards.
- **Out (leaving):** web vault > *Tools* > *Export vault*. Choose the encrypted JSON for a backup, plain JSON or CSV to move elsewhere (plain exports are unprotected: delete after use).

## 7. Backups and updates
- **Back up** the `data` folder (database, attachments, keys) with the machine's other backups: `docker compose stop`, copy `data`, `docker compose start`. Also keep an encrypted export now and then.
- **Update:** `docker compose pull && docker compose up -d`. Pin a version tag instead of `latest` if you want to read release notes first.
- **Undo:** `docker compose down`; your data stays in `data` until you delete it.

## Linking with Portal Server
- Add the vault to Portal Server's external links.
- The admin token lives only in `.env`; never in portal data that gets exported or synced.
- Later: the control panel's sphere view lists the vault with the rest of the home services (reachability, update available, backup age).
