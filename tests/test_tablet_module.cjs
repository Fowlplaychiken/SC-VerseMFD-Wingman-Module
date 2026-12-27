// SPDX-License-Identifier: GPL-3.0-only
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "../wingman_navigation/wingman-controls");
const read = name => fs.readFileSync(path.join(root, name), "utf8");
const manifest = JSON.parse(read("module.json"));
const panel = JSON.parse(read("panels/controls/panel.json"));
const alerts = JSON.parse(read("panels/alerts/panel.json"));
const stations = JSON.parse(read("panels/stations/panel.json"));
const controlActions = [
  "play_default", "pause", "resume", "stop", "previous", "skip", "mute", "unmute",
  "quieter", "louder", "status"
];
const alertActions = [
  "wilma_status", "wilma_last", "wilma_mute", "wilma_unmute", "timers_status", "timer_5", "timer_15"
];
const stationActions = [
  "station_the_base", "station_hcn", "station_star_citizen", "personal_playlist",
  "chatter_status", "chatter_off", "chatter_on"
];
const tuner = ["station_prev", "station_tune", "station_next"];
const steps = ["level_20", "level_40", "level_60", "level_80"];
const actions = [...new Set([...controlActions, ...alertActions, ...stationActions, ...tuner, ...steps])];
const session = "0123456789abcdef0123456789abcdef";
const ready = { t: "controls.ready", v: 1, session, enabled: actions };
const reply = { t: "controls.result", v: 1, session, seq: 1, text: "Paused" };

function start(send = () => true) {
  let onLink, onCommand, onTick, time = 10000;
  const sent = [], screens = [];
  const copy = value => JSON.parse(JSON.stringify(value));
  const vmfd = Object.freeze({
    onLink(fn) { onLink = fn; },
    onCommand(fn) { onCommand = fn; },
    onTick(fn) { onTick = fn; },
    publish(values) { screens.push(copy(values)); },
    link: Object.freeze({ send(message) { sent.push(copy(message)); return send(); } })
  });
  vm.runInNewContext(read(manifest.run.script), { vmfd, Date: { now: () => time } });
  return {
    sent, screens,
    get screen() { return screens.at(-1); },
    open(id = 1, local = true, app = manifest.name) { onLink({ type: "open", id, local, hello: { app } }); },
    close(id = 1) { onLink({ type: "close", id }); },
    receive(data, id = 1) { onLink({ type: "message", id, data }); },
    command(event) { onCommand(event); },
    tap(name, args = {}, source = panel.id) { onCommand({ name, args, panel: source }); },
    advance(ms, tick = true) { time += ms; if (tick) onTick(); }
  };
}

test("an offline radio teaches setup without sending taps and clears the guide on connect", () => {
  const app = start();
  const expected = [
    "Get the setup ZIP", "Enable Wingman Navigation", "Turn on Tablet controls",
    "Enable SC Radio", "Allow Wingman Controls", "Ask your Wingman"
  ];
  expected.forEach((message, index) => {
    assert.equal(app.screen.connection, "OFFLINE");
    assert.equal(app.screen["state.volume"], "SETUP " + (index + 1) + "/6");
    assert.equal(app.screen["reply.audio"], message);
    assert.ok(app.screen["reply.song"].length <= 25);
    if (index === 1) assert.equal(app.screen["reply.song"], "In Wingman AI > Skills");
    assert.equal(app.screen["reply.timers"], index === 0 ? "Setup ZIP on module site" : index === 3 ? "Enable Enhanced Timers" :
      index === 5 ? "Ask: Check tablet controls" : message);
    if (index === 3) {
      assert.equal(app.screen["reply.watch"], "Enable Wailing Wilma");
      assert.equal(app.screen["reply.chatter"], "Enable Radio Chatter");
    }
    assert.equal(app.screen["available.pause"], null);
    app.tap("pause", {}, "wingman-audio");
    app.advance(5999);
    assert.equal(app.screens.length, index + 1);
    app.advance(1);
  });
  assert.equal(app.screen["reply.audio"], expected[0]);
  app.advance(-37000);
  assert.equal(app.screen["reply.audio"], expected[0]);
  app.open();
  app.advance(10000);
  assert.equal(app.screen.connection, "CONNECTING");
  app.receive(ready);
  assert.equal(app.screen["available.pause"], true);
  assert.equal(app.screen["reply.audio"], "Choose playback");
  app.advance(100000);
  assert.equal(app.screen.connection, "READY");
  app.close();
  assert.equal(app.screen["reply.audio"], expected[0]);
  assert.equal(app.sent.length, 0);
});

