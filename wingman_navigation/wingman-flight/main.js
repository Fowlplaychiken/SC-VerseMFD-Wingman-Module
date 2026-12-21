// SPDX-License-Identifier: GPL-3.0-only
(function () {
  "use strict";

  var paths = [
    "game.state", "game.menu_open", "actor.state.crew_role", "actor.state.locomotion",
    "vehicle.state.type", "vehicle.state.quantum_travel.state",
    "vehicle.state.flight.state.is_landed", "vehicle.state.flight.instruments.radar_altitude",
    "vehicle.state.flight.instruments.altitude"
  ];
  var connection = null;
  var subscribed = false;
  var values = {};
  var sequence = 0;
  var lastKey = null;
  var lastSent = 0;
  var started = 0;
  var blocked = false;
  var paused = false;
  var timeoutMs = 3000;

  function live() {
    try {
      var status = vmfd.app.status();
      return !!(status && status.game && status.game.running === true && status.telemetry &&
        status.telemetry.source === "local" && status.telemetry.connected === true &&
        status.telemetry.live === true);
    } catch (_) { return false; }
  }

  function unsubscribe() {
    if (subscribed) {
      try { vmfd.subscribe([], 1); } catch (_) { /* No further values are accepted. */ }
    }
    subscribed = false;
    values = {};
    started = 0;
    paused = false;
  }

  function clear() {
    unsubscribe();
    connection = null;
    sequence = 0;
    lastKey = null;
    lastSent = 0;
    blocked = false;
  }

  function begin(now) {
    values = {};
    started = now;
    try { subscribed = vmfd.subscribe(paths, 5) === true; } catch (_) { subscribed = false; }
    if (!subscribed) blocked = true;
  }

  function snapshot() {
    var unknown = { seat: "unknown", travel: "unknown", airborne: null };
    if (!subscribed || values[paths[0]] !== "IN_GAME" || values[paths[1]] !== false) return unknown;
    var role = values[paths[2]], locomotion = values[paths[3]], vehicle = values[paths[4]];
    var quantum = values[paths[5]], landed = values[paths[6]];
    var radar = values[paths[7]], altitude = values[paths[8]];
    var seat = "unknown", travel = "unknown", airborne = null;
    if (locomotion === "ON_FOOT" || locomotion === "EVA") seat = "other";
    else if (locomotion === "SEATED") {
      if (role === "GUNNER" || role === "CREW") seat = "other";
      else if (role === "PILOT" && vehicle === "SPACESHIP") seat = "pilot";
      else if (role === "PILOT" && ["GROUND", "GRAVLEV", "BOAT"].indexOf(vehicle) >= 0) seat = "other";
    }
    if (locomotion === "SEATED" && vehicle === "SPACESHIP") {
      if (quantum === "TRAVELING") travel = "jump";
      else if (["OFF", "IDLE", "ALIGNING", "COOLDOWN"].indexOf(quantum) >= 0) travel = "normal";
      if (landed === true && travel !== "jump") airborne = false;
      else if (landed === false && travel !== "unknown" &&
          Number.isFinite(radar) && radar > 0 && radar < 1000000 &&
          Number.isFinite(altitude) && altitude > -100000 && altitude < 1000000 &&
          altitude !== radar) airborne = true;
    }
    return { seat: seat, travel: travel, airborne: airborne };
  }

  function send(now, force) {
    if (connection === null) return;
    var state = snapshot();
    var key = JSON.stringify(state);
    if (!force && key === lastKey && now >= lastSent && now - lastSent < 1000) return;
    if (!Number.isSafeInteger(sequence + 1)) { clear(); return; }
    try {
      if (vmfd.link.send({ t: "flight.state", v: 1, seq: ++sequence, sentAt: now,
        seat: state.seat, travel: state.travel, airborne: state.airborne }) === false) {
        clear();
        return;
      }
    } catch (_) { clear(); return; }
    lastKey = key;
    lastSent = now;
  }

  function reconcile(now) {
    if (connection === null) return;
    if (!live()) {
      unsubscribe();
      blocked = false;
    } else if (!subscribed && !blocked) begin(now);
    if (subscribed && (now < started || (now - started >= timeoutMs &&
        !paths.every(function (path) { return Object.prototype.hasOwnProperty.call(values, path); })))) {
      unsubscribe();
      blocked = true;
    }
  }

  vmfd.onLink(function (event) {
    if (!event) return;
    if (event.type === "open") {
      // A new connection can replace the old one without a close event.
      clear();
      if (event.local !== true || !Number.isSafeInteger(event.id) || !event.hello ||
          event.hello.app !== "Wingman Flight") return;
      connection = event.id;
      var now = Date.now();
      reconcile(now);
      send(now, true);
    } else if (event.type === "close" && event.id === connection) clear();
  });

  vmfd.onState(function (changes) {
    if (connection === null || !subscribed) return;
    var now = Date.now();
    if (!live()) { reconcile(now); send(now, false); return; }
    if (!changes || typeof changes !== "object" || Array.isArray(changes)) {
      unsubscribe();
      blocked = true;
      send(now, false);
      return;
    }
    var previousMotion = values[paths[3]], previousVehicle = values[paths[4]];
    paths.forEach(function (path) {
      if (Object.prototype.hasOwnProperty.call(changes, path)) values[path] = changes[path];
    });
    // A menu/loading transition invalidates the previous actor and vehicle.
    // Request a new initial snapshot after returning to gameplay.
    if ((Object.prototype.hasOwnProperty.call(changes, paths[0]) && values[paths[0]] !== "IN_GAME") ||
        (Object.prototype.hasOwnProperty.call(changes, paths[1]) && values[paths[1]] !== false)) {
      paused = true;
    }
    if (paused) {
      if (values[paths[0]] === "IN_GAME" && values[paths[1]] === false) {
        unsubscribe();
        begin(now);
      } else {
        paths.slice(2).forEach(function (path) { delete values[path]; });
      }
    } else if ((previousMotion !== undefined && values[paths[3]] !== previousMotion) ||
        (previousVehicle !== undefined && values[paths[4]] !== previousVehicle)) {
      // Seat and vehicle changes may arrive in separate deltas. Start over
      // before combining values from different occupants.
      unsubscribe();
      begin(now);
    }
    send(now, false);
  });

  vmfd.onApp(function () {
    if (connection === null) return;
    var now = Date.now();
    reconcile(now);
    send(now, false);
  });

  // The SDK calls onTick at 10 Hz. With no local consumer it does no work.
  vmfd.onTick(function () {
    if (connection === null) return;
    var now = Date.now();
    reconcile(now);
    send(now, false);
  });
  vmfd.onShutdown(function () {
    if (connection !== null) { unsubscribe(); send(Date.now(), true); }
    clear();
  });
})();
