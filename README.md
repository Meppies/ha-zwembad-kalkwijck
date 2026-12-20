# Zwembad de Kalkwijck for Home Assistant

[![Validate](https://github.com/Meppies/ha-zwembad-kalkwijck/actions/workflows/validate.yaml/badge.svg)](https://github.com/Meppies/ha-zwembad-kalkwijck/actions/workflows/validate.yaml)
[![Tests](https://github.com/Meppies/ha-zwembad-kalkwijck/actions/workflows/tests.yaml/badge.svg)](https://github.com/Meppies/ha-zwembad-kalkwijck/actions/workflows/tests.yaml)

A Home Assistant custom integration with the opening hours of swimming pool
de Kalkwijck in Hoogezand (municipality of Midden-Groningen), with sensors to
build automations on and a dashboard card.

The hours are read from the municipality's page:
<https://www.midden-groningen.nl/contactgegevens-en-openingstijden-zwembad>.
This project is not affiliated with the municipality or the sports centre.

<img src="https://raw.githubusercontent.com/Meppies/ha-zwembad-kalkwijck/main/docs/images/card-light.png" alt="The card in a light theme" width="360"> <img src="https://raw.githubusercontent.com/Meppies/ha-zwembad-kalkwijck/main/docs/images/card-dark.png" alt="The card in a dark theme" width="360">

## Use cases

- See on a dashboard whether the pool is open, until when, and when it opens next.
- Get a notification when lane swimming (banenzwemmen) starts.
- Be told when the municipality announces adjusted opening hours.
- Show the opening periods in a calendar next to your own agenda.

## What you get

One device per pool that the page lists (now "Wedstrijdbad/buitenbad" and
"Warmwaterbad"), and one device for the sports centre.

Per pool:

| Entity | Type | State |
|---|---|---|
| Open | binary sensor | On while the pool is open. Attributes: `activity`, `open_since`, `closes_at`, `next_opening`. |
| Closes at | sensor (timestamp) | End of the current opening; unknown while closed. Back-to-back periods count as one. |
| Next opening | sensor (timestamp) | Start of the next opening, up to 14 days ahead. |
| Activity | sensor | The label the page gives the current period, such as `banenzwemmen`, `vrouwenzwemmen`, `oefenuur lessers` or `1/2 bad`; unknown when the period has no label. |
| Opening periods today | sensor | Number of periods today. Attributes: `slots` (start, end, label) and `adjusted`. |
| Opening hours | calendar | Every period as an event, named after its label or else after the pool. |

For the sports centre:

| Entity | Type | State |
|---|---|---|
| Adjusted opening hours | binary sensor | On while the page shows a notice. Attribute `adjusted_dates`: the dates the notice changes in the schedule. |
| Notice | sensor | Title of the notice. Attributes: `items`, `paragraphs` and `remarks` ("Goed om te weten"). |
| Last update | sensor (timestamp, diagnostic) | Last successful read of the page. Disabled by default. |

Entity names follow the language of your Home Assistant server (English or
Dutch). Pool names and activity labels are taken from the page as they are.

## Installation

Requires Home Assistant 2026.10 or newer.

1. Open **Settings → Marketplace**.
2. Open the menu (⋮) → **Custom repositories**, add
   `https://github.com/Meppies/ha-zwembad-kalkwijck` with type **Integration**.
3. Find **Zwembad de Kalkwijck** in the Marketplace and download it.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration** and choose
   **Zwembad de Kalkwijck**.

[![Open the repository in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Meppies&repository=ha-zwembad-kalkwijck&category=integration)
[![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=zwembad_kalkwijck)

Manual installation: copy `custom_components/zwembad_kalkwijck` into the
`custom_components` folder of your configuration and restart.

There is nothing to configure. The set-up dialog reads the page once and
refuses to continue when it cannot find the opening hours. The integration can
be added once.

## The card

The card is installed with the integration. In a dashboard choose
**Add card → By card** (Dutch: **Per kaart**) and search for "Kalkwijck".
Custom cards are not listed under "By entity".

```yaml
type: custom:zwembad-kalkwijck-card
```

It shows, per pool, whether it is open, a time bar for the chosen day with a
marker for the current time, the periods with their labels, and the notice
with adjusted hours. A dot on a day marks a day the notice changes.

All options are set in the visual editor:

| Option | Default | Meaning |
|---|---|---|
| `title` | Zwembad de Kalkwijck | Title of the card. |
| `pools` | all | List of pool keys to show, for example `[warmwaterbad]`. |
| `show_days` | `true` | Day picker for today and the next six days. |
| `show_periods` | `true` | List of periods under the time bar. |
| `show_notice` | `true` | Notice with adjusted hours. |
| `show_remarks` | `false` | The "Goed om te weten" remarks from the page. |

<img src="https://raw.githubusercontent.com/Meppies/ha-zwembad-kalkwijck/main/docs/images/card-editor.png" alt="The visual editor of the card" width="360">

The integration registers the card in two ways: as a frontend module and as a
dashboard resource (**Settings → Dashboards → Resources**,
`/zwembad_kalkwijck/zwembad-kalkwijck-card.js?v=<version>`). The resource is
updated on upgrade and removed with the integration. Dashboards in YAML mode
are left alone; add the resource by hand there:

```yaml
lovelace:
  resources:
    - url: /zwembad_kalkwijck/zwembad-kalkwijck-card.js
      type: module
```

## Examples

Notify when lane swimming starts in the main pool:

```yaml
automation:
  - alias: Lane swimming started
    triggers:
      - trigger: state
        entity_id: sensor.wedstrijdbad_buitenbad_activity
        to: banenzwemmen
    actions:
      - action: notify.notify
        data:
          message: Lane swimming has started at de Kalkwijck.
```

Remind half an hour before the warm water pool closes:

```yaml
automation:
  - alias: Pool closes soon
    triggers:
      - trigger: template
        value_template: >
          {{ states('sensor.warmwaterbad_closes_at') not in ('unknown', 'unavailable')
             and now() >= states('sensor.warmwaterbad_closes_at') | as_datetime - timedelta(minutes=30) }}
    actions:
      - action: notify.notify
        data:
          message: The warm water pool closes in half an hour.
```

Notify when the municipality posts a new notice:

```yaml
automation:
  - alias: Adjusted pool hours announced
    triggers:
      - trigger: state
        entity_id: sensor.sportcentrum_de_kalkwijck_notice
        not_to: [unknown, unavailable]
    actions:
      - action: notify.notify
        data:
          title: "{{ trigger.to_state.state }}"
          message: "{{ state_attr(trigger.entity_id, 'items') | join('\n') }}"
```

The entity IDs above are those of an English server; on a Dutch server they
end in `_activiteit`, `_sluit_om` and `_melding`.

## How the data is updated

- The page is fetched every 6 hours. This is polling of a public web page;
  there is no API.
- Between fetches the entities change on the minute a period starts or ends,
  and at midnight, from the schedule already read.
- All times are local time in Hoogezand (Europe/Amsterdam), whatever time zone
  Home Assistant uses.

## Adjusted opening hours

The notice on the page is free text. Each line of it is read as follows, and
only when it names a date ("Donderdag 17 december"; without a year the nearest
such date is taken):

| Text in the line | Effect on that date, for every pool |
|---|---|
| "gesloten" with two times ("gesloten, tussen 15.30 - 18.00 uur") | Closed between those times. |
| "gesloten vanaf 16.00 uur" / "gesloten tot 12.00 uur" | Closed from, or until, that time. |
| "gesloten" without a time | Closed all day. |
| "geopend" or "open" with two times | The regular periods of the day are replaced by this one. |
| Anything else, such as "Geopend vanaf 18.45 uur" without an end time | Shown, not applied. |

## Known limitations

- The page labels only a few periods with an activity. A period without a
  label is simply "open"; the integration cannot tell what happens in it.
- A notice line applies to every pool, because the page does not say which
  pool it is about.
- Opening hours around Christmas and New Year are published on another page
  of the municipality and are not read.
- The remark "Tijdens het diplomazwemmen is het zwembad gesloten van 10.00 -
  14.30 uur" names no date and is therefore only shown.
- When the municipality changes the layout of the page, reading it fails until
  the integration is updated. Home Assistant then shows a repair issue.

## Troubleshooting

- **Entities are unavailable.** The page could not be read. Check
  **Settings → System → Repairs** for "The opening hours page of de Kalkwijck
  has changed", and the log for `zwembad_kalkwijck`. An unreachable page is
  retried at the next poll.
- **The card says the integration is not loaded.** Add the integration first,
  or reload it under **Settings → Devices & services**.
- **The card is not in the card picker.** Look under **By card**, refresh the
  browser, and check that the resource is listed under
  **Settings → Dashboards → Resources**.
- **Report a problem** with the diagnostics attached: open the integration,
  choose ⋮ → **Download diagnostics**, and add the file to an
  [issue](https://github.com/Meppies/ha-zwembad-kalkwijck/issues). The file
  holds only what was read from the public page.

## Removal

1. **Settings → Devices & services → Zwembad de Kalkwijck → ⋮ → Delete.** This
   also removes the dashboard resource.
2. Remove cards of type `custom:zwembad-kalkwijck-card` from your dashboards.
3. Remove the integration in **Settings → Marketplace** and restart.

## Development

```bash
uv venv --python 3.14 && uv pip install -r requirements-test.txt
.venv/bin/python -m pytest
.venv/bin/python -m mypy
node --check custom_components/zwembad_kalkwijck/www/zwembad-kalkwijck-card.js
```

The test fixture `tests/fixtures/page.html` is the main content of the real
page as captured on 20 December 2026.

## Licence

MIT, see [LICENSE](LICENSE).