test("the link can be ready while individual Wingman skills are absent", () => {
  const app = start();
  app.open(); app.receive({ ...ready, enabled: ["timers_status"] });
  assert.equal(app.screen.connection, "READY");
  assert.equal(app.screen["reply.audio"], "Enable SC Radio");
  assert.equal(app.screen["reply.song"], "On this Wingman");
  assert.equal(app.screen["reply.watch"], "Enable Wailing Wilma");
  assert.equal(app.screen["reply.chatter"], "Enable Radio Chatter");
  assert.equal(app.screen["available.timers_status"], true);
  app.tap("pause", {}, "wingman-audio");
  assert.equal(app.sent.length, 0);
  app.open(2); app.receive({ ...ready, enabled: ["status"] }, 2);
  assert.equal(app.screen["reply.timers"], "Enable Enhanced Timers");
  assert.equal(app.screen["reply.audio"], "Choose playback");
});

test("the module exposes only the companion link and fixed display bindings", () => {
  assert.equal(manifest.id, "wingman-controls");
  assert.equal(manifest.name, "Wingman Controls");
  assert.equal(manifest.version, "0.1.5");
  assert.equal(manifest.contact, "unexpectedinquisition@gmail.com");
  assert.equal(manifest.license, "GPL-3.0-only");
  assert.deepEqual(manifest.permissions, { link: true, publish: true });
  assert.match(read(manifest.icon), /^<svg\b/);
  assert.equal(panel.id, "wingman-controls-deck");
  assert.equal(alerts.id, "wingman-alerts-deck");
  assert.equal(stations.id, "wingman-stations-deck");
  assert.deepEqual(manifest.values.map(v => v.path).sort(), Object.keys(start().screen).sort());
});

function inspectDeck(deck) {
  assert.equal(deck.format, 3);
  assert.deepEqual(deck.size, [16, 9]);
  assert.equal(deck.needs, "");
  const name = deck.id.split("-")[1];
  assert.equal(deck.note, "{plugins.wingman-controls.state." + name + "}");
  assert.equal(deck.tap, undefined);
  const status = deck.widgets[0];
  assert.equal(status.type, "text");
  assert.equal(status.text, "{plugins.wingman-controls.reply." + name + "}");
  assert.equal(status.wrap, true);
  assert.equal(status.size, "L");
  assert.equal(status.rect[2], 1);
  assert.ok(status.rect[3] >= 0.18);

  const buttons = [];
  // Geometry estimate for an 800 x 400 usable panel body, allowing extra space
  // inside each frame for its title and padding. Actual metrics depend on theme.
  function inspect(widgets, width = 800, height = 400) {
    const boxes = [];
    for (const widget of widgets) {
      const [x, y, w, h] = widget.rect;
      assert.ok(x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 1 && y + h <= 1);
      for (const [l, t, r, b] of boxes) {
        assert.ok(x >= r || y >= b || x + w <= l || y + h <= t, "overlapping touch targets");
      }
      boxes.push([x, y, x + w, y + h]);
      if (widget.type === "button") {
        const name = widget.tap[0].command;
        assert.deepEqual(widget.tap, [{ plugin: manifest.id, command: name }]);
        assert.equal(widget.bind, "plugins.wingman-controls.available." + name);
        assert.equal(widget.unavailable, "disable");
        assert.ok(widget.label.trim() && widget.label.length <= 12);
        assert.ok(width * w >= 130 && height * h >= 64, widget.label);
        buttons.push(widget.tap[0]);
      } else {
        assert.equal(widget.tap, undefined);
        if (widget.type === "frame") inspect(widget.widgets, width * w - 32, height * h - 52);
      }
    }
  }
  inspect(deck.widgets);
  return buttons;
}

