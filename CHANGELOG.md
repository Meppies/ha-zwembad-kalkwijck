# Changelog

## v0.2.0 (2026-12-20)

- Weekly classes from the page "Activiteiten zwembad" (aquarobics, aquajogging,
  trimzwemmen, aquadrums, aquabike, baby- en peuterzwemmen, peutersurvival):
  sensors Current class or activity and Next class or activity, and a calendar.
- Holiday programmes linked from the page "Zwemmen" (now "Waterpret in de
  kerstvakantie 2026/2027"): dated activities in the same sensors and calendar,
  and days marked "Gesloten" close every pool in the schedule.
- Prices from the page "Prijzen en abonnementen zwembad": sensor Prices with
  every price table in its attributes.
- Card: tabs for opening hours, activities and prices.
- The binary sensor Adjusted opening hours is also on for holiday closing days.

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
