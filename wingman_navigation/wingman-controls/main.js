// SPDX-License-Identifier: GPL-3.0-only
(function () {
  "use strict";

  var decks = {
    "wingman-controls-deck": [
      "play_default", "pause", "resume", "stop", "previous", "skip",
      "mute", "unmute", "quieter", "louder", "status", "wilma_status", "timers_status"
    ],
    "wingman-alerts-deck": [
      "wilma_status", "wilma_last", "wilma_mute", "wilma_unmute",
      "timers_status", "timer_5", "timer_15"
    ],
    "wingman-stations-deck": [
      "station_the_base", "station_hcn", "station_star_citizen", "personal_playlist",
      "chatter_status", "chatter_off", "chatter_on"
    ]
  };
  var actions = Array.from(new Set(Object.values(decks).flat()));
  var connection = null;
  var session = null;
  var enabled = [];
  var sequence = 0;
  var pending = null;

  function display(state, text) {
    var values = { connection: state, status: text };
    actions.forEach(function (action) {
      // A missing binding disables its native button, including during a request.
      values["available." + action] = state === "READY" && enabled.indexOf(action) >= 0
        ? true : null;
    });
    vmfd.publish(values);
  }

  function reset(id) {
    connection = id;
    session = null;
    enabled = [];
    sequence = 0;
    pending = null;
    if (id === null) display("OFFLINE", "Open Wingman to connect.");
    else display("CONNECTING", "Waiting for Wingman.");
  }

  function fields(data, names) {
    return data !== null && typeof data === "object" && !Array.isArray(data) &&
      Object.keys(data).length === names.length && names.every(function (name) {
        return Object.prototype.hasOwnProperty.call(data, name);
      });
  }

  function ready(data) {
    if (session !== null || !fields(data, ["t", "v", "session", "enabled"]) ||
        typeof data.session !== "string" || !/^[0-9a-f]{32}$/.test(data.session) ||
        !Array.isArray(data.enabled) || data.enabled.length > actions.length) return;
    for (var i = 0; i < data.enabled.length; i++) {
      var action = data.enabled[i];
      if (actions.indexOf(action) < 0 || data.enabled.indexOf(action) !== i) return;
    }
    session = data.session;
    enabled = data.enabled.slice();
    display("READY", enabled.length ? "Choose a control." : "No controls enabled.");
  }

  function expire() {
    if (pending === null) return;
    var age = Date.now() - pending.started;
    if (age >= 0 && age < 8000) return;
    pending = null;
    display("READY", "No reply. Check Wingman before trying again.");
  }

  function result(data) {
    expire();
    if (!pending || !fields(data, ["t", "v", "session", "seq", "text"]) ||
        data.session !== session || data.seq !== pending.seq ||
        typeof data.text !== "string" || !/^[\x20-\x7e]{1,72}$/.test(data.text) ||
        !data.text.trim() || /[<>{}\\]|:\/\/|(?:^|\s)\/\w|\b[0-9a-f]{32}\b/i.test(data.text)) return;
    pending = null;
    display("READY", data.text);
  }

  vmfd.onLink(function (event) {
    if (event.type === "open") {
      // A replacement link takes over without a close for its predecessor.
      var accepted = event.local === true && Number.isSafeInteger(event.id) &&
        event.hello && event.hello.app === "Wingman Controls";
      reset(accepted ? event.id : null);
      return;
    }
    if (connection === null || event.id !== connection) return;
    if (event.type === "close") {
      reset(null);
      return;
    }
    var data = event.data;
    if (event.type !== "message" || !data || data.v !== 1) return;
    if (data.t === "controls.ready") ready(data);
    else if (data.t === "controls.result") result(data);
  });

  vmfd.onCommand(function (command) {
    // Native taps identify their panel and normally supply {} for omitted args.
    if (!session || pending || !command || typeof command.panel !== "string" ||
        !Object.prototype.hasOwnProperty.call(decks, command.panel) ||
        (command.layout !== undefined && command.layout !== command.panel) ||
        decks[command.panel].indexOf(command.name) < 0 || enabled.indexOf(command.name) < 0 ||
        (command.args !== undefined && !fields(command.args, [])) ||
        !Number.isSafeInteger(sequence + 1)) return;
    pending = { seq: ++sequence, started: Date.now() };
    display("WAITING", "Waiting for Wingman.");
    try {
      if (vmfd.link.send({
        t: "controls.tap", v: 1, session: session, seq: sequence,
        sentAt: pending.started, action: command.name
      }) === false) reset(null);
    } catch (_) {
      // Delivery is uncertain. Drop the session and never replay a tap.
      reset(null);
    }
  });

  // VerseMFD supplies the clock callback. No polling, deferred taps or retries.
  vmfd.onTick(expire);
  reset(null);
})();