test("small cards preserve the native theme and can only dispatch their own touch actions", () => {
  const cards = {
    radio: ["play_default", "pause", "resume", "stop", "previous", "status", "skip"],
    volume: [...steps, "quieter", "louder", "mute", "unmute"],
    presets: [...tuner, ...stationActions.slice(0, 4)],
    wilma: alertActions.slice(0, 4),
    timers: alertActions.slice(4),
    chatter: stationActions.slice(4)
  };
  assert.deepEqual(Object.values(cards).flat().sort(), [...actions].sort());
  for (const [key, expected] of Object.entries(cards)) {
    const card = JSON.parse(read("panels/" + key + "/panel.json"));
    assert.equal(card.id, "wingman-" + key);
    for (const override of ["look", "title_size", "icon_always", "frame", "colors"]) {
      assert.equal(card[override], undefined, key + " should inherit " + override);
    }
    assert.equal(card.note, "{plugins.wingman-controls.state." + key + "}");
    assert.ok(card.size[0] <= 7 && card.size[1] <= 5);
    if (key !== "volume") {
      assert.equal(card.widgets[0].text, "{plugins.wingman-controls.reply." + key + "}");
      assert.equal(card.widgets[0].tap, undefined);
    }
    assert.equal(card.tap, undefined);
    const actual = [];
    const rects = [];
    for (const widget of card.widgets) {
      for (const override of ["look", "size", "icon_always", "frame", "opacity", "font"]) {
        assert.equal(widget[override], undefined, key + " should inherit " + override);
      }
      const [x, y, w, h] = widget.rect;
      assert.ok(x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 1 && y + h <= 1);
      for (const [l, t, r, b] of rects)
        assert.ok(x >= r || y >= b || x + w <= l || y + h <= t, "overlap in " + key);
      rects.push([x, y, x + w, y + h]);
      if (widget.type === "button") {
        const name = widget.tap[0].command;
        assert.deepEqual(widget.tap, [{ plugin: manifest.id, command: name }]);
        assert.equal(widget.bind, "plugins.wingman-controls.available." + name);
        assert.equal(widget.unavailable, "disable");
        if (steps.includes(name)) {
          assert.equal(widget.label, name.slice(6) + "%");
          assert.deepEqual(widget.on, ["true"]);
        } else if (widget.icon.startsWith("wm-")) {
          assert.match(card.icons[widget.icon], /^<svg .*fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="[0-9A-Z .]+"\/><\/svg>$/);
        }
        actual.push(name);
      } else if (widget.type === "bar") {
        assert.equal(widget.tap, undefined);
        assert.equal(widget.unavailable, "hide");
        assert.equal(widget.bind, "plugins.wingman-controls.meter." +
          ({timers: "timer", presets: "tune", volume: "volume"})[key]);
      }
    }
    assert.deepEqual(actual, expected);
    for (const name of actions) {
      const app = start();
      app.open(); app.receive(ready);
      app.tap(name, {}, card.id);
      assert.equal(app.sent.length, Number(expected.includes(name) && name !== "station_tune"));
      if (app.sent.length) {
        assert.equal(app.screen["state." + key], "WAITING");
        app.receive(reply);
        assert.equal(app.screen["reply." + key], reply.text);
      }
    }
  }
});

test("browsing enables a single Tune only on the current choice on that link", () => {
  const app = start(), card = "wingman-presets";
  app.open(); app.receive(ready);
  const tune = () => app.tap("station_tune", {}, card);
  const browse = () => app.tap("station_next", {}, card);
  tune();
  assert.equal(app.sent.length, 0);
  assert.equal(app.screen["available.station_tune"], null);
  browse();
  app.receive({ ...reply, text: "1/3  Signal, Radio" });
  assert.equal(app.screen["available.station_tune"], true);
  app.tap("station_tune", { name: "Another" }, card);
  assert.equal(app.sent.length, 1);
  tune();
  assert.equal(app.sent[1].action, "station_tune");
  app.advance(9000);
  assert.equal(app.screen["state.presets"], "WAITING");
  app.receive({ ...reply, seq: 2, text: "Playing: Signal, Radio" });
  tune();
  assert.equal(app.sent.length, 2);
  browse(); app.receive({ ...reply, seq: 3, text: "2/3  Spectrum" });
  app.advance(20000);
  tune();
  assert.equal(app.sent.length, 3);
  browse(); app.receive({ ...reply, seq: 4, text: "3/3  HCN Radio" });
  app.close(); app.open(2); app.receive(ready, 2);
  tune();
  assert.equal(app.sent.length, 4);
  browse(); app.receive({ ...reply, seq: 1, text: "Update SC Radio to 0.2.6" }, 2);
  tune();
  assert.equal(app.sent.length, 5);
});

test("only a fresh numeric timer receipt counts down, without polling or announcing completion", () => {
  const app = start();
  app.open(); app.receive(ready);
  app.tap("timers_status", {}, "wingman-timers");
  app.receive({ ...reply, text: "Timers: 1  Next 00:00:04" });
  app.advance(1300);
  assert.equal(app.screen["reply.timers"], "Timers: 1  Next 00:00:03");
  app.advance(2700);
  assert.equal(app.screen["reply.timers"], "Flight reminders");
  assert.equal(app.sent.length, 1);
});

