# Security and Mailbox Setup

## Company mailbox (IMAP)
1. Use a dedicated mailbox on the company domain when possible (for example `bhanishi.sharma@certaintyinfotech.com` or a shared inbox such as `support@certaintyinfotech.com`).
2. Prefer an app password / mailbox-specific credential over a personal day-to-day password.
3. Store `IMAP_HOST`, `IMAP_PORT`, `IMAP_USERNAME`, and `IMAP_PASSWORD` in environment variables or a secret store — never in Git.
4. Use IMAPS (TLS) on port 993 unless the mail host requires a documented alternative.
5. Restrict the credential to mail-read access only for this prototype.
6. Do not enable SMTP send credentials for the prototype.

## Permission model
- Read-only IMAP access is sufficient for v0.1.
- Do not implement outbound mail sending.
- Do not grant the application broader admin access to the mail server than required.

## Sync security
- Authenticate every IMAP session with stored secrets; never log passwords or message bodies.
- Validate TLS certificates for the IMAP host.
- Bound poll frequency and message batch sizes.
- Treat all fetched content (headers, HTML, attachments) as untrusted.
- Enqueue processing; do not run AI inside the sync request path.

## Data protection
- HTTPS only outside local development.
- Restrict dashboard access to authenticated team members.
- Enforce organization and mailbox authorization on every API request.
- Redact tokens, message bodies, and personal data from logs.
- Encrypt secrets and backups.
- Define email-body and attachment retention periods.
- Validate attachment type and size before any future processing.
- Treat email HTML as untrusted; sanitize before rendering.
- Never execute macros, scripts, or attachment content.

## Human control
- No automatic sending.
- AI cannot change mailbox settings, grant permissions, or alter client commitments.
- All classification corrections must be auditable.
