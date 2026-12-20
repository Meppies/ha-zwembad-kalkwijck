/* Dashboard card for the Zwembad de Kalkwijck integration. */
const VERSION = "0.2.0";
const CARD_TYPE = "zwembad-kalkwijck-card";
const WS_TYPE = "zwembad_kalkwijck/schedule";
const POOL_TZ = "Europe/Amsterdam";
const REFETCH_MS = 10 * 60 * 1000;
const TICK_MS = 30 * 1000;
const TABS = ["hours", "activities", "prices"];

const TEXTS = {
  en: {
    title: "Zwembad de Kalkwijck",
    description: "Opening hours of swimming pool de Kalkwijck in Hoogezand, per pool and per day.",
    open_until: "Open until {time}",
    closed: "Closed",
    opens_today: "Opens today at {time}",
    opens_tomorrow: "Opens tomorrow at {time}",
    opens_on: "Opens {day} at {time}",
    now: "Now: {activity}",
    today: "Today",
    closed_all_day: "Closed all day",
    adjusted: "Adjusted hours on this day",
    applied: "applied to the schedule",
    notice: "Adjusted opening hours",
    remarks: "Good to know",
    source: "Source: midden-groningen.nl",
    tab_hours: "Opening hours",
    tab_activities: "Activities",
    tab_prices: "Prices",
    no_sessions: "No classes or activities on this day.",
    holiday: "Holiday activity",
    closed_day: "Closed on this day",
    loading: "Loading opening hours…",
    not_loaded: "The Zwembad de Kalkwijck integration is not loaded.",
    ed_title: "Title",
    ed_pools: "Pools",
    ed_pools_help: "Leave empty to show every pool.",
    ed_tabs: "Tabs",
    ed_tabs_help: "Leave empty to show every tab that has data.",
    ed_default_tab: "Tab shown first",
    ed_show_days: "Day picker",
    ed_show_periods: "List of periods under the time bar",
    ed_show_notice: "Notice with adjusted hours",
    ed_show_remarks: "Remarks from the page",
  },
  nl: {
    title: "Zwembad de Kalkwijck",
    description: "Openingstijden van zwembad de Kalkwijck in Hoogezand, per bad en per dag.",
    open_until: "Open tot {time}",
    closed: "Gesloten",
    opens_today: "Opent vandaag om {time}",
    opens_tomorrow: "Opent morgen om {time}",
    opens_on: "Opent {day} om {time}",
    now: "Nu: {activity}",
    today: "Vandaag",
    closed_all_day: "De hele dag gesloten",
    adjusted: "Afwijkende tijden op deze dag",
    applied: "verwerkt in het rooster",
    notice: "Afwijkende openingstijden",
    remarks: "Goed om te weten",
    source: "Bron: midden-groningen.nl",
    tab_hours: "Openingstijden",
    tab_activities: "Activiteiten",
    tab_prices: "Prijzen",
    no_sessions: "Geen lessen of activiteiten op deze dag.",
    holiday: "Vakantieactiviteit",
    closed_day: "Gesloten op deze dag",
    loading: "Openingstijden laden…",
    not_loaded: "De integratie Zwembad de Kalkwijck is niet geladen.",
    ed_title: "Titel",
    ed_pools: "Baden",
    ed_pools_help: "Leeg laten toont alle baden.",
    ed_tabs: "Tabbladen",
    ed_tabs_help: "Leeg laten toont elk tabblad waar gegevens voor zijn.",
    ed_default_tab: "Tabblad dat eerst getoond wordt",
    ed_show_days: "Dagkiezer",
    ed_show_periods: "Lijst met tijdvakken onder de tijdbalk",
    ed_show_notice: "Melding met afwijkende tijden",
    ed_show_remarks: "Opmerkingen van de pagina",
  },
};

/* Shared with the static editor form, which has no card instance to ask. */
const shared = { lang: (navigator.language || "en").slice(0, 2), pools: [] };

