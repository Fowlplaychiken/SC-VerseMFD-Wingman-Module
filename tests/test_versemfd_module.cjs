// SPDX-License-Identifier: GPL-3.0-only
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const root = path.join(__dirname, "../wingman_navigation/wingman-nav");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "module.json"), "utf8"));
const prefix = "plugins.verseguide.";
const approved = [
  "link.connected", "telemetry.live", "route.active", "route.stale", "route.fix.time_ms",
  "route.fix.uncertainty_m", "route.arrived", "route.heading_deg", "route.heading_kind",
  "route.distance_m", "guide.state", "guide.heading_deg", "guide.bearing_deg",
  "guide.turn_deg", "guide.on_course", "guide.distance_m", "guide.below_m",
  "guide.estimated", "guide.drift_m", "guide.warning", "guide.arrived", "guide.eta_s",
  "spot.active", "spot.track_lost", "spot.stale", "spot.source", "spot.fix_time_ms",
  "sun.known", "sun.is_day", "sun.rise_in_s", "sun.set_in_s",
  "overlay.route.visible", "overlay.route.available", "overlay.guide.visible", "overlay.guide.available",
  "overlay.card.visible", "overlay.card.available", "overlay.extra1.visible", "overlay.extra1.available",
  "overlay.extra2.visible", "overlay.extra2.available"
].map(key => prefix + key);
const request = { t: "nav.read", v: 1, nonce: "0123456789abcdef0123456789abcdef" };

function start(receipt = () => ({ ran: 1, refused: 0 })) {
  let onState;
  let onLink;
  const sent = [];
  const commands = [];
  const vmfd = Object.freeze({
    onState(callback) { onState = callback; },
    onLink(callback) { onLink = callback; },
    subscribe(paths, hz) {
      assert.deepEqual(Array.from(paths).sort(), [...approved].sort());
      assert.equal(hz, 5);
      return true;
    },
    run(action, tag) {
      commands.push(JSON.parse(JSON.stringify({ action, tag })));
      return receipt();
    },
    link: Object.freeze({ send(message) { sent.push(JSON.parse(JSON.stringify(message))); } })
  });
  vm.runInNewContext(fs.readFileSync(path.join(root, manifest.run.script), "utf8"), { vmfd });
  return {
    sent,
    commands,
    open(id, local = true, app = manifest.name) { onLink({ type: "open", id, local, hello: { app } }); },
    close(id) { onLink({ type: "close", id }); },
    read(id, data = request) { onLink({ type: "message", id, data }); },
    update(changes) {
      onState(Object.fromEntries(Object.entries(changes).map(([key, value]) => [prefix + key, value])));
    }
  };
}

test("requests only the exact VerseGuide paths, module actions and native local Link", () => {
  assert.deepEqual(Object.keys(manifest.permissions).sort(), ["actions", "link", "telemetry"]);
  assert.equal(manifest.permissions.actions, true);
  assert.equal(manifest.permissions.link, true);
  assert.deepEqual([...manifest.permissions.telemetry].sort(), [...approved].sort());
  assert.equal(manifest.id, "wingman-nav");
  assert.equal(manifest.name, "Wingman Navigation");
  assert.equal(manifest.contact, "unexpectedinquisition@gmail.com");
  assert.equal(manifest.version, "0.1.2");
  assert.match(fs.readFileSync(path.join(root, manifest.icon), "utf8"), /^<svg\b/);
  start();
});

test("replies once to an exact request from the current named local connection", () => {
  const app = start();
  app.read(1);
  app.open(1, false);
  app.read(1);
  app.open(2, true, "Other app");
  app.read(2);
  app.open(3);
  app.read(2);
  app.read(3, { ...request, t: "nav.write" });
  app.read(3, { ...request, v: "1" });
  app.read(3, { ...request, nonce: request.nonce.toUpperCase() });
  app.read(3, { ...request, nonce: request.nonce + "\n" });
  app.read(3, { ...request, extra: true });
  assert.deepEqual(app.sent, []);

  app.read(3);
  app.open(4, false);
  app.read(3);
  app.read(4);
  app.open(5);
  app.close(4);
  app.read(5);
  app.close(5);
  app.read(5);
  assert.deepEqual(app.sent, [
    { t: "nav.state", v: 1, controls: 2, nonce: request.nonce, values: {} },
    { t: "nav.state", v: 1, controls: 2, nonce: request.nonce, values: {} }
  ]);
});

