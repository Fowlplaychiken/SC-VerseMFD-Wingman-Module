// SPDX-License-Identifier: GPL-3.0-only
(function () {
  "use strict";

  var decks = {
    "wingman-controls-deck": [
      "play_default", "pause", "resume", "stop", "previous", "skip",
      "mute", "unmute", "quieter", "louder", "status"
    ],
    "wingman-alerts-deck": [
      "wilma_status", "wilma_last", "wilma_mute", "wilma_unmute",
      "timers_status", "timer_5", "timer_15"
    ],
    "wingman-stations-deck": [
      "station_the_base", "station_hcn", "station_star_citizen", "personal_playlist",
      "chatter_status", "chatter_off", "chatter_on"
    ],
    "wingman-radio": ["play_default", "pause", "resume", "stop", "previous", "status", "skip"],
    "wingman-volume": ["quieter", "louder", "mute", "unmute"],
    "wingman-presets": ["station_the_base", "station_hcn", "station_star_citizen", "personal_playlist"],
    "wingman-wilma": ["wilma_status", "wilma_last", "wilma_mute", "wilma_unmute"],
    "wingman-timers": ["timers_status", "timer_5", "timer_15"],
    "wingman-chatter": ["chatter_status", "chatter_off", "chatter_on"]
  };
  // A shared companion is a single writer. Its receipts belong to the source
  // panel, not to whichever page the pilot happens to open afterwards.
  var panels = {
    "wingman-controls-deck": ["controls", "Choose playback"],
    "wingman-stations-deck": ["stations", "Select a channel."],
    "wingman-alerts-deck": ["alerts", "Check warnings or set a timer."],
    "wingman-radio": ["radio", "Choose playback"],
    "wingman-volume": ["volume", "Audio level"],
    "wingman-presets": ["presets", "Favorite channels"],
    "wingman-wilma": ["wilma", "Warnings"],
    "wingman-timers": ["timers", "Flight reminders"],
    "wingman-chatter": ["chatter", "Crew transmissions"]
  };
  var actions = Array.from(new Set(Object.values(decks).flat()));
  var connection = null;
  var session = null;
  var enabled = [];
  var sequence = 0;
  var pending = null;
  var replies = {};
  var latest = null;

  function display(state, text) {
    var values = { connection: state, status: text };
    Object.keys(panels).forEach(function (panel) {
      var item = panels[panel], key = item[0];
      var last = replies[panel];
      var active = enabled.some(function (action) { return decks[panel].indexOf(action) >= 0; });
      var localState = state;
      var localText = text;
      if (session !== null) {
        localState = !active ? "OFF" : pending ? "BUSY" : "READY";
        localText = active ? item[1] : "Enable the skill in Wingman.";
        if (pending && pending.panel === panel) {
          localState = "WAITING";
          localText = "Waiting for Wingman.";
        } else if (last) {
          localText = last.text;
          if (last.check) localState = "CHECK";
        }
      }
      values["state." + key] = localState;
      values["reply." + key] = localText;
    });
    actions.forEach(function (action) {
      // A missing binding disables its native button, including during a request.
      // Available is not a latched button state. Native momentary buttons use
      // an explicit "on" match so Pause, Resume and Stop never light together.
      values["available." + action] = state === "READY" && enabled.indexOf(action) >= 0
        ? true : null;
    });
    vmfd.publish(values);
  }

  function reset(id) {
    connection = id;
    replies = {};
    latest = null;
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

  function finish(text, check) {
    latest = pending.panel;
    replies[latest] = { text: text, at: Date.now(), check: check, family: pending.family };
    pending = null;
    display("READY", text);
  }

  function expire() {
    if (!pending && !latest) return;
    var now = Date.now(), changed = false;
    Object.keys(replies).forEach(function (key) {
      var elapsed = now - replies[key].at;
      if (elapsed >= 0 && elapsed < 20000) return;
      delete replies[key];
      changed = true;
    });
    if (!replies[latest]) latest = Object.keys(replies).pop() || null;
    if (pending) {
      var age = now - pending.started;
      if (age < 0 || age >= 8000) {
        finish("No reply. Check Wingman before trying again.", true);
        return;
      }
    }
    if (changed) {
      if (pending) display("WAITING", "Waiting for Wingman.");
      else display("READY", latest ? replies[latest].text : "Choose a control.");
    }
  }

  function result(data) {
    expire();
    if (!pending || !fields(data, ["t", "v", "session", "seq", "text"]) ||
        data.session !== session || data.seq !== pending.seq ||
        typeof data.text !== "string" || !/^[\x20-\x7e]{1,72}$/.test(data.text) ||
        !data.text.trim() || /[<>{}\\]|:\/\/|(?:^|\s)\/\w|\b[0-9a-f]{32}\b/i.test(data.text)) return;
    finish(data.text, /unavailable|unconfirmed|unknown|not connected|failed/i.test(data.text));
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
    // Invalidate related feedback, including another layout's old reading.
    // A volume tap must not wipe a timer check on an independent display.
    var group = /^(timer|wilma|chatter)/.exec(command.name);
    var family = group ? group[1] : "radio";
    Object.keys(replies).forEach(function (key) {
      if (replies[key].family === family) delete replies[key];
    });
    pending = { seq: ++sequence, started: Date.now(), panel: command.panel };
    pending.family = family;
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
