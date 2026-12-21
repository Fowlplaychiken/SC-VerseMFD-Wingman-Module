// SPDX-License-Identifier: GPL-3.0-only
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const root = path.join(__dirname, "../wingman_navigation/wingman-flight");
const manifest = JSON.parse(fs.readFileSync(path.join(root, "module.json"), "utf8"));
const paths = [
  "game.state", "game.menu_open", "actor.state.crew_role", "actor.state.locomotion",
  "vehicle.state.type", "vehicle.state.quantum_travel.state",
  "vehicle.state.flight.state.is_landed", "vehicle.state.flight.instruments.radar_altitude",
  "vehicle.state.flight.instruments.altitude"
];
const valid = Object.fromEntries(paths.map((key, i) => [key,
  ["IN_GAME", false, "PILOT", "SEATED", "SPACESHIP", "IDLE", false, 120, 420][i]]));

function start() {
  let now = 10000, status = {
    game: { running: true }, telemetry: { source: "local", connected: true, live: true }
  };
  let onLink, onState, onTick, onApp, onShutdown;
  const sent = [], subscriptions = [];
  let statusReads = 0, sendResult = true, subscribeResult = true;
  const vmfd = {
    app: { status() { statusReads++; return status; } },
    subscribe(p, hz) { subscriptions.push([Array.from(p), hz]); return subscribeResult; },
    onLink(f) { onLink = f; }, onState(f) { onState = f; },
    onTick(f) { onTick = f; }, onApp(f) { onApp = f; }, onShutdown(f) { onShutdown = f; },
    link: { send(data) { sent.push(JSON.parse(JSON.stringify(data))); return sendResult; } }
  };
  class Clock extends Date { static now() { return now; } }
  vm.runInNewContext(fs.readFileSync(path.join(root, manifest.run.script), "utf8"), { vmfd, Date: Clock });
  return {
    sent, subscriptions, reads: () => statusReads,
    open(id, local = true, app = "Wingman Flight") { onLink({ type: "open", id, local, hello: { app } }); },
    close(id) { onLink({ type: "close", id }); }, update(data) { onState(data); },
    tick(ms = 0) { now += ms; onTick(); }, app(s) { status = s; onApp(s); },
    shutdown() { onShutdown(); }, sendResult(v) { sendResult = v; },
    subscribeResult(v) { subscribeResult = v; }
  };
}

test("manifest requests only scoped game fields and the local link", () => {
  assert.equal(manifest.id, "wingman-flight");
  assert.equal(manifest.name, "Wingman Flight");
  assert.equal(manifest.version, "0.1.0");
  assert.deepEqual(Object.keys(manifest.permissions).sort(), ["link", "telemetry"]);
  assert.equal(manifest.permissions.link, true);
  assert.deepEqual(manifest.permissions.telemetry, paths);
  assert.match(fs.readFileSync(path.join(root, manifest.icon), "utf8"), /^<svg\b/);
});

test("no subscription, status polling or output without an accepted local consumer", () => {
  const app = start();
  app.tick(2000); app.update(valid); app.open(1, false); app.open(2, true, "Other");
  app.tick(2000);
  assert.equal(app.reads(), 0);
  assert.deepEqual(app.subscriptions, []);
  assert.deepEqual(app.sent, []);
  app.open(3);
  assert.deepEqual(app.subscriptions, [[paths, 5]]);
  assert.deepEqual(app.sent[0], { t: "flight.state", v: 1, seq: 1, sentAt: 14000,
    seat: "unknown", travel: "unknown", airborne: null });
  app.update(valid);
  assert.deepEqual(app.sent[1], { t: "flight.state", v: 1, seq: 2, sentAt: 14000,
    seat: "pilot", travel: "normal", airborne: true });
  app.tick(999); assert.equal(app.sent.length, 2);
  app.tick(1); assert.equal(app.sent[2].seq, 3);
  app.close(3); const reads = app.reads(); app.tick(3000); app.update(valid);
  assert.equal(app.reads(), reads);
  assert.equal(app.sent.length, 3);
  assert.deepEqual(app.subscriptions.at(-1), [[], 1]);
});