test("filters and masks deltas, preserves current state across clients, and clears old origins", () => {
  const app = start();
  app.update({
    "link.connected": true, "telemetry.live": true,
    "guide.state": "steer", "guide.heading_deg": 0, "guide.on_course": false,
    "guide.warning": "pull_up", "route.active": true, "route.stale": true,
    "route.heading_kind": "initial", "route.distance_m": "40", "route.distance_text": "40 m",
    "route.to.name": "private", "spot.lat_deg": 5, "spot.active": true,
    "spot.source": "private", "spot.track_lost": false, "sun.known": true, "sun.rise_in_s": Infinity
  });
  app.open(1);
  assert.deepEqual(app.sent, []);
  app.read(1);
  const values = {
    "link.connected": true, "telemetry.live": true,
    "guide.state": "steer", "guide.heading_deg": 0, "guide.on_course": false,
    "guide.warning": "pull_up", "route.active": true, "route.stale": true,
    "route.heading_kind": "initial", "spot.active": true, "spot.track_lost": false, "sun.known": true
  };
  assert.deepEqual(app.sent.at(-1).values, values);

  app.close(1);
  app.open(2);
  app.read(2);
  assert.deepEqual(app.sent.at(-1).values, values);
  app.update({ "guide.state": "note", "route.active": false, "spot.active": false, "sun.known": null });
  app.read(2);
  assert.deepEqual(app.sent.at(-1).values, {
    "link.connected": true, "telemetry.live": true,
    "guide.state": "note", "route.active": false, "spot.active": false
  });
  app.update({ "guide.state": "steer", "guide.warning": null });
  app.read(2);
  assert.deepEqual(app.sent.at(-1).values, {
    "link.connected": true, "telemetry.live": true,
    "guide.state": "steer", "guide.heading_deg": 0, "guide.on_course": false,
    "route.active": false, "spot.active": false
  });

  app.update({ "link.connected": false, "guide.heading_deg": 99 });
  app.read(2);
  assert.deepEqual(app.sent.at(-1).values, { "link.connected": false });
  app.update({ "link.connected": true, "guide.state": "steer" });
  app.read(2);
  assert.deepEqual(app.sent.at(-1).values, { "link.connected": true, "guide.state": "steer" });
  app.update({ "link.connected": null });
  app.read(2);
  assert.deepEqual(app.sent.at(-1).values, {});
});

function controlRequest(t, serial, fields = {}) {
  return { t, v: 1, nonce: serial.toString(16).padStart(32, "0"), ...fields };
}

test("only the official grouped display and last location operations are forwarded", () => {
  const app = start();
  app.update({ "link.connected": true, "overlay.card.available": true,
    "overlay.card.visible": false, "overlay.route.available": true, "overlay.route.visible": true });
  function send(id, kind, fields={}) {
    app.open(id);
    app.read(id, controlRequest(kind, id, fields));
    return app.sent.at(-1).status;
  }
  const hide = { panel: "all", visible: false };
  assert.equal(send(1, "nav.display", hide), "unavailable");
  app.update({ "overlay.guide.available": false, "overlay.extra1.available": false,
               "overlay.extra2.available": false });
  assert.equal(send(2, "nav.display", hide), "sent");
  app.update({ "overlay.route.visible": false });
  assert.equal(send(3, "nav.display", hide), "already");
  assert.equal(send(4, "nav.recall"), "sent");
  app.update({ "overlay.card.available": false });
  assert.equal(send(5, "nav.recall"), "unavailable");
  assert.deepEqual(app.commands.map(item => item.action), [
    { plugin: "verseguide", command: "overlay.set", args: hide },
    { plugin: "verseguide", command: "card.show_last", args: {} }
  ]);
});

