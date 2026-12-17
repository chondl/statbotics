"""The publish step's side of the row store (the server-on-Cloudflare build).

The row store is the SQLite database the API Worker reads; each row holds the columns
the API filters and sorts on and its finished JSON answer. The shapes shared with the
API Worker are fixed in
docs/superpowers/plans/2026-12-17-server-on-cloudflare-interfaces.md; `schema.json`
is read by both sides.
"""