test("the original Radio tab stays radio-only, even with a previously installed layout", () => {
  assert.equal(panel.icon, "radio");
  assert.equal(panel.title, "SC RADIO");
  assert.doesNotMatch(JSON.stringify(panel), /wilma|timer/i);
  assert.equal(stations.icon, "disc");
  const app = start();
  app.open(); app.receive(ready);
  for (const action of ["timers_status", "wilma_status"]) app.tap(action);
  assert.equal(app.sent.length, 0);
  app.tap("timers_status", {}, alerts.id);
  app.receive({ ...reply, text: "Timers: 0" });
  assert.equal(app.screen["reply.alerts"], "Timers: 0");
  assert.doesNotMatch(app.screen["reply.controls"], /Timers/);
  assert.doesNotMatch(app.screen["reply.stations"], /Timers/);
});

test("the timer result stays on its own card, expires once and clears on reconnect", () => {
  const app = start();
  app.open(); app.receive({ ...ready, enabled: ["timers_status", "status"] });
  assert.equal(app.screen["state.wilma"], "OFF");
  assert.equal(app.screen["state.radio"], "READY");
  app.tap("timers_status", {}, "wingman-timers");
  assert.equal(app.screen["state.radio"], "BUSY");
  app.receive({ ...reply, text: "Timers: 2" });
  assert.equal(app.screen["reply.timers"], "Timers: 2");
  for (const k of ["controls", "alerts", "radio", "stations", "wilma", "chatter"])
    assert.notEqual(app.screen["reply." + k], "Timers: 2");
  app.advance(20000);
  assert.notEqual(app.screen["reply.timers"], "Timers: 2");
  const size = app.screens.length;
  app.advance(50000); assert.equal(app.screens.length, size);
  app.tap("status", {}, "wingman-radio");
  app.receive({ ...reply, seq: 2, text: "Radio: action unconfirmed" });
  assert.equal(app.screen["state.radio"], "CHECK");
  app.open(2);
  assert.equal(app.screen["state.radio"], "CONNECTING");
  assert.doesNotMatch(app.screen["reply.radio"], /unconfirmed/);
});

test("an unrelated control preserves a receipt but a competing deck invalidates it", () => {
  const app = start();
  app.open(); app.receive(ready);
  app.tap("timers_status", {}, "wingman-timers");
  app.receive({ ...reply, text: "Timers: 0" });
  app.advance(8000);
  app.tap("status", {}, "wingman-radio");
  app.receive({ ...reply, seq: 2, text: "Radio: idle" });
  assert.equal(app.screen["reply.timers"], "Timers: 0");
  app.tap("timer_5", {}, alerts.id);
  assert.notEqual(app.screen["reply.timers"], "Timers: 0");
  app.receive({ ...reply, seq: 3, text: "Timer: 5 minutes set" });
  assert.equal(app.screen["reply.alerts"], "Timer: 5 minutes set");
  assert.equal(app.screen["reply.radio"], "Radio: idle");
  app.advance(20001);
  assert.notEqual(app.screen["reply.radio"], "Radio: idle");
  assert.notEqual(app.screen["reply.alerts"], "Timer: 5 minutes set");
  assert.equal(app.sent.length, 3);
});

test("each native button sends one fixed request and locks both decks until the reply", () => {
  const app = start();
  app.open();
  app.receive(ready);
  let seq = 0;
  for (const [deck, allowed] of [[panel, controlActions], [alerts, alertActions], [stations, stationActions]]) {
    const buttons = inspectDeck(deck);
    assert.deepEqual(buttons.map(b => b.command).sort(), [...allowed].sort());
    for (const { command: action } of buttons) {
      // VerseMFD documents {} for a tap with no args and layout as the legacy panel alias.
      for (const fields of [{ args: {}, layout: deck.id }, {}]) {
        seq++;
        const event = { name: action, panel: deck.id, ...fields };
        app.advance(250);
        assert.equal(app.screen["available." + action], true);
        app.command(event);
        app.command(event);
        app.tap("stop");
        app.tap("timer_5", {}, alerts.id);
        assert.equal(app.screen.connection, "WAITING");
        assert.ok(actions.every(name => app.screen["available." + name] === null));
        assert.equal(app.sent.length, seq);
        assert.deepEqual(app.sent.at(-1), {
          t: "controls.tap", v: 1, session, seq, sentAt: 10000 + seq * 250, action
        });
        app.receive({ ...reply, seq, text: "Result " + seq });
        assert.equal(app.screen.connection, "READY");
        assert.equal(app.screen.status, "Result " + seq);
      }
    }
  }
  assert.ok(!JSON.stringify(app.screens).includes(session));
});