const text = (key, vars = {}, lang = shared.lang) => {
  const table = TEXTS[lang] || TEXTS.en;
  return (table[key] || TEXTS.en[key] || key).replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? "");
};

const el = (tag, attrs = {}, children = []) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "style") node.style.cssText = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of [].concat(children)) if (child) node.append(child);
  return node;
};

/* Wall-clock minutes of an ISO time as the server wrote it, in the pool's zone. */
const wallMinutes = (iso) => Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16));

const STYLE = `
  :host { display: block; }
  ha-card { padding: 16px; display: flex; flex-direction: column; gap: 14px; }
  .header { display: flex; align-items: center; gap: 10px; }
  .header ha-icon { color: var(--primary-color); }
  .title { font-size: var(--ha-card-header-font-size, 20px); line-height: 1.2; flex: 1; }
  .notice { border-radius: 10px; padding: 10px 12px; font-size: 13px; line-height: 1.4;
    background: color-mix(in srgb, var(--warning-color, #ffa600) 14%, transparent);
    border: 1px solid color-mix(in srgb, var(--warning-color, #ffa600) 45%, transparent); }
  .notice .head { display: flex; gap: 8px; align-items: center; font-weight: 600; margin-bottom: 4px; }
  .notice .head ha-icon { --mdc-icon-size: 18px; color: var(--warning-color, #ffa600); }
  .notice ul { margin: 0; padding-left: 18px; }
  .notice li { margin: 2px 0; }
  .notice li.past { color: var(--secondary-text-color); }
  .notice .applied { color: var(--secondary-text-color); font-size: 12px; white-space: nowrap; }
  .notice p { margin: 6px 0 0; color: var(--secondary-text-color); }
  .days { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }
  .days button { font: inherit; font-size: 13px; cursor: pointer; white-space: nowrap; position: relative;
    padding: 5px 11px; border-radius: 16px; border: 1px solid var(--divider-color);
    background: none; color: var(--primary-text-color); }
  .days button[aria-pressed="true"] { background: var(--primary-color);
    border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .days button.adjusted::after { content: ""; position: absolute; top: 2px; right: 2px; width: 7px;
    height: 7px; border-radius: 50%; background: var(--warning-color, #ffa600); }
  .pool { display: flex; flex-direction: column; gap: 6px; }
  .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .name { font-weight: 600; flex: 1; min-width: 0; }
  .chip { font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 12px; white-space: nowrap; }
  .chip.open { color: var(--success-color, #43a047);
    background: color-mix(in srgb, var(--success-color, #43a047) 16%, transparent); }
  .chip.closed { color: var(--error-color, #db4437);
    background: color-mix(in srgb, var(--error-color, #db4437) 14%, transparent); }
  .sub { font-size: 13px; color: var(--secondary-text-color); }
  .sub.warn { color: var(--warning-color, #ffa600); }
  .bar { position: relative; height: 22px; border-radius: 6px; overflow: hidden;
    background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); }
  .bar .slot { position: absolute; top: 0; bottom: 0; background: var(--primary-color); opacity: .8; }
  .bar .slot.current { opacity: 1; }
  .bar .labelled { position: absolute; bottom: 0; height: 6px; background: var(--accent-color, #ff9800); }
  .bar .now { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px;
    background: var(--primary-text-color); }
  .axis { position: relative; height: 14px; font-size: 10px; color: var(--secondary-text-color); }
  .axis span { position: absolute; transform: translateX(-50%); }
  .axis span:first-child { transform: none; }
  .axis span.end { transform: translateX(-100%); }
  .periods { display: flex; flex-wrap: wrap; gap: 4px 6px; margin: 0; padding: 0; list-style: none; font-size: 12px; }
  .periods li { padding: 2px 8px; border-radius: 10px; font-variant-numeric: tabular-nums;
    background: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  .periods li.current { background: color-mix(in srgb, var(--primary-color) 22%, transparent); }
  .periods .label { color: var(--accent-color, #ff9800); font-weight: 600; }
  .tabs { display: flex; border-bottom: 1px solid var(--divider-color); }
  .tabs button { font: inherit; font-size: 14px; font-weight: 500; cursor: pointer; flex: 1; padding: 8px 4px;
    background: none; border: none; border-bottom: 2px solid transparent; margin-bottom: -1px;
    color: var(--secondary-text-color); }
  .tabs button[aria-selected="true"] { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  .sessions { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
  .sessions li { display: flex; gap: 12px; align-items: baseline; padding: 7px 10px; border-radius: 8px;
    background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
  .sessions li.current { background: color-mix(in srgb, var(--primary-color) 20%, transparent); }
  .sessions li.special { border-left: 3px solid var(--accent-color, #ff9800); padding-left: 7px; }
  .sessions .time { font-variant-numeric: tabular-nums; white-space: nowrap; font-size: 13px;
    color: var(--secondary-text-color); min-width: 92px; }
  .sessions .what { flex: 1; min-width: 0; font-size: 14px; line-height: 1.35; }
  .sessions .detail { display: block; font-size: 12px; color: var(--secondary-text-color); }
  .sessions .tag { display: block; font-size: 11px; font-weight: 600; color: var(--accent-color, #ff9800); }
  .prices h4 { margin: 10px 0 4px; font-size: 14px; font-weight: 600; }
  .prices h4:first-child { margin-top: 0; }
  .prices .line { display: flex; gap: 12px; justify-content: space-between; align-items: baseline;
    padding: 5px 0; font-size: 13px; line-height: 1.35; border-bottom: 1px solid var(--divider-color); }
  .prices .line:last-child { border-bottom: none; }
  .prices .amount { white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 600; }
  .remarks { font-size: 12px; color: var(--secondary-text-color); }
  .remarks ul { margin: 2px 0 0; padding-left: 18px; }
  .remarks a { color: var(--primary-color); }
  .footer { font-size: 11px; }
  .footer a { color: var(--secondary-text-color); }
  .message { color: var(--secondary-text-color); font-size: 14px; }
`;

class ZwembadKalkwijckCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._data = null;
    this._error = null;
    this._fetched = 0;
    this._selected = null;
    this._tab = null;
    this._timer = null;
  }

  static getStubConfig() {
    return {};
  }

  /* The editor is a form Home Assistant builds itself: pickers and toggles, nothing typed. */
  static getConfigForm() {
    const schema = [
      { name: "title", selector: { text: {} } },
      {
        name: "tabs",
        selector: {
          select: {
            multiple: true,
            mode: "list",
            options: TABS.map((tab) => ({ value: tab, label: text(`tab_${tab}`) })),
          },
        },
      },
      {
        name: "default_tab",
        selector: {
          select: {
            mode: "dropdown",
            options: TABS.map((tab) => ({ value: tab, label: text(`tab_${tab}`) })),
          },
        },
      },
    ];
    if (shared.pools.length) {
      schema.push({
        name: "pools",
        selector: {
          select: {
            multiple: true,
            mode: "list",
            options: shared.pools.map((pool) => ({ value: pool.key, label: pool.name })),
          },
        },
      });
    }
    for (const name of ["show_days", "show_periods", "show_notice", "show_remarks"]) {
      schema.push({ name, default: name !== "show_remarks", selector: { boolean: {} } });
    }
    return {
      schema,
      computeLabel: (field) => text(`ed_${field.name}`),
      computeHelper: (field) =>
        ["pools", "tabs"].includes(field.name) ? text(`ed_${field.name}_help`) : undefined,
    };
  }

  setConfig(config) {
    if (config.pools !== undefined && !Array.isArray(config.pools)) {
      throw new Error("pools must be a list of pool keys");
    }
    if (config.tabs !== undefined && !Array.isArray(config.tabs)) {
      throw new Error("tabs must be a list of: hours, activities, prices");
    }
    if (config.default_tab !== this._config.default_tab) this._tab = null;
    this._config = {
      show_days: true,
      show_periods: true,
      show_notice: true,
      show_remarks: false,
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const lang = (hass.locale?.language || hass.language || "en").slice(0, 2);
    if (lang !== this._lang) {
      this._lang = lang;
      shared.lang = lang;
      this._render();
    }
    if (first || Date.now() - this._fetched > REFETCH_MS) this._fetch();
  }

  connectedCallback() {
    this._timer = setInterval(() => this._tick(), TICK_MS);
    this._render();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  getCardSize() {
    return 4 + 2 * (this._pools().length || 2);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _t(key, vars) {
    return text(key, vars, this._lang);
  }

  async _fetch() {
    if (!this._hass || this._fetching) return;
    this._fetching = true;
    this._fetched = Date.now();
    try {
      this._data = await this._hass.callWS({ type: WS_TYPE });
      this._error = null;
      shared.pools = this._data.pools.map(({ key, name }) => ({ key, name }));
    } catch (err) {
      this._error = ["not_found", "unknown_command"].includes(err?.code) ? "not_loaded" : err?.message || String(err);
      if (!this._data) this._fetched = Date.now() - REFETCH_MS + TICK_MS;
    } finally {
      this._fetching = false;
      this._render();
    }
  }

  /* Refetch when the data is old or its first day is no longer today, then repaint. */
  _tick() {
    const stale = Date.now() - this._fetched > REFETCH_MS;
    const firstDay = this._data?.pools[0]?.days[0]?.date;
    if (stale || (firstDay && firstDay !== this._today())) this._fetch();
    else this._render();
  }

  _clock() {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: POOL_TZ,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(new Date());
    const get = (type) => parts.find((part) => part.type === type).value;
    return {
      date: `${get("year")}-${get("month")}-${get("day")}`,
      minutes: Number(get("hour")) * 60 + Number(get("minute")),
    };
  }

  _today() {
    return this._clock().date;
  }

  _pools() {
    const pools = this._data?.pools || [];
    const wanted = this._config.pools;
    if (!wanted || !wanted.length) return pools;
    return pools.filter((pool) => wanted.includes(pool.key));
  }

  _time(iso) {
    const hhmm = iso.slice(11, 16);
    if (this._hass?.locale?.time_format !== "12") return hhmm;
    const hour = Number(hhmm.slice(0, 2));
    return `${hour % 12 || 12}:${hhmm.slice(3)} ${hour < 12 ? "AM" : "PM"}`;
  }

  _dayName(date, style = "short") {
    const options = { weekday: style, timeZone: "UTC" };
    if (style === "short") options.day = "numeric";
    return new Intl.DateTimeFormat(this._lang, options).format(new Date(`${date}T12:00:00Z`));
  }

  /* Join overlapping and touching periods, so "open until" spans back-to-back periods. */
  _spans(pool) {
    const spans = [];
    for (const day of pool.days) {
      for (const slot of day.slots) {
        const start = Date.parse(slot.start);
        const end = Date.parse(slot.end);
        const last = spans[spans.length - 1];
        if (last && start <= last.end) last.end = Math.max(last.end, end);
        else spans.push({ start, end, startIso: slot.start, date: day.date });
      }
    }
    for (const span of spans) {
      span.endIso = pool.days.flatMap((day) => day.slots).find((slot) => Date.parse(slot.end) === span.end).end;
    }
    return spans;
  }

  _status(pool) {
    const now = Date.now();
    const spans = this._spans(pool);
    const current = spans.find((span) => span.start <= now && now < span.end);
    if (current) {
      const labels = pool.days
        .flatMap((day) => day.slots)
        .filter((slot) => slot.label && Date.parse(slot.start) <= now && now < Date.parse(slot.end))
        .map((slot) => slot.label);
      return {
        open: true,
        chip: this._t("open_until", { time: this._time(current.endIso) }),
        sub: labels.length ? this._t("now", { activity: labels.join(", ") }) : null,
      };
    }
    const next = spans.find((span) => span.start > now);
    if (!next) return { open: false, chip: this._t("closed"), sub: null };
    const time = this._time(next.startIso);
    const index = pool.days.findIndex((day) => day.date === next.date);
    const key = index === 0 ? "opens_today" : index === 1 ? "opens_tomorrow" : "opens_on";
    return {
      open: false,
      chip: this._t("closed"),
      sub: this._t(key, { time, day: this._dayName(next.date, "long") }),
    };
  }

  /* One axis for every pool and day, so bars can be compared at a glance. */
  _axis(pools) {
    let from = 24 * 60;
    let to = 0;
    for (const slot of pools.flatMap((pool) => pool.days).flatMap((day) => day.slots)) {
      from = Math.min(from, wallMinutes(slot.start));
      to = Math.max(to, wallMinutes(slot.end) || 24 * 60);
    }
    if (from >= to) return { from: 6 * 60, to: 22 * 60 };
    return { from: Math.floor(from / 60) * 60, to: Math.ceil(to / 60) * 60 };
  }

  _renderNotice(notice) {
    const today = this._today();
    const items = notice.items.map((item) => {
      const titled = item.heading && item.text.startsWith(item.heading);
      const body = titled ? item.text.slice(item.heading.length).trim() : item.text;
      const upcoming = item.applied && item.date >= today;
      return el("li", { class: item.date && item.date < today ? "past" : "" }, [
        titled ? el("strong", { text: `${item.heading}: ` }) : null,
        el("span", { text: body }),
        upcoming ? el("span", { class: "applied", text: ` · ${this._t("applied")}` }) : null,
      ]);
    });
    return el("div", { class: "notice" }, [
      el("div", { class: "head" }, [
        el("ha-icon", { icon: "mdi:calendar-alert" }),
        el("span", { text: notice.title || this._t("notice") }),
      ]),
      items.length ? el("ul", {}, items) : null,
      ...notice.paragraphs.map((paragraph) => el("p", { text: paragraph })),
    ]);
  }

  _renderDays(days, selected, today) {
    return el(
      "div",
      { class: "days", role: "group" },
      days.map((day) =>
        el("button", {
          type: "button",
          class: day.adjusted ? "adjusted" : "",
          "aria-pressed": String(day.date === selected),
          title: day.adjusted ? this._t("adjusted") : undefined,
          text: day.date === today ? this._t("today") : this._dayName(day.date),
          onclick: () => {
            this._selected = day.date;
            this._render();
          },
        })
      )
    );
  }

  _renderPool(pool, selected, axis, clock) {
    const status = this._status(pool);
    const day = pool.days.find((entry) => entry.date === selected) || pool.days[0];
    const now = Date.now();
    const percent = (minutes) => ((minutes - axis.from) / (axis.to - axis.from)) * 100;
    const isCurrent = (slot) => Date.parse(slot.start) <= now && now < Date.parse(slot.end);
    const place = (slot) => {
      const left = percent(wallMinutes(slot.start));
      const right = percent(wallMinutes(slot.end) || 24 * 60);
      return `left:${left}%;width:${right - left}%`;
    };

    const bar = el("div", { class: "bar" }, [
      ...day.slots.map((slot) =>
        el("div", { class: `slot${isCurrent(slot) ? " current" : ""}`, style: place(slot) })
      ),
      ...day.slots
        .filter((slot) => slot.label)
        .map((slot) => el("div", { class: "labelled", style: place(slot), title: slot.label })),
      day.date === clock.date && clock.minutes >= axis.from && clock.minutes <= axis.to
        ? el("div", { class: "now", style: `left:${percent(clock.minutes)}%` })
        : null,
    ]);

    const hours = [];
    const step = axis.to - axis.from > 12 * 60 ? 180 : 120;
    for (let minute = axis.from; minute <= axis.to; minute += step) {
      const label = String(minute / 60).padStart(2, "0");
      hours.push(el("span", { class: minute === axis.to ? "end" : "", style: `left:${percent(minute)}%`, text: label }));
    }

    const periods = day.slots.length
      ? el(
          "ul",
          { class: "periods" },
          day.slots.map((slot) =>
            el("li", { class: isCurrent(slot) ? "current" : "" }, [
              el("span", { text: `${this._time(slot.start)}–${this._time(slot.end)}` }),
              slot.label ? el("span", { class: "label", text: ` ${slot.label}` }) : null,
            ])
          )
        )
      : el("div", { class: "sub", text: this._t("closed_all_day") });

    return el("section", { class: "pool", "data-pool": pool.key }, [
      el("div", { class: "row" }, [
        el("span", { class: "name", text: pool.name }),
        el("span", { class: `chip ${status.open ? "open" : "closed"}`, text: status.chip }),
      ]),
      status.sub ? el("div", { class: "sub", text: status.sub }) : null,
      day.adjusted && day.slots.length ? el("div", { class: "sub warn", text: this._t("adjusted") }) : null,
      bar,
      el("div", { class: "axis" }, hours),
      this._config.show_periods || !day.slots.length ? periods : null,
    ]);
  }

  /* Tabs the config asks for, limited to those the server has data for. */
  _tabs(data) {
    const available = {
      hours: true,
      activities: Boolean(data.has_activities),
      prices: Boolean(data.prices?.length),
    };
    const wanted = this._config.tabs?.length ? this._config.tabs : TABS;
    const tabs = TABS.filter((tab) => wanted.includes(tab) && available[tab]);
    return tabs.length ? tabs : ["hours"];
  }

  _renderTabs(tabs) {
    return el(
      "div",
      { class: "tabs", role: "tablist" },
      tabs.map((tab) =>
        el("button", {
          type: "button",
          role: "tab",
          "data-tab": tab,
          "aria-selected": String(tab === this._tab),
          text: this._t(`tab_${tab}`),
          onclick: () => {
            this._tab = tab;
            this._render();
          },
        })
      )
    );
  }

  _renderSessions(day, data) {
    const now = Date.now();
    const sessions = day?.sessions || [];
    const nodes = [];
    for (const closed of day?.closed || []) nodes.push(el("div", { class: "sub warn", text: closed }));
    if (!sessions.length) {
      nodes.push(el("div", { class: "message", text: this._t("no_sessions") }));
    } else {
      nodes.push(
        el(
          "ul",
          { class: "sessions" },
          sessions.map((session) => {
            const current = Date.parse(session.start) <= now && now < Date.parse(session.end);
            const classes = [current ? "current" : "", session.special ? "special" : ""].join(" ").trim();
            return el("li", { class: classes }, [
              el("span", { class: "time", text: `${this._time(session.start)}–${this._time(session.end)}` }),
              el("span", { class: "what" }, [
                session.special ? el("span", { class: "tag", text: this._t("holiday") }) : null,
                el("span", { text: session.name }),
                session.detail ? el("span", { class: "detail", text: session.detail }) : null,
              ]),
            ]);
          })
        )
      );
    }
    if (sessions.some((session) => session.special)) {
      for (const programme of data.programmes || []) {
        nodes.push(
          el("div", { class: "remarks" }, [
            el("a", { href: programme.url, target: "_blank", rel: "noopener noreferrer", text: programme.title }),
            el("ul", {}, programme.notes.map((note) => el("li", { text: note }))),
          ])
        );
      }
    }
    return el("div", { class: "pool" }, nodes);
  }

  /* A bare amount is shown as currency; text such as "vanaf € 11,50" is kept as written. */
  _price(price) {
    if (price.amount === null || !/^€\s*[\d.,-]+$/.test(price.text)) return price.text;
    return new Intl.NumberFormat(this._lang === "nl" ? "nl-NL" : "en-NL", {
      style: "currency",
      currency: "EUR",
    }).format(price.amount);
  }

  _renderPrices(categories) {
    const nodes = [];
    for (const category of categories || []) {
      nodes.push(el("h4", { text: category.name }));
      for (const price of category.prices) {
        nodes.push(
          el("div", { class: "line" }, [
            el("span", { text: price.name }),
            el("span", { class: "amount", text: this._price(price) }),
          ])
        );
      }
    }
    return el("div", { class: "prices" }, nodes);
  }

  _render() {
    if (!this.shadowRoot) return;
    const config = this._config;
    const card = el("ha-card", {}, [
      el("div", { class: "header" }, [
        el("ha-icon", { icon: "mdi:pool" }),
        el("div", { class: "title", text: config.title || this._t("title") }),
      ]),
    ]);

    const data = this._data;
    if (!data) {
      const message = this._error ? (this._error === "not_loaded" ? this._t("not_loaded") : this._error) : this._t("loading");
      card.append(el("div", { class: "message", text: message }));
    } else {
      const pools = this._pools();
      const clock = this._clock();
      const days = (data.days || pools[0]?.days || []).map((day, index) => ({
        ...day,
        adjusted: day.adjusted || pools.some((pool) => pool.days[index]?.adjusted),
      }));
      if (!days.some((day) => day.date === this._selected)) {
        this._selected = (days.find((day) => day.date === clock.date) || days[0])?.date || null;
      }
      const tabs = this._tabs(data);
      if (!tabs.includes(this._tab)) {
        this._tab = tabs.includes(config.default_tab) ? config.default_tab : tabs[0];
      }
      if (tabs.length > 1) card.append(this._renderTabs(tabs));
      const picker = () =>
        config.show_days && days.length ? this._renderDays(days, this._selected, clock.date) : null;

      if (this._tab === "prices") {
        card.append(this._renderPrices(data.prices));
      } else if (this._tab === "activities") {
        const day = days.find((entry) => entry.date === this._selected) || days[0];
        card.append(...[picker(), this._renderSessions(day, data)].filter(Boolean));
      } else {
        const axis = this._axis(pools);
        if (config.show_notice && data.notice) card.append(this._renderNotice(data.notice));
        card.append(...[picker()].filter(Boolean));
        const chosen = days.find((entry) => entry.date === this._selected);
        for (const closed of chosen?.closed || []) card.append(el("div", { class: "sub warn", text: closed }));
        for (const pool of pools) card.append(this._renderPool(pool, this._selected, axis, clock));
        if (config.show_remarks && data.remarks.length) {
          card.append(
            el("div", { class: "remarks" }, [
              el("span", { text: this._t("remarks") }),
              el("ul", {}, data.remarks.map((remark) => el("li", { text: remark }))),
            ])
          );
        }
      }
      const source = { prices: data.prices_url, activities: data.activities_url }[this._tab] || data.url;
      card.append(
        el("div", { class: "footer" }, [
          el("a", { href: source, target: "_blank", rel: "noopener noreferrer", text: this._t("source") }),
        ])
      );
    }
    this.shadowRoot.replaceChildren(el("style", { text: STYLE }), card);
  }
}

if (!customElements.get(CARD_TYPE)) {
  customElements.define(CARD_TYPE, ZwembadKalkwijckCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD_TYPE,
    name: "Zwembad de Kalkwijck",
    description: text("description"),
    preview: true,
    documentationURL: "https://github.com/Meppies/ha-zwembad-kalkwijck",
  });
  console.info(`%c ZWEMBAD-KALKWIJCK-CARD %c v${VERSION} `, "color:#fff;background:#0288d1", "");
}
