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
    "wingman-volume": ["level_20", "level_40", "level_60", "level_80", "quieter", "louder", "mute", "unmute"],
    "wingman-presets": ["station_prev", "station_tune", "station_next", "station_the_base",
                         "station_hcn", "station_star_citizen", "personal_playlist"],
    "wingman-wilma": ["wilma_status", "wilma_last", "wilma_mute", "wilma_unmute"],
    "wingman-timers": ["timers_status", "timer_5", "timer_15"],
    "wingman-chatter": ["chatter_status", "chatter_off", "chatter_on"]
  };
  // The combined console reuses the individual controls and their independent
  // receipts. A volume tap must never replace a station preview or extend it.
  decks["wingman-audio"] = decks["wingman-radio"].filter(function (name) {
    return name !== "status";
  }).concat(decks["wingman-volume"], ["station_prev", "station_next", "station_tune", "personal_playlist"]);

  function receiptPanel(panel, name) {
    if (panel !== "wingman-audio") return panel;
    if (decks["wingman-volume"].indexOf(name) >= 0) return "wingman-volume";
    if (decks["wingman-presets"].indexOf(name) >= 0) return "wingman-presets";
    return "wingman-radio";
  }

  // A shared companion is a single writer. Its receipts belong to the source
  // panel, not to whichever page the pilot happens to open afterwards.
  var panels = {
    "wingman-controls-deck": ["controls", "Choose playback"],
    "wingman-stations-deck": ["stations", "Select a channel."],
    "wingman-alerts-deck": ["alerts", "Check warnings or set a timer."],
    "wingman-radio": ["radio", "Choose playback"],
    "wingman-volume": ["volume", "Audio level"],
    "wingman-presets": ["presets", "Browse or pick a preset"],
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

  // One link serves every panel. Readings never enter the command path.
  var sources = ["radio", "timers", "wilma"];
  var groups = ["shield", "ship", "fuel", "flight", "threat", "pilot"];
  var warnings = {"shields":["Shields","shield"],
    "fuel":["Hydrogen fuel","fuel"],
    "quantum_fuel":["Quantum fuel","fuel"],
    "hull":["Hull","ship"],
    "armor":["Armor","ship"],
    "oxygen":["Oxygen","pilot"],
    "suit_oxygen":["Suit oxygen","pilot"],
    "blood_oxygen":["Blood oxygen","pilot"],
    "power":["Power","ship"],
    "heat":["Heat warning","ship"],
    "fire":["Fire","ship"],
    "smoke":["Smoke","ship"],
    "emp":["EMP","threat"],
    "hydration":["Hydration","pilot"],
    "nutrition":["Nutrition","pilot"],
    "health":["Health","pilot"],
    "blood_loss":["Blood loss","pilot"],
    "incapacitation":["Incapacitated","pilot"],
    "collision":["Proximity","flight"],
    "impact":["Taking hits","threat"],
    "life_support":["Life support","ship"],
    "torque":["Torque imbalance","flight"],
    "vehicle_health":["Vehicle health","ship"],
    "boost":["Boost","flight"],
    "pressure":["Pressure","pilot"],
    "missile":["Missile warning","threat"],
    "radar":["Radar warning","threat"],
    "decoy":["No decoys","threat"],
    "noise":["No noise charges","threat"],
    "engines":["Engines","flight"],
    "stick_shaker":["Stick shaker","flight"],
    "thrusters":["Thrusters","flight"],
    "overdose":["Overdose","pilot"],
    "air":["Check atmosphere","pilot"],
    "life_support_demand":["Life support demand","ship"],
    "flight":["Flight systems","flight"],
    "hot":["Heat exposure","pilot"],
    "cold":["Cold exposure","pilot"],
    "core_low":["Body temperature low","pilot"],
    "core_high":["Body temperature high","pilot"],
    "component":["Component fault","ship"],
    "weapons":["Weapons warning","ship"],
    "quantum_drive":["Quantum drive","ship"],
    "radiation":["Ambient radiation","pilot"],
    "atmosphere":["Atmospheric pressure","flight"]};
  var streams = {};
  var received = {};
  var rendered = null;

  // Metadata is text, never a template, a command, a web address or a file path.
  function safeText(value, max) {
    return typeof value === "string" && value.length > 0 && Array.from(value).length <= max &&
      value === value.trim() && !/[\x00-\x1f\x7f-\x9f\u200B-\u200F\u2028-\u202E\u2060-\u206F<>{}\\/@=]|www\.|(?:^|\s)\S+\.[a-z][a-z0-9-]+\b|\b[0-9a-f]{32,}\b/i.test(value);
  }

  function statusValue(source, value) {
    if (value === null) return true;
    if (source === "timers") return typeof value === "string" &&
      /^Timers: [0-9]{1,4}(?:  Next (?:[0-9]{2}:[0-5][0-9]:[0-5][0-9]|[0-9]{1,5}d [0-9]{2}h))?$/.test(value);
    if (source === "radio") {
      var base = ["state", "volume", "muted", "station"];
      if (!fields(value, base) && !fields(value, base.concat(["song"]))) return false;
      var active = value.state === "playing" || value.state === "paused";
      return (active || value.state === "idle" || value.state === "unknown") &&
        (value.volume === null || (Number.isInteger(value.volume) && value.volume >= 0 && value.volume <= 100)) &&
        (value.muted === null || typeof value.muted === "boolean") &&
        (value.station === null || (active && safeText(value.station, 37))) &&
        (value.song === undefined || (active && safeText(value.song, 96)));
    }
    if (!fields(value, ["state", "muted", "warning"]) || typeof value.muted !== "boolean" ||
        ["stopped", "starting", "standby", "watching", "unavailable"].indexOf(value.state) < 0) return false;
    var cue = value.warning;
    return cue === null || (value.state === "watching" && fields(cue, ["key", "rank", "ttl_ms"]) &&
      typeof cue.key === "string" && Object.prototype.hasOwnProperty.call(warnings, cue.key) &&
      [1, 2, 3].indexOf(cue.rank) >= 0 && Number.isInteger(cue.ttl_ms) && cue.ttl_ms > 0 && cue.ttl_ms <= 2000);
  }

  function observe(data) {
    var now = Date.now();
    if (session === null || data.session !== session ||
        !fields(data, ["t", "v", "session", "source", "seq", "at", "value"]) ||
        sources.indexOf(data.source) < 0 || !Number.isSafeInteger(data.seq) ||
        data.seq <= (received[data.source] || 0) || !Number.isSafeInteger(data.at) ||
        data.at > now + 100 || now - data.at > 2500 || !statusValue(data.source, data.value)) return;
    received[data.source] = data.seq;
    // Sender and receiver are on this PC. A delayed frame never renews a cue.
    streams[data.source] = { value: data.value, at: Math.min(data.at, now) };
    redraw();
  }

  function fresh(source, now) {
    var sample = streams[source];
    return sample && now >= sample.at && now - sample.at < 7000 ? sample.value : null;
  }

  function alertNow(now) {
    var wilma = fresh("wilma", now);
    var cue = wilma && wilma.warning;
    if (!cue || now - streams.wilma.at >= cue.ttl_ms) return null;
    return { group: warnings[cue.key][1], text: warnings[cue.key][0],
      label: ["", "CAUTION", "WARNING", "URGENT"][cue.rank],
      lamp: ["", "warning", "danger", "urgent"][cue.rank] };
  }

  function countdown(value, now) {
    var match = /^(Timers: [0-9]+  Next )([0-9]{2}):([0-5][0-9]):([0-5][0-9])$/.exec(value);
    if (!match) return null;
    return {prefix: match[1], seconds: Number(match[2]) * 3600 + Number(match[3]) * 60 +
      Number(match[4]) - Math.floor((now - streams.timers.at) / 1000)};
  }

  function observation(key, now, alert) {
    var source = key === "volume" || key === "presets" || key === "controls" ? "radio" : key;
    var value = fresh(source, now);
    if (value === null) return streams[source] ? ["NO DATA", "Awaiting status"] : null;
    if (source === "timers") {
      var timer = countdown(value, now);
      if (!timer) return ["LIVE", value];
      return [timer.seconds > 0 && timer.seconds <= 60 ? "LAST MIN" : "LIVE",
        timer.seconds > 0 ? timerText(timer.prefix, timer.seconds) : "Checking timer"];
    }
    if (source === "wilma") {
      if (alert) return [alert.label, alert.text];
      return [value.muted ? "MUTED" : "VOICE ON",
        { watching: "Monitoring", starting: "Starting", standby: "Waiting for game", stopped: "Watch stopped", unavailable: "No data" }[value.state]];
    }
    if (key === "volume") return [value.muted === true ? "MUTED" : value.state === "idle" ? "PRESET" : "LIVE",
      value.volume === null ? "Level unavailable" : value.volume + "%"];
    if (key === "presets") return [value.station ? "TUNED" : "STATIONS", value.station || "Browse or pick a preset"];
    return [value.state.toUpperCase(), value.station ||
      { playing: "Playing", paused: "Paused", idle: "Radio idle", unknown: "Status unavailable" }[value.state]];
  }

  // The panel cannot inspect the PC. Show the same recovery steps for a
  // missing connector, an unchecked permission or a closed app.
  var setupSteps = [
    ["Get the setup ZIP", "See module website"],
    ["Enable Wingman Navigation", "In Wingman AI > Skills"],
    ["Turn on Tablet controls", "In skill settings"],
    ["Enable SC Radio", "Same assistant"],
    ["Allow Wingman Controls", "Add-ons > Modules"],
    ["Ask your Wingman", "Check tablet controls"]
  ];
  var setupStart = 0;
  function offline() {
    var now = Date.now();
    if (now < lastRender || now < setupStart) setupStart = now;
    var step = Math.floor((now - setupStart) / 6000) % setupSteps.length;
    display("OFFLINE", setupSteps[step][0], step);
    nextUpdate = now + 6000 - (now - setupStart) % 6000;
  }

  function setupLabel(key, step, text) {
    if (step === 0) return "Setup ZIP on module site";
    if (step === 5) return "Ask: Check tablet controls";
    if (step !== 3) return text;
    if (key === "watch" || key === "wilma") return "Enable Wailing Wilma";
    if (key === "timers") return "Enable Enhanced Timers";
    if (key === "chatter") return "Enable Radio Chatter";
    if (key === "alerts") return "Enable Wilma or Timers";
    return text;
  }

  function redraw() {
    if (pending) display("WAITING", "Waiting for Wingman.");
    else if (session !== null) display("READY", latest ? replies[latest].text : "Choose a control.");
    else if (connection === null) offline();
  }

  var nextUpdate = Infinity;
  var lastRender = 0;

  function canTune() {
    var choice = replies["wingman-presets"];
    if (!choice || !choice.selection) return false;
    var age = Date.now() - choice.at;
    return age >= 0 && age < 20000;
  }

  function timerText(prefix, left) {
    var time = [Math.floor(left / 3600), Math.floor(left / 60) % 60, left % 60];
    return prefix + time.map(function (part) { return (part < 10 ? "0" : "") + part; }).join(":");
  }

  // The native renderer owns fonts, colours and sizing. Move a small window
  // through the tag on its own clock; never ask Wingman for animation frames.
  var songKey = "", songStart = 0;
  function songText(audio, now) {
    var song = audio && audio.song;
    if (!song) { songKey = ""; return ""; }
    var key = JSON.stringify([audio.station, song, audio.state]);
    if (key !== songKey || now < songStart) {
      songKey = key;
      songStart = now;
    }
    var letters = Array.from(song);
    var width = 28;
    if (letters.length <= width || audio.state !== "playing") return song;
    var steps = letters.length - width;
    var cycle = 1600 + steps * 250 + 1900;
    var elapsed = (now - songStart) % cycle;
    var offset = Math.min(steps, Math.max(0, 1 + Math.floor((elapsed - 1600) / 250)));
    var delay = offset === steps ? cycle - elapsed : 1600 + offset * 250 - elapsed;
    nextUpdate = Math.min(nextUpdate, now + delay);
    return letters.slice(offset, offset + width).join("");
  }

  function display(state, text, step) {
    var now = Date.now();
    lastRender = now;
    nextUpdate = Infinity;
    var alert = alertNow(now);
    var watch = fresh("wilma", now);
    var values = { connection: state, status: text };
    var audio = fresh("radio", now);
    var level = audio && audio.state !== "unknown" ? audio.volume : null;
    var countdownNow = countdown(fresh("timers", now), now);
    var selection = canTune() ? replies["wingman-presets"] : null;
    var remaining = selection ? Math.ceil((selection.at + 20000 - now) / 1000) : null;
    if (selection) nextUpdate = Math.min(nextUpdate, selection.at + 20000 - (remaining - 1) * 1000);
    values["meter.volume"] = level;
    values["meter.tune"] = remaining;
    values["meter.timer"] = countdownNow && countdownNow.seconds > 0 && countdownNow.seconds <= 60
      ? countdownNow.seconds : null;
    sources.forEach(function (source) {
      var entry = streams[source];
      if (!entry || entry.at > now || now - entry.at >= 7000) return;
      nextUpdate = Math.min(nextUpdate, entry.at + 7000);
      if (source === "timers" && entry.value && entry.value.indexOf("Next") >= 0)
        nextUpdate = Math.min(nextUpdate, now + 1000 - ((now - entry.at) % 1000));
    });
    var watching = watch && watch.state === "watching";
    var standby = watch && watch.state === "standby";
    values["state.watch"] = alert ? alert.label : watching ? "MONITORING" :
      !session ? state : standby ? "STANDBY" : watch && watch.state === "stopped" ? "STOPPED" : "NO DATA";
    values["reply.watch"] = alert ? alert.text : watching ? "No current alert" :
      !session ? setupLabel("watch", step, text) : standby ? "Waiting for game" : watch && watch.state === "stopped" ? "Watch stopped" :
        enabled.indexOf("wilma_status") < 0 ? "Enable Wailing Wilma" : "Waiting for Wilma";
    groups.forEach(function (key) {
      values["warning." + key] = alert && alert.group === key ? alert.lamp : watching ? "off" : null;
    });
    if (alert) nextUpdate = Math.min(nextUpdate, streams.wilma.at + watch.warning.ttl_ms);
    Object.keys(panels).forEach(function (panel) {
      var item = panels[panel], key = item[0];
      var last = replies[panel];
      var active = enabled.some(function (action) { return decks[panel].indexOf(action) >= 0; });
      var localState = state;
      var localText = setupLabel(key, step, text);
      if (session !== null) {
        localState = !active ? "OFF" : pending ? "BUSY" : "READY";
        var missing = { timers: "Enhanced Timers", wilma: "Wailing Wilma", chatter: "Radio Chatter",
          alerts: "Wilma or Timers", stations: "SC Radio or Chatter" };
        localText = active ? item[1] : "Enable " + (missing[key] || "SC Radio");
        var current = active ? observation(key, now, alert) : null;
        if (current) {
          localState = current[0];
          localText = current[1];
        }
        if (active && key === "wilma" && alert) {
          localState = alert.label;
          localText = alert.text;
        } else if (pending && pending.panel === panel) {
          localState = "WAITING";
          localText = "Waiting for Wingman.";
        } else if (last && (!current || last.selection || last.check || now - last.at < 2000)) {
          if (current && !last.selection && !last.check) nextUpdate = Math.min(nextUpdate, last.at + 2000);
          localText = last.text;
          if (last.check) localState = "CHECK";
        }
      }
      // Never move a control during a gesture. The title and meters follow fresh reports only.
      if (key === "volume" && active && localState !== "CHECK" && localState !== "WAITING" && level !== null)
        localState = (audio.muted === true ? "MUTED " : audio.state === "idle" ? "SET " : "") + level + "%";
      if (key === "presets" && selection) localState = "TUNE " + remaining + "s";
      values["state." + key] = localState;
      values["reply." + key] = localText;
    });
    // The name between the arrows is live unless a numbered preview is open.
    // Surface failures on this strip too, even when the standalone tile is absent.
    var radioKey = pending ? pending.panel : latest;
    var lastRadio = radioKey && replies[radioKey];
    var preset = radioKey === "wingman-presets";
    var isRadio = preset || radioKey === "wingman-radio" || radioKey === "wingman-volume";
    var ack = isRadio && (pending || lastRadio && (lastRadio.check || now - lastRadio.at < 2000));
    var message = values[preset ? "reply.presets" : radioKey === "wingman-volume" ? "reply.volume" : "reply.radio"];
    var playing = audio && (audio.state === "playing" || audio.state === "paused");
    var nowPlaying = playing && audio.station || values["reply.radio"];
    if (state === "OFFLINE") {
      values["state.volume"] = "SETUP " + (step + 1) + "/" + setupSteps.length;
      values["reply.audio"] = text;
      values["reply.song"] = setupSteps[step][1];
    } else if (session !== null && values["state.radio"] === "OFF" && values["state.volume"] === "OFF") {
      values["state.radio"] = "LINKED";
      values["reply.audio"] = "Enable SC Radio";
      values["reply.song"] = "On this Wingman";
    } else if (selection) {
      values["reply.audio"] = selection.text;
      values["reply.song"] = "PREVIEW   /   TUNE " + remaining + "s";
    } else {
      values["reply.audio"] = ack && radioKey !== "wingman-volume" ? message : nowPlaying;
      var tag = songText(audio, now);
      values["reply.song"] = ack && (radioKey === "wingman-volume" || lastRadio && lastRadio.check)
        ? (radioKey === "wingman-volume" ? message : "") : tag;
    }
    actions.forEach(function (action) {
      // A missing binding disables its native button, including during a request.
      // Available is not a latched button state. Native momentary buttons use
      // an explicit "on" match so Pause, Resume and Stop never light together.
      var ready = state === "READY" && enabled.indexOf(action) >= 0 &&
        (action !== "station_tune" || canTune());
      var step = /^level_(20|40|60|80)$/.exec(action);
      values["available." + action] = ready ? (step ? level === Number(step[1]) : true) : null;
    });
    var fingerprint = JSON.stringify(values);
    if (fingerprint !== rendered) {
      if (vmfd.publish(values) !== false) rendered = fingerprint;
    }
  }

  function reset(id) {
    streams = {};
    received = {};
    songKey = "";
    rendered = null;
    connection = id;
    replies = {};
    latest = null;
    session = null;
    enabled = [];
    sequence = 0;
    pending = null;
    setupStart = Date.now();
    if (id === null) offline();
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
    var last = replies[latest] = { text: text, at: Date.now(), check: check, family: pending.family };
    last.selection = (pending.action === "station_next" || pending.action === "station_prev") &&
      /^[1-9][0-9]*\/[1-9][0-9]*  \S/.test(text);
    if (pending.action === "timers_status") {
      var m = /^(Timers: [0-9]+  Next )([0-9]{2}):([0-5][0-9]):([0-5][0-9])$/.exec(text);
      if (m) last.timer = { prefix: m[1], seconds: Number(m[2]) * 3600 + Number(m[3]) * 60 + Number(m[4]) };
    }
    pending = null;
    display("READY", text);
  }

  function expire() {
    var now = Date.now(), changed = now >= nextUpdate || now < lastRender;
    if (now < lastRender) streams = {};
    if (!pending && !latest && !changed) return;
    Object.keys(replies).forEach(function (key) {
      var elapsed = now - replies[key].at;
      if (elapsed >= 0 && elapsed < 20000) {
        var last = replies[key];
        if (!last.timer) return;
        var left = last.timer.seconds - Math.floor(elapsed / 1000);
        if (left > 0) {
          var text = timerText(last.timer.prefix, left);
          if (text !== last.text) { last.text = text; changed = true; }
          return;
        }
      }
      delete replies[key];
      changed = true;
    });
    if (!replies[latest]) latest = Object.keys(replies).pop() || null;
    if (pending) {
      var age = now - pending.started;
      if (age < 0 || age >= pending.limit) {
        finish("No reply. Check Wingman before trying again.", true);
        return;
      }
    }
    if (changed) redraw();
  }

  function safeResult(action, text) {
    if (typeof text !== "string" || Array.from(text).length > 72) return false;
    if (action === "station_prev" || action === "station_next") {
      var pick = /^([1-9][0-9]{0,9})\/([1-9][0-9]{0,9})  (.+)$/.exec(text);
      if (pick) return Number(pick[1]) <= Number(pick[2]) && safeText(pick[3], 37);
    }
    if (action === "station_tune" && text.indexOf("Playing: ") === 0)
      return safeText(text.slice(9), 37);
    return /^[\x20-\x7e]{1,72}$/.test(text);
  }

  function result(data) {
    expire();
    if (!pending || !fields(data, ["t", "v", "session", "seq", "text"]) ||
        data.session !== session || data.seq !== pending.seq ||
        !safeResult(pending.action, data.text) ||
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
    else if (data.t === "controls.live") observe(data);
  });

  vmfd.onCommand(function (command) {
    // Native taps identify their panel and normally supply {} for omitted args.
    if (!session || pending || !command || typeof command.panel !== "string" ||
        !Object.prototype.hasOwnProperty.call(decks, command.panel) ||
        (command.layout !== undefined && command.layout !== command.panel) ||
        decks[command.panel].indexOf(command.name) < 0 || enabled.indexOf(command.name) < 0 ||
        (command.name === "station_tune" && !canTune()) ||
        (command.args !== undefined && !fields(command.args, [])) ||
        !Number.isSafeInteger(sequence + 1)) return;
    // Invalidate related feedback, including another layout's old reading.
    // Level changes preserve the station preview and its original deadline.
    var group = /^(timer|wilma|chatter)/.exec(command.name);
    var family = group ? group[1] : decks["wingman-volume"].indexOf(command.name) >= 0 ? "volume" : "radio";
    Object.keys(replies).forEach(function (key) {
      if (replies[key].family === family) delete replies[key];
    });
    pending = { seq: ++sequence, started: Date.now(), panel: receiptPanel(command.panel, command.name) };
    pending.action = command.name;
    pending.limit = /^(play_default|personal_playlist|station_(tune|the_base|hcn|star_citizen))$/.test(command.name)
      ? 40000 : 8000;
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