test("a valid action still requires its own panel and no arguments", () => {
  const app = start();
  app.open();
  app.receive(ready);
  for (const source of ["module", "key", "dial", "some-other-panel", "toString", "__proto__", [panel.id]]) {
    app.tap("pause", {}, source);
  }
  for (const args of [{ path: "/music" }, { minutes: 10 }, [], null, "", false, 0]) {
    app.tap("pause", args);
    app.tap("timer_5", args, alerts.id);
  }
  app.command({ name: "pause", layout: panel.id });
  app.command({ name: "pause", panel: panel.id, layout: alerts.id, args: {} });
  for (const name of alertActions.filter(name => !controlActions.includes(name))) app.tap(name);
  for (const name of controlActions.filter(name => !alertActions.includes(name))) app.tap(name, {}, alerts.id);
  for (const name of stationActions) {
    app.tap(name, {}, panel.id);
    app.tap(name, {}, alerts.id);
    app.tap(name, { name: "Other station" }, stations.id);
  }
  assert.deepEqual(app.sent, []);
});

test("rejects foreign links, malformed ready messages and commands outside the advertised subset", () => {
  const app = start();
  for (const args of [[1, false], [1, true, "Other app"], ["1"], [1, 1]]) {
    app.open(...args);
    app.receive(ready, args[0]);
    app.tap("pause");
    assert.equal(app.screen.connection, "OFFLINE");
  }
  app.open();
  for (const data of [
    null, "controls.ready", { ...ready, v: "1" }, { ...ready, extra: true },
    { ...ready, session: session.toUpperCase() }, { ...ready, session: session + "\n" },
    { ...ready, enabled: ["pause", "pause"] }, { ...ready, enabled: ["pause", "run"] },
    { ...ready, enabled: "pause" }
  ]) app.receive(data);
  app.tap("pause");
  assert.equal(app.screen.connection, "CONNECTING");
  app.receive({ ...ready, enabled: ["pause"] });
  app.receive(ready);
  assert.equal(app.screen["available.stop"], null);
  app.tap("timer_5", {}, alerts.id);
  for (const name of ["stop", "PAUSE", "pause ", "toString", "play_url"]) app.tap(name);
  assert.deepEqual(app.sent, []);
  app.tap("pause");
  assert.equal(app.sent.length, 1);
});

test("results must match the pending request and contain only short safe display text", () => {
  const app = start();
  app.open();
  app.receive(ready);
  app.tap("pause");
  const before = app.screens.length;
  for (const changes of [
    { v: 2 }, { seq: "1" }, { seq: 2 }, { session: "f".repeat(32) }, { url: "private" },
    ...["", "  ", "\n", "Paused\n", "a".repeat(73), "é", "https://example.org", "C:\\music",
      "{plugins.other.value}", session, 12].map(text => ({ text }))
  ]) app.receive({ ...reply, ...changes });
  assert.equal(app.screens.length, before);
  app.receive({ ...reply, text: "A".repeat(72) });
  app.receive(reply);
  assert.equal(app.screen.status, "A".repeat(72));
});

test("replacements and disconnects forget the old result, pending tap and enabled set", () => {
  const app = start();
  app.open();
  app.receive(ready);
  app.tap("pause");
  app.receive(reply);
  app.open(2);
  assert.notEqual(app.screen.status, reply.text);
  app.close(1);
  app.receive(ready, 1);
  app.tap("stop");
  assert.equal(app.sent.length, 1);
  app.receive({ ...ready, session: "a".repeat(32), enabled: ["stop"] }, 2);
  app.tap("stop");
  assert.equal(app.sent[1].seq, 1);
  app.receive(reply, 1);
  app.receive(reply, 2);
  assert.equal(app.screen.connection, "WAITING");
  app.close(2);
  app.advance(10000);
  app.tap("stop");
  assert.equal(app.screen.connection, "OFFLINE");
  assert.equal(app.screen["available.stop"], null);
  assert.equal(app.sent.length, 2);
});

