# Changelog

## v0.1.0 (2026-12-20)

First release.

- Reads the opening hours of the pools of de Kalkwijck from the page of the
  municipality of Midden-Groningen, every 6 hours.
- Per pool: binary sensor Open, sensors Closes at, Next opening, Activity and
  Opening periods today, and a calendar.
- For the sports centre: binary sensor Adjusted opening hours and sensor Notice.
- Dated closures and replacement opening hours in the notice are applied to
  the schedule.
- Dashboard card `custom:zwembad-kalkwijck-card` with a visual editor, in
  English and Dutch.
- Tested with Home Assistant 2026.10.4 (pytest) and 2026.12.3 (card in a real
  frontend).
