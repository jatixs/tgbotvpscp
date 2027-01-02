<p align="center">
  <img src="https://flagcdn.com/20x15/gb.png" width="16" alt="EN"> English | <a href="../SECURITY.md"><img src="https://flagcdn.com/20x15/ru.png" width="16" alt="RU"> Русский</a>
</p>

# Security Policy

## Supported Versions

We strongly encourage all users to run the latest version of the bot to ensure stability and security. Security patches will be backported only to the current major version.

| Version  | Supported          | Note                       |
| -------- | ------------------ | -------------------------- |
| 1.29.x   | :white_check_mark: | Current series |
| 1.28.x   | :white_check_mark: | Previous series |
| 1.27.x   | :white_check_mark: | Supported series |
| < 1.27.x | :x:                | End of Life (Unsupported)  |

Back up the database and configuration before upgrading. Test restoration with a separate database and test credentials.

## Reporting a Vulnerability

**DO NOT create a public GitHub Issue for security vulnerabilities.**

If you discover a security vulnerability within this project (e.g., in the Telegram Bot, WebUI, or Node monitoring script), please send an e-mail to the repository maintainers or contact them via private Telegram messages.

### What to include in your report:
* A detailed description of the vulnerability and its potential impact.
* The file(s) and line number(s) where the issue exists.
* Step-by-step instructions to reproduce the vulnerability (or a Proof of Concept script).
* The environment (e.g., Python version, OS) where the issue was observed.

### Response Timeline
We will acknowledge receipt of your vulnerability report within **48 hours**. We aim to resolve critical issues and publish a hotfix release within 7 days of confirmation.

## Security Best Practices for Deployment

To keep your bot and VPS infrastructure secure, please adhere to the following recommendations:
1. **Reverse Proxy (HTTPS):** Never run the WebUI over bare HTTP in production. Use a reverse proxy (Nginx, Caddy, or Traefik) and terminate SSL/TLS.
2. **Network Isolation:** Restrict the WebUI port (default `8080`) to `127.0.0.1` and access it only via your secure reverse proxy. Do not bind it to `0.0.0.0` without a robust firewall.
3. **Strong Credentials:** Set a complex WebUI password. The system uses Argon2 for secure hashing, but a weak password can still be brute-forced.
4. **Secrets and backups.** Restrict access to `.env`, the `config/` directory and installation archives. The `.env` file contains the bot token and `DATA_ENCRYPTION_KEY`. Keep a secure copy of the key separate from the database backup to recover encrypted data.
5. **Principle of Least Privilege:** If the bot doesn't strictly need `root` access for the specific modules you use, run it under a dedicated limited user account.
6. **Canonical URL:** Set `WEB_PUBLIC_URL` to the panel's full HTTPS origin, for example `https://panel.example.com` or `https://panel.example.com:8443`. Magic login, password reset, and node provisioning are disabled unless this URL is valid.
7. **HTTPS without a domain:** managed TLS supports globally routable public IPv4 addresses using a short-lived Let's Encrypt IP certificate (160 hours). Inbound TCP port 80 must remain reachable for HTTP-01; renewal is checked hourly. Private IPv4 addresses are not supported. For an external reverse proxy, set its HTTPS origin as `WEB_PUBLIC_URL` and configure certificate issuance and renewal there.
    * The installer reuses an existing valid certificate (Nginx, Certbot, including Cloudflare Origin) and contacts Let's Encrypt only when none is found. For new issuance behind Cloudflare, bypass WAF, cache, and redirects for `/.well-known/acme-challenge/*`, or temporarily use DNS-only.
8. **Upgrade existing installations:** update the master with the installer first, then update node agents. The legacy HTTP bridge is limited to discovery, bootstrap, and HMAC-protected heartbeat; an updated agent validates the HTTPS endpoint and persists its new URL. Run `tgcp-bot tls status`, then `tgcp-bot tls finalize` once every node is confirmed to disable the bridge. Rotate old node tokens afterward: previous versions could expose them to signed-in WebUI users. The old `admin` password is no longer accepted; sign in through Telegram and set a new password.
9. **Node client updates.** The main administrator's confirmation applies to the displayed list of nodes. The agent sends jobs through the signed heartbeat after starting the target revision. Each node checks that the Git commit belongs to the selected branch of the official repository and checks for local changes before switching.
10. **Docker secure profile:** container mutations are intentionally available only in the root profile; the secure profile can read container status but has no write access to the Docker API.
11. **Local-edit snapshots:** `.backups/pre_update_*` and legacy `.backup` survive updates and restarts. They may contain sensitive code or settings; restrict access as you would for the original files. Both are excluded from Git and the Docker build context. Remove obsolete copies manually after review; successful dependency installation does not prove that the new version works.
12. **Web terminal.** Store verified host keys in `config/ssh_known_hosts`. When moving to another host, restore these separately from the Telegram archive. See [upgrading to 1.29.1](README.en.md#upgrading-to-1291).
13. **Telegram management.** Use a private chat. Reopen the menu after upgrading. Administrators and the owner can list plugins in the WebUI. Only the owner (`TG_ADMIN_ID`) can enable or disable plugins in the WebUI or Telegram.

## Disclosure Policy
When a vulnerability is reported, we will coordinate with you to:
1. Confirm the issue.
2. Patch it in a private branch.
3. Release an update.
4. Credit you (if desired) in the release notes and CHANGELOG once the fix is public.