test("runs only the explicit fixed commands, at most one per named local connection", () => {
  const app = start();
  const display = controlRequest("nav.display", 1, { panel: "guide", visible: true });
  const clear = controlRequest("nav.clear", 2);
  app.update({
    "link.connected": true, "route.active": true,
    "overlay.guide.available": true, "overlay.guide.visible": false
  });
  app.open(1, false);
  app.read(1, display);
  app.open(2);
  app.read(1, display);
  app.read(2, { ...display, panel: "unknown" });
  app.read(2, { ...display, visible: "true" });
  app.read(2, { ...display, command: "fire" });
  app.read(2, { ...clear, keys: "x" });
  app.read(2, { ...clear, t: "nav.toggle" });
  assert.deepEqual(app.sent, []);
  assert.deepEqual(app.commands, []);

  app.read(2, display);
  assert.deepEqual(app.sent.at(-1), { t: "nav.result", v: 1, nonce: display.nonce, status: "sent" });
  app.read(2);
  assert.equal(app.sent.at(-1).values["overlay.guide.visible"], false);
  app.read(2, display);
  app.read(2, clear);
  assert.deepEqual(app.sent.slice(-2).map(message => message.status), ["refused", "refused"]);
  app.close(2);
  app.open(3);
  app.read(3, display);
  assert.equal(app.sent.at(-1).status, "refused");
  app.open(4);
  app.read(4, controlRequest("nav.clear", 3));
  assert.equal(app.sent.at(-1).status, "sent");
  assert.deepEqual(app.commands, [
    { tag: "wingman-nav", action: {
      plugin: "verseguide", command: "overlay.set", args: { panel: "guide", visible: true }
    } },
    { tag: "wingman-nav", action: {
      plugin: "verseguide", command: "route.clear", args: {}
    } }
  ]);
});

test("requires live source and action availability, and reports no-op and ambiguous dispatch honestly", () => {
  let receipt = () => ({ ran: 0, refused: 1 });
  const app = start(() => receipt());
  for (const [id, update, expected] of [
    [1, {}, "unavailable"],
    [2, { "link.connected": true, "overlay.card.available": false }, "unavailable"],
    [3, { "overlay.card.available": true, "overlay.card.visible": true }, "already"],
    [4, { "overlay.card.visible": false }, "refused"]
  ]) {
    app.update(update);
    app.open(id);
    app.read(id, controlRequest("nav.display", id, { panel: "card", visible: true }));
    assert.equal(app.sent.at(-1).status, expected);
  }
  assert.equal(app.commands.length, 1);

  app.open(5);
  app.read(5, controlRequest("nav.clear", 5));
  assert.equal(app.sent.at(-1).status, "unavailable");
  assert.equal(app.commands.length, 1);

  receipt = () => { throw new Error("receipt lost"); };
  app.update({ "route.active": true });
  app.open(6);
  const clear = controlRequest("nav.clear", 6);
  app.read(6, clear);
  assert.equal(app.sent.at(-1).status, "uncertain");
  app.open(7);
  app.read(7, clear);
  assert.equal(app.sent.at(-1).status, "refused");
  assert.equal(app.commands.length, 2);

  receipt = () => ({ ran: true, refused: false });
  app.open(8);
  app.read(8, controlRequest("nav.clear", 8));
  assert.equal(app.sent.at(-1).status, "uncertain");
  assert.equal(app.commands.length, 3);
});

test("remembers only the last 16 control nonces", () => {
  const app = start();
  app.update({ "link.connected": true, "route.active": true });
  for (let id = 1; id <= 17; id++) {
    app.open(id);
    app.read(id, controlRequest("nav.clear", id));
    assert.equal(app.sent.at(-1).status, "sent");
  }
  app.open(18);
  app.read(18, controlRequest("nav.clear", 2));
  assert.equal(app.sent.at(-1).status, "refused");
  app.open(19);
  app.read(19, controlRequest("nav.clear", 1));
  assert.equal(app.sent.at(-1).status, "sent");
  assert.equal(app.commands.length, 18);
});