test("a timeout unlocks the panel without sending, replaying or accepting a late reply", () => {
  for (const tick of [true, false]) {
    const app = start();
    app.open();
    app.receive(ready);
    app.tap("pause");
    app.advance(7999);
    app.tap("stop");
    assert.equal(app.screen.connection, "WAITING");
    app.advance(1, tick);
    app.receive(reply);
    assert.match(app.screen.status, /No reply/);
    app.advance(30000);
    assert.equal(app.sent.length, 1);
    app.tap("status");
    app.receive(reply);
    assert.equal(app.screen.connection, "WAITING");
    assert.equal(app.sent[1].seq, 2);
    app.receive({ ...reply, seq: 2, text: "Playing" });
    assert.equal(app.screen.status, "Playing");
  }
});

test("a failed or uncertain send never repeats and requires a new connection", () => {
  for (const send of [() => false, () => { throw new Error("unknown delivery"); }]) {
    const app = start(send);
    app.open();
    app.receive(ready);
    app.tap("pause");
    app.receive(ready);
    app.advance(9000);
    app.tap("pause");
    assert.equal(app.screen.connection, "OFFLINE");
    assert.equal(app.sent.length, 1);
  }
});

const live = (source, value, seq = 1, at = 10000) =>
  ({ t: "controls.live", v: 1, session, seq, at, source, value });

test("standby means armed without a game, never a current reading", () => {
  const app = start();
  app.open(); app.receive(ready);
  app.receive(live("wilma", {state: "standby", muted: false, warning: null}));
  assert.equal(app.screen["state.watch"], "STANDBY");
  assert.equal(app.screen["reply.watch"], "Waiting for game");
  assert.equal(app.screen["warning.ship"], null);
});

test("current warnings drive native lights while muted and clear before a stale heartbeat", () => {
  const card = JSON.parse(read("panels/watch/panel.json"));
  const lamps = card.widgets[1];
  assert.equal(lamps.type, "lamps");
  assert.equal(lamps.items.length, 6);
  assert.ok(lamps.items.every(i => manifest.values.some(v => i.bind === "plugins.wingman-controls." + v.path)));
  assert.ok(card.widgets.every(w => w.tap === undefined));
  const app = start();
  app.open(); app.receive(ready);
  const warning = { key: "smoke", rank: 2, ttl_ms: 500 };
  const muted = { state: "watching", muted: true, warning };
  app.receive(live("wilma", muted));
  assert.equal(app.screen["reply.watch"], "Smoke");
  assert.equal(app.screen["state.watch"], "WARNING");
  assert.equal(app.screen["warning.ship"], "danger");
  assert.equal(app.screen["warning.pilot"], "off");
  const n = app.screens.length;
  app.advance(200);
  app.receive(live("wilma", muted, 2, 10000));
  assert.equal(app.screens.length, n);
  app.advance(300);
  assert.equal(app.screen["warning.ship"], "off");
  assert.equal(app.screen["state.wilma"], "MUTED");
  app.receive(live("wilma", muted, 1, 10500));
  assert.equal(app.screen["warning.ship"], "off");
  app.receive(live("wilma", { ...muted, warning: { ...warning, key: "missile", rank: 3 } }, 3, 10500));
  assert.equal(app.screen["warning.threat"], "urgent");
  app.receive(live("wilma", {...muted, warning: null}, 4, 10500));
  assert.equal(app.screen["warning.threat"], "off");
  app.advance(7001);
  assert.equal(app.screen["warning.threat"], null);
  assert.equal(app.screen["state.watch"], "NO DATA");
  assert.deepEqual(app.sent, []);
});

test("voice-side radio and timer changes redraw without disturbing a selection or replaying taps", () => {
  const app = start();
  app.open(); app.receive(ready);
  const playing = { state: "playing", muted: false, volume: 39, station: "The Base" };
  app.receive(live("radio", playing));
  app.receive(live("timers", "Timers: 2  Next 00:01:02"));
  assert.equal(app.screen["reply.radio"], "The Base");
  assert.equal(app.screen["reply.volume"], "39%");
  assert.equal(app.sent.length, 0);
  app.advance(2000);
  assert.equal(app.screen["reply.timers"], "Timers: 2  Next 00:01:00");
  app.tap("station_next", {}, "wingman-presets");
  app.receive({ ...reply, text: "2/6  HCN Radio" });
  app.receive(live("radio", {...playing, state: "paused", volume: 47}, 2, 12000));
  assert.equal(app.screen["state.radio"], "PAUSED");
  assert.equal(app.screen["reply.volume"], "47%");
  assert.equal(app.screen["reply.presets"], "2/6  HCN Radio");
  app.receive(live("radio", {...playing, station: "http://private.example"}, 3, 12000));
  assert.doesNotMatch(JSON.stringify(app.screen), /private/);
  app.advance(20100);
  assert.equal(app.screen["available.station_tune"], null);
  assert.notEqual(app.screen["reply.presets"], "2/6  HCN Radio");
  app.close();
  assert.equal(app.screen["state.watch"], "OFFLINE");
  assert.equal(app.sent.length, 1);
});

