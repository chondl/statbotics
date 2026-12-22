"""The match-day rehearsal's own code (docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md).

It ships inside the server's image so the rehearsal runs it from the same image; the server
never imports it (a guard test holds `backend/src` to that).
"""