test("replacements discard cached data and stale closes cannot affect the new link", () => {
  const app = start(); app.open(1); app.update(valid); app.open(2);
  assert.deepEqual(app.sent.at(-1), { t: "flight.state", v: 1, seq: 1, sentAt: 10000,
    seat: "unknown", travel: "unknown", airborne: null });
  app.close(1); app.update({ "game.state": "IN_GAME" });
  assert.equal(app.sent.at(-1).seat, "unknown");
  app.update(valid); assert.equal(app.sent.at(-1).seat, "pilot");
  app.open(4, false); const count = app.sent.length; app.tick(2000);
  assert.equal(app.sent.length, count);
});

test("disconnected, replay, menu and invalid values never retain pilot status", () => {
  const app = start(); app.open(1); app.update(valid);
  app.app({ game: { running: true }, telemetry: { source: "replay", connected: true, live: true } });
  assert.equal(app.sent.at(-1).seat, "unknown");
  assert.equal(app.sent.at(-1).airborne, null);
  app.update(valid); assert.equal(app.sent.at(-1).seat, "unknown");
  app.app({ game: { running: true }, telemetry: { source: "local", connected: true, live: true } });
  app.update(valid); assert.equal(app.sent.at(-1).seat, "pilot");
  app.update({ "game.menu_open": true });
  assert.equal(app.sent.at(-1).seat, "unknown");
  app.update({ "game.menu_open": false, "actor.state.crew_role": null });
  assert.equal(app.sent.at(-1).seat, "unknown");
  app.update({ ...valid, "actor.state.crew_role": "CREW" });
  assert.equal(app.sent.at(-1).seat, "other");
});

test("seat transitions require a fresh full snapshot", () => {
  const app = start(); app.open(1); app.update(valid);
  app.update({ [paths[3]]: "ON_FOOT" });
  assert.equal(app.sent.at(-1).seat, "unknown");
  app.update({ [paths[3]]: "SEATED" });
  assert.equal(app.sent.at(-1).seat, "unknown");
  app.update({ ...valid, [paths[2]]: "GUNNER" });
  assert.equal(app.sent.at(-1).seat, "other");
});

test("airborne requires bounded distinct altitudes and explicit not-landed", () => {
  const app = start(); app.open(1); app.update(valid);
  for (const [radar, altitude] of [[0, 420], [1000000, 420], [120, -100000],
    [120, 1000000], [120, 120], [null, 420], [120, "420"], [NaN, 420]]) {
    app.update({ [paths[7]]: radar, [paths[8]]: altitude });
    assert.equal(app.sent.at(-1).airborne, null);
  }
  app.update({ [paths[7]]: 120, [paths[8]]: 420, [paths[6]]: true });
  assert.equal(app.sent.at(-1).airborne, false);
  app.update({ [paths[5]]: "TRAVELING" });
  assert.equal(app.sent.at(-1).travel, "jump");
  assert.equal(app.sent.at(-1).airborne, null);
  app.update({ [paths[6]]: false }); assert.equal(app.sent.at(-1).airborne, true);
});

test("initial timeout, rejected subscription, send failure and shutdown fail closed", () => {
  const app = start(); app.open(1); app.tick(3000);
  assert.deepEqual(app.subscriptions.at(-1), [[], 1]);
  app.update(valid); assert.equal(app.sent.at(-1).seat, "unknown");
  app.close(1); app.subscribeResult(false); app.open(2);
  app.update(valid); assert.equal(app.sent.at(-1).seat, "unknown");
  app.close(2); app.subscribeResult(true); app.open(3); app.sendResult(false);
  app.update(valid); const reads = app.reads(); app.tick(3000);
  assert.equal(app.reads(), reads);
  app.sendResult(true); app.open(4); app.update(valid); app.shutdown();
  assert.equal(app.sent.at(-1).seat, "unknown");
  const count = app.sent.length; app.tick(3000); assert.equal(app.sent.length, count);
});