test("unsupported, old-session and stale statuses never light the display", () => {
  const app = start();
  app.open(); app.receive(ready);
  const warning = { key: "fire", rank: 2, ttl_ms: 400 };
  const value = { state: "watching", muted: false, warning };
  for (const packet of [
    { ...live("wilma", value), session: "a".repeat(32) },
    live("wilma", value, 1, 9400), live("wilma", value, 2, 11200),
    live("wilma", {...value, state: "stopped"}, 3),
    live("wilma", {...value, warning: {...warning, key: "__proto__"}}, 4),
    live("wilma", {...value, warning: {...warning, ttl_ms: 3500}}, 5),
  ]) {
    app.receive(packet);
    assert.notEqual(app.screen["warning.ship"], "danger");
  }
  assert.equal(app.sent.length, 0);
});

test("level keys report confirmed settings only and retain fine adjustment", () => {
  const app = start(), card = "wingman-volume";
  app.open(); app.receive(ready);
  const playing = {state: "playing", muted: false, volume: 37, station: "The Base"};
  app.receive(live("radio", playing));
  assert.equal(app.screen["meter.volume"], 37);
  assert.equal(app.screen["state.volume"], "37%");
  assert.equal(app.screen["available.level_40"], false);
  app.tap("level_40", { percent: 90 }, card);
  app.tap("level_100", {}, card);
  app.tap("level_40", {}, "wingman-radio");
  assert.equal(app.sent.length, 0);
  app.tap("level_40", {}, card);
  assert.equal(app.sent.length, 1);
  assert.equal(app.screen["available.level_40"], null);
  app.receive({...reply, text: "Radio: volume 40%"});
  assert.equal(app.screen["meter.volume"], 37);
  app.receive(live("radio", {...playing, volume: 40, muted: true}, 2));
  assert.equal(app.screen["meter.volume"], 40);
  assert.equal(app.screen["state.volume"], "MUTED 40%");
  assert.equal(app.screen["available.level_40"], true);
  assert.equal(app.screen["available.level_60"], false);
  app.advance(7000);
  assert.equal(app.screen["meter.volume"], null);
  assert.equal(app.screen["available.level_40"], false);
  app.close();
  assert.equal(app.screen["available.level_40"], null);
});

test("countdown strips follow the station selection and only the last minute of a live timer", () => {
  const app = start();
  app.open(); app.receive(ready);
  app.receive(live("timers", "Timers: 1  Next 00:01:01"));
  assert.equal(app.screen["meter.timer"], null);
  app.tap("station_next", {}, "wingman-presets");
  app.receive({...reply, text: "1/3  Signal"});
  assert.equal(app.screen["state.presets"], "TUNE 20s");
  app.advance(1000);
  assert.equal(app.screen["meter.tune"], 19);
  assert.equal(app.screen["meter.timer"], 60);
  const after = app.screens.length;
  app.advance(25);
  assert.equal(app.screens.length, after);
  app.advance(5975);
  assert.equal(app.screen["meter.timer"], null);
  assert.equal(app.screen["meter.tune"], 13);
  app.advance(13000);
  assert.equal(app.screen["meter.tune"], null);
  assert.equal(app.screen["available.station_tune"], null);
  assert.equal(app.sent.length, 1);
});

test("changing the volume preserves the browsed station only until its original deadline", () => {
  const app = start();
  app.open(); app.receive(ready);
  app.tap("station_next", {}, "wingman-presets");
  app.receive({...reply, text: "2/6  Signal"});
  app.advance(6000);
  app.tap("level_20", {}, "wingman-volume");
  app.receive({...reply, seq: 2, text: "Radio: volume 20%"});
  assert.equal(app.screen["meter.tune"], 14);
  assert.equal(app.screen["reply.presets"], "2/6  Signal");
  app.advance(14000);
  app.tap("station_tune", {}, "wingman-presets");
  assert.equal(app.sent.length, 2);
  assert.equal(app.screen["meter.tune"], null);
});

