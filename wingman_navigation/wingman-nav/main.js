// SPDX-License-Identifier: GPL-3.0-only
(function () {
  "use strict";

  var prefix = "plugins.verseguide.";
  var panels = ["route", "guide", "card", "extra1", "extra2"];
  var nonceLimit = 16;
  var status = {
    "link.connected": "boolean",
    "telemetry.live": "boolean",
    "route.active": "boolean",
    "guide.state": ["off", "note", "steer"],
    "spot.active": "boolean",
    "sun.known": "boolean"
  };
  var groups = [
    {
      gate: "route.active",
      active: true,
      fields: {
        "route.stale": "boolean",
        "route.fix.time_ms": "number",
        "route.fix.uncertainty_m": "number",
        "route.arrived": "boolean",
        "route.heading_deg": "number",
        "route.heading_kind": ["constant", "initial"],
        "route.distance_m": "number"
      }
    },
    {
      gate: "guide.state",
      active: "steer",
      fields: {
        "guide.heading_deg": "number",
        "guide.bearing_deg": "number",
        "guide.turn_deg": "number",
        "guide.on_course": "boolean",
        "guide.distance_m": "number",
        "guide.below_m": "number",
        "guide.estimated": "boolean",
        "guide.drift_m": "number",
        "guide.warning": ["none", "too_low", "sink_rate", "pull_up"],
        "guide.arrived": "boolean",
        "guide.eta_s": "number"
      }
    },
    {
      gate: "spot.active",
      active: true,
      fields: {
        "spot.track_lost": "boolean",
        "spot.stale": "boolean",
        "spot.source": ["fix", "estimate"],
        "spot.fix_time_ms": "number"
      }
    },
    {
      gate: "sun.known",
      active: true,
      fields: {
        "sun.is_day": "boolean",
        "sun.rise_in_s": "number",
        "sun.set_in_s": "number"
      }
    }
  ];
  var overlays = panels.map(function (panel) {
    var gate = "overlay." + panel + ".available";
    var visible = "overlay." + panel + ".visible";
    var fields = {};
    status[gate] = "boolean";
    fields[visible] = "boolean";
    return { gate: gate, active: true, fields: fields };
  });
  groups = groups.concat(overlays);
  var fields = Object.assign({}, status);
  groups.forEach(function (group) {
    Object.assign(fields, group.fields);
  });
  var keys = Object.keys(fields);
  var latest = {};
  var connectionId = null;
  var controlUsed = false;
  var recentControlNonces = [];

  function owns(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function validValue(value, type) {
    if (Array.isArray(type)) return type.indexOf(value) >= 0;
    if (type === "number") return Number.isFinite(value);
    return typeof value === type;
  }

  function record(changes, key) {
    var path = prefix + key;
    if (!owns(changes, path)) return;
    var value = changes[path];
    if (validValue(value, fields[key])) {
      latest[key] = value;
    } else {
      delete latest[key];
    }
  }

  function copyKnown(values, source) {
    Object.keys(source).forEach(function (key) {
      if (owns(latest, key)) values[key] = latest[key];
    });
  }

  function snapshot() {
    var values = {};
    copyKnown(values, status);
    groups.forEach(function (group) {
      if (latest[group.gate] === group.active) copyKnown(values, group.fields);
    });
    return values;
  }

  vmfd.onState(function (changes) {
    // A missing source from VerseMFD is a null delta. A new upstream
    // connection must supply its own state before it can be shared.
    record(changes, "link.connected");
    if (latest["link.connected"] !== true) {
      latest = latest["link.connected"] === false ? { "link.connected": false } : {};
      return;
    }
    keys.forEach(function (key) {
      if (key !== "link.connected") record(changes, key);
    });
  });

  function validRequest(data) {
    if (!data || typeof data !== "object" || Array.isArray(data) ||
        !owns(data, "t") || !owns(data, "v") || !owns(data, "nonce") ||
        data.v !== 1 || typeof data.nonce !== "string" || data.nonce.length !== 32 ||
        !/^[0-9a-f]{32}$/.test(data.nonce)) return false;
    var size = Object.keys(data).length;
    if (data.t === "nav.display") {
      return size === 5 && owns(data, "panel") && owns(data, "visible") &&
        (panels.indexOf(data.panel) >= 0 || data.panel === "all") && typeof data.visible === "boolean";
    }
    return size === 3 && (data.t === "nav.read" || data.t === "nav.clear" || data.t === "nav.recall");
  }

  function control(data) {
    var used = controlUsed;
    controlUsed = true;
    if (recentControlNonces.indexOf(data.nonce) >= 0) return "refused";
    recentControlNonces.push(data.nonce);
    if (recentControlNonces.length > nonceLimit) recentControlNonces.shift();
    if (used) return "refused";
    if (latest["link.connected"] !== true) return "unavailable";

    var action;
    if (data.t === "nav.display") {
      var requested = data.panel === "all" ? panels : [data.panel];
      var enabled = false;
      var change = false;
      for (var i = 0; i < requested.length; i++) {
        var field = "overlay." + requested[i] + ".";
        if (!owns(latest, field + "available")) return "unavailable";
        if (latest[field + "available"] !== true) continue;
        enabled = true;
        if (latest[field + "visible"] !== data.visible) change = true;
      }
      if (!enabled) return "unavailable";
      if (!change) return "already";
      action = { plugin: "verseguide", command: "overlay.set",
        args: { panel: data.panel, visible: data.visible } };
    } else if (data.t === "nav.recall") {
      if (latest["overlay.card.available"] !== true) return "unavailable";
      action = { plugin: "verseguide", command: "card.show_last", args: {} };
    } else {
      if (latest["route.active"] !== true) return "unavailable";
      action = { plugin: "verseguide", command: "route.clear", args: {} };
    }

    // The receipt can report dispatch. Any change must come from later telemetry.
    var receipt;
    try {
      receipt = vmfd.run(action, "wingman-nav");
    } catch (error) {
      return "uncertain";
    }
    if (receipt && receipt.ran === 1 && receipt.refused === 0) return "sent";
    if (receipt && receipt.ran === 0 && receipt.refused === 1) return "refused";
    return "uncertain";
  }

  vmfd.onLink(function (event) {
    if (event.type === "open") {
      // VerseMFD replaces the previous link with no separate close event.
      connectionId = event.local === true && Number.isSafeInteger(event.id) &&
        event.hello && event.hello.app === "Wingman Navigation" ? event.id : null;
      controlUsed = false;
      return;
    }
    if (connectionId === null || event.id !== connectionId) return;
    if (event.type === "close") {
      connectionId = null;
      return;
    }
    if (event.type !== "message") return;
    var data = event.data;
    if (!validRequest(data)) return;
    if (data.t === "nav.read") {
      vmfd.link.send({ t: "nav.state", v: 1, controls: 2, nonce: data.nonce, values: snapshot() });
    } else {
      vmfd.link.send({ t: "nav.result", v: 1, nonce: data.nonce, status: control(data) });
    }
  });

  vmfd.subscribe(keys.map(function (key) { return prefix + key; }), 5);
})();