test("one compact radio inherits the theme and keeps transport, browsing and volume together", () => {
  const card = JSON.parse(read("panels/audio/panel.json"));
  assert.equal(card.id, "wingman-audio");
  assert.deepEqual(card.size, [16, 3]);
  assert.equal(card.tap, undefined);
  const rects = [], actual = [];
  for (const widget of card.widgets) {
    for (const key of ["look", "size", "font", "opacity", "frame", "colors", "icon_always"])
      assert.equal(widget[key], undefined);
    const [x,y,w,h] = widget.rect;
    assert.ok(x >= 0 && y >= 0 && w > 0 && h > 0 && x+w <= 1 && y+h <= 1);
    for (const [l,t,r,b] of rects)
      assert.ok(x >= r || y >= b || x+w <= l || y+h <= t, "overlap " + widget.label);
    rects.push([x,y,x+w,y+h]);
    if (!widget.tap) continue;
    const action = widget.tap[0].command;
    actual.push(action);
    assert.deepEqual(widget.tap, [{plugin:manifest.id,command:action}]);
    assert.equal(widget.bind, "plugins.wingman-controls.available." + action);
    assert.equal(widget.unavailable, "disable");
  }
  assert.deepEqual(actual.sort(), [...controlActions.filter(x => x !== "status"), ...tuner, ...steps, "personal_playlist"].sort());
  for (const action of actions) {
    const app = start();
    app.open(); app.receive(ready); app.tap(action, {}, card.id);
    assert.equal(app.sent.length, Number(actual.includes(action) && action !== "station_tune"));
  }
});

test("a volume change keeps the named preview and original deadline, with no blind Tune", () => {
  const app = start(), panel = "wingman-audio";
  app.open(); app.receive(ready);
  app.tap("station_next", {}, panel);
  app.receive({...reply, text:"33/33  Étoile FM"});
  assert.equal(app.screen["reply.audio"], "33/33  Étoile FM");
  assert.match(app.screen["reply.song"], /PREVIEW/);
  app.advance(8000);
  app.tap("level_20", {}, panel);
  app.receive({...reply, seq:2, text:"Radio: volume 20%"});
  assert.equal(app.screen["reply.audio"], "33/33  Étoile FM");
  assert.equal(app.screen["meter.tune"], 12);
  app.advance(12000);
  app.tap("station_tune", {}, panel);
  assert.equal(app.sent.length, 2);
  assert.ok(!app.screen["reply.audio"].includes("Étoile"));
  app.tap("station_prev", {}, panel);
  app.receive({...reply, seq:3, text:"1/33  夜航"});
  app.tap("station_tune", {}, panel);
  assert.deepEqual(app.sent.map(v=>v.action), ["station_next", "level_20", "station_prev", "station_tune"]);
  assert.equal(app.screen["meter.tune"], null);
});

test("song scrolls locally after a pause, survives heartbeats, resets on change and expires", () => {
  const app = start();
  app.open(); app.receive(ready);
  const song = "Low Orbit — Signal from the edge of the system";
  const playing = {state:"playing", volume:50, muted:false, station:"Radio 104.7", song};
  app.receive(live("radio",playing));
  assert.equal(app.screen["reply.audio"], playing.station);
  assert.equal(app.screen["reply.song"], song.slice(0,28));
  app.advance(1500);
  assert.equal(app.screen["reply.song"], song.slice(0,28));
  app.advance(100);
  assert.equal(app.screen["reply.song"], song.slice(1,29));
  app.receive(live("radio",playing,2,11600));
  app.advance(250);
  assert.equal(app.screen["reply.song"], song.slice(2,30));
  app.receive(live("radio",{...playing, song:"Small Song"},3,11850));
  assert.equal(app.screen["reply.song"], "Small Song");
  app.receive(live("radio",{...playing, song:"https://private.local"},4,11850));
  assert.equal(app.screen["reply.song"], "Small Song");
  app.receive(live("radio",{...playing, state:"paused"},5,11850));
  app.advance(4000);
  assert.equal(app.screen["reply.song"], song);
  app.advance(3000);
  assert.equal(app.screen["reply.song"], "");
  assert.equal(app.screen["state.radio"], "NO DATA");
  assert.equal(app.sent.length, 0);
});
