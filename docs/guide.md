# Navigation guide

[Install the skill](../README.md) · [Choose a display](../layout/README.md) · [Report a problem](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/issues)

![Illustrated course check. From heading 315°, turn right 90° to 045° with 3.4 km remaining.](course-check.svg)

## Coming from the VerseMFD Marketplace

Already have a panel? Keep it. Use the **setup ZIP** link in the Wingman Controls listing on the PC running Wingman. Extract it once and open **START HERE.html**. The same download supplies the skills for Controls, Flight and Navigation. Once installed, say **“Check tablet controls.”** You can do this with Star Citizen closed.

## Install by hand

1. [Download the setup ZIP](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/latest/download/VerseMFD-Wingman-Setup.zip) and choose **Extract All**. Open Wingman once, then quit it from the Windows tray.
2. Press **Win + R** and enter `%APPDATA%\ShipBit\WingmanAI`. Open or create **custom_skills**.
3. From the extracted **custom_skills** folder, copy **wingman_navigation** and the skills you want into that folder. For music, copy **sc_radio** too. The other folders are **enhanced_timers** and **wailing_wilma**.
4. Look for `custom_skills\wingman_navigation\main.py` and `default_config.yaml` together. If you see the same folder name twice, move the inner folder up one level. Reopen Wingman and [enable the connection](../README.md#connect-the-panels).

For an update, move the previous folder outside **custom_skills** before copying. Keep your backup until the new skill works. The optional installer backs up recognized older versions beside **custom_skills**. It leaves edited, newer or renamed copies alone. To roll back, quit Wingman, move the new folder aside and return the saved one without its `.previous` suffix.

## Check the panels

| What you see or hear | What to check |
| --- | --- |
| “Open Wingman” or “Offline” | Open your assistant’s skills. Enable **Wingman Navigation & Tablet Controls**, turn on **Tablet controls** and save. A VerseMFD module alone cannot add a skill to Wingman AI. |
| No Navigation skill | [Check the extracted folders](#install-by-hand) and restart Wingman. Look for **Wingman Navigation** under the assistant’s skills. |
| “Install Wingman Controls” | Use the included **Flight-Deck.vmfd** for a new display, or add **Wingman Controls** from the Marketplace. Review it in **Add-ons → Modules**. |
| “Two copies” | Keep just one Controls module, either local or Marketplace. Use the templates-only file with Marketplace Controls. |
| “Connected” but the radio is off | Enable **SC Radio** on the same assistant and ask **“List my radio stations.”** No VerseGuide sign-in or game session is needed for radio. |
| A new station is silent | Mute follows you across stations. Say **“Unmute the music”** and check the level. During Flight Mix, pause and resume work between songs. |
| A countdown finished while Wingman was closed | Ask **“List my timers.”** Say **“Run missed timer”** or cancel it. If speech was unavailable, the missed notice waits until the next start. |
| A timer or warning panel is off | For timers, finish existing reminders, disable **Timer**, then enable **Enhanced Timers**. For warnings, enable **Wailing Wilma** and say **“Wilma, data check.”** |

Ask **“Check tablet controls”** after saving. If a connection was declined, review **Wingman Controls** in VerseMFD and reload the assistant. Keep the Microsoft Store edition of VerseMFD and Wingman AI on the same PC.

## Set up surface navigation

1. For surface routes, say **“Install VerseGuide Desktop”** and **“Install VerseMFD.”** Confirm each in your next reply within 45 seconds. Or get [Desktop](https://apps.microsoft.com/detail/9PNN60CC01N4) and [VerseMFD](https://apps.microsoft.com/detail/9NM4M4D0R6M6) from the Microsoft Store. Say **“Start navigation”** to open both.
2. Sign in under **Connect** in Desktop. Enable **Settings → Local API**. Leave **Allow other PCs** off. Enable Star Citizen telemetry.
3. In **VerseMFD → Add-ons → Modules**, review **VerseGuide**. Choose **Allow and start** and approve pairing in Desktop. For spoken reports, also [connect the bridge](#connect-the-bridge).

**Missing panels after an update?** Check **Add-ons → Modules** again. VerseMFD can pause updated add-ons until you review their new versions. VerseGuide 0.5.0 asks to read flight instruments and flight state. FleetYards supplies the optional ship view. Review each one you use.

## Choose a destination

| What you want | What to say or do |
| --- | --- |
| Plot an in-game route | **“Set my GPS to Lorville.”** With the optional **SetRouteAI** skill enabled and calibrated, Wingman requests a Starmap route. Check the map for the result. |
| Find a surface location | **“Find New Babbage in VerseGuide.”** Pick the location, select **Directions**, choose your start and **Send to VerseGuide Desktop**. |
| Save a favorite | Put `Home = https://verseguide.com/location/STANTON/IV` in **VerseGuide bookmarks**, one public link per line. **“Set my GPS to Home”** opens it. Saved names take priority. |
| Check your position once | Say **“Refresh my GPS.”** If you need a new fix, enter `/showlocation` in Star Citizen chat. |
| Check throughout a flight | Say **“Start auto GPS”** and then **“Confirm auto GPS.”** |

## Auto GPS

1. [Connect the bridge](#connect-the-bridge), enable Wingman telemetry and sit in the pilot seat. Enable Wingman’s **HUD → Info** for visual notices. Older Wingman builds without a telemetry reader can use **Wingman Flight**.
2. Say **“Start auto GPS.”** Answer **“Confirm auto GPS”** on your next turn, within 45 seconds. In **Wingman Navigation → Auto GPS interval**, choose **15**, **30** (default) or **60 seconds**, or **Disabled**. Selecting an interval alone never starts a session.
3. Ask **“Auto GPS status”** or say **“Stop auto GPS.”** Landing keeps the session on. Checks pause during a jump. Leaving the pilot seat, losing seat data, switching to the simulator or restarting Wingman ends the session. Start again when ready.

Wingman checks the latest VerseGuide fix or estimate. It checks again after an arrival or completed job and keeps quiet while tracking stays healthy. With the HUD off, brief local voice notices can report a lost or restored fix. **Check GPS after game events** controls separate reminders outside a session.

**Need a new fix?** Star Citizen copies coordinates to the clipboard when you enter `/showlocation`. VerseGuide Desktop receives them and can estimate movement between fixes. Navigation never posts chat, presses keys or reads your clipboard. If **“Refresh my GPS”** asks for a fix in the pilot seat, it can watch for a newer, valid fix for 45 seconds with Auto GPS or event checks on.

If you already use ShipBit’s **Star Citizen Position**, your own **Read position** voice shortcut still takes priority. Navigation can check the result in VerseGuide. The separate Position skill uses keyboard and clipboard input. Check the game has focus and that its **Chat is hidden** setting matches your screen before using it. A new fix is confirmed only when VerseGuide reports it.

## Which add-on do I need?

The [setup ZIP](../README.md#connect-the-panels) includes the Wingman skills, and the full display file includes Controls and Flight. If you already use the Marketplace, keep those copies and add only what’s missing. Review each one under **Add-ons → Modules**.

| VerseMFD add-on | What it supplies on this PC |
| --- | --- |
| [Wingman Controls](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-controls-dbz6t) | Sends taps to the skill and shows radio, timer and warning updates on your display. The optional song line uses display tags and never falls back to filenames. |
| [Wingman Flight](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-flight-6v7kf) | Supplies seat and travel status on Wingman builds without a released telemetry reader. It never steers. |
| [Wingman Navigation](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-nav-7n9km) | The optional bridge for spoken VerseGuide directions, the flight director and voice control of Desktop overlays. |

When VerseMFD mentions a **companion app on this PC**, it means the Wingman skill. These three add-ons use a local connection. No separate companion download is needed.

For Discord audio, [Voice Comms](https://mfd.verseguide.com/#/marketplace/modules?open=voice-comms-4x81p) uses its own [Windows companion](https://github.com/Fowlplaychiken/VerseMFD-Discord-Voice#readme). It works without Wingman and can optionally lower SC Radio while Discord plays sound.

## Connect the bridge

![VerseGuide Desktop draws the cards. Two VerseMFD add-ons connect it to Wingman on this PC.](navigation-link.svg)

- **VerseMFD 1.0.12+** · Say **“Open the Wingman Navigation listing”** or [open it here](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-nav-7n9km). Choose **Add to VerseMFD** and review the module in the desktop app. Opening the listing alone changes nothing.
- **Already on 1.0.11** · Say **“Install the navigation bridge”** and restart VerseMFD.

Wingman can read ship instruments directly. The bridge adds the route you chose in VerseGuide, its turn and arrival estimates, and which Desktop cards are visible. You can use the tablet and its audio controls without sharing that route with Wingman.

Under **Add-ons → Modules**, choose **Allow and start** if prompted. If you see two copies of **Wingman Navigation**, keep the Marketplace copy, remove the older local copy and restart VerseMFD. Leave **Wingman Controls** and your display layouts in place.

Say **“Check navigation setup.”** With the game closed, a connected bridge should report that it’s waiting for Star Citizen telemetry.

| What you see or hear | What to do |
| --- | --- |
| VerseMFD shows **Connected** but Wingman says it can’t read navigation | Check **Connect** in VerseGuide Desktop. Reconnect your account if prompted, then check the bridge’s Marketplace access. Keep **Allow other PCs** off. |
| Wingman says navigation readings are unavailable | If Wingman offers Star Citizen telemetry, check that the reader is on. With it off, the skill skips route reads, overlay commands and flight cues. If the setting is missing, check for a compatible Wingman update. |
| Wingman says it’s waiting for game telemetry | The bridge is working. Enter the game and enable telemetry. |
| Wingman says live navigation is paused | Stop the cockpit simulator. Give Wingman a few seconds to return to the game, then ask again. Restart the flight director by voice if you want cues. |
| No active route | Pick a destination in VerseGuide and send its directions to Desktop. |

| Try saying | Result |
| --- | --- |
| “Which way do I turn?” | Turn and heading, with a warning for an estimate. |
| “Approach brief.” | Turn, distance and destination height when available. |
| “What’s my route ETA?” · “When is sunset?” | Estimated arrival or daylight at your location. |
| “Hide the directions.” · “Show the heading guide.” | Change the visible cards. |
| “Clear my VerseGuide route.” | Say **“Confirm clear VerseGuide route”** within 45 seconds. |

## Flight instruments

Enable **Wingman Navigation & Tablet Controls** and allow Star Citizen telemetry in Wingman. Take the pilot seat in a live session. These phrases use Wingman’s own instruments, tested with 3.3.4. You can leave tablet controls off.

| Say | What you’ll hear when available |
| --- | --- |
| “Read the landing radar” | Gear, height above ground and climb or descent rate. An unreliable ground reading is withheld. |
| “Check quantum suite” | Drive state and preparation progress, then travel time and remaining distance during a jump. |
| “Read the power panel” | Whether the plant, engines, weapons and shields are powered. Pip counts aren’t reported. |

The readings are spoken locally. They don’t press buttons or change power. For matching visuals, choose either Landing Radar panel, Quantum Suite or Systems · Power Pips from the [VerseMFD Marketplace](https://mfd.verseguide.com/#/marketplace). Those community displays are optional. A panel may show extra information.

## Optional flight director

The director starts off and never steers. It needs the navigation bridge and a confirmed pilot seat. Choose **Start HUD cues by voice** or **Start spoken cues by voice** in the skill. Only on builds where Wingman hasn’t released its telemetry reader, add [Wingman Flight](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-flight-6v7kf) or say **“Install Wingman Flight.”** Restart VerseMFD and allow it in Modules.

With a current route in flight, say **“Start flight director”** or **“Start flight director at 2000 meters above destination.”** Height is relative to the destination. Terrain along the way may be higher. **“Stop flight director”** ends cues.

A detected landing, seat change, jump or loss of flight data ends the session, even with GPS reminders off. Check the route and ask again to restart. A completed arrival message fades on its own.

## Radar, troubleshooting and updates

- Say **“Install Planetary Radar.”** Review the [add-on](https://verseguide.com/tools/addons) in Desktop. Choose **Settings → Extra overlay 1 → Card → Planetary Radar**.
- Bring Star Citizen to the front. **Ctrl+Shift+N** toggles Desktop cards. For voice issues, check bridge access, the output device and installed Microsoft voices.
- Updating? Replace the skill folder with Wingman closed. Use Marketplace updates for approved bridges. For a compatible local bridge, say **“Update the navigation bridge.”** Restart VerseMFD and review permissions.
- Ask **“Open VerseMFD panel builder”** to [customize a panel](https://mfd.verseguide.com/#/builder).

## Wingman telemetry and cockpit

Wingman 3.3.4 reads the ship’s instruments. The VerseGuide bridge adds the route you picked, turn guidance and arrival time. A working tablet can show a route while spoken directions are paused.

- **After an update**, check **Settings → Star Citizen → Telemetry** in Wingman. If you agree, switch it on. Wingman detects the game’s existing pairing. Use **Advanced → Game passphrase** only if that fails. Directions work with **Game actions** off. [Wingman setup](https://github.com/ShipBit/wingman-ai/blob/3.3.4/docs/star-citizen-telemetry.md#setup)
- **Missing readings** need a live session. Navigation respects Wingman’s telemetry setting. Wingman Flight supplies limited seat and travel data only on builds without a released reader, such as 3.2.16.
- **Trying a layout?** The [cockpit simulator](https://github.com/ShipBit/wingman-ai/blob/3.3.4/docs/star-citizen-cockpit.md#try-it-without-the-game) stops when a new game starts sending readings. If you turn it on during a flight, stop it before asking for directions. Navigation pauses the bridge, GPS reminders and flight cues when it detects practice mode. Allow eight seconds from the next source check after stopping it.

## Privacy and removal

The skill reads selected VerseGuide values from VerseMFD on this PC. Radio and timer controls work independently of telemetry.

The bridge holds navigation readings in memory. Reports use local clips or Microsoft voices. Wingman providers can process your words and setup replies. Wingman Flight shares seat, travel and airborne status locally. Wingman Controls accepts fixed button requests from your paired display and shares short status updates locally. Paired displays can see game data and configured station names. Reminder text stays off these panels. Titles from private music are hidden unless you turn on title sharing in SC Radio.

Bookmarks stay in Wingman settings. Opening one visits VerseGuide. Desktop sends positions from `/showlocation` to your account. [VerseGuide](https://verseguide.com/legal/privacy) keeps the last 20. Delete them under **Profile → Desktop**.

Disable the Wingman add-ons in VerseMFD to stop sharing. To remove the skill, clear bookmarks, disable the skill, quit Wingman and delete `wingman_navigation` from `custom_skills`.

[Support and privacy](mailto:unexpectedinquisition@gmail.com) · [License](../LICENSE) · Independent fan project unaffiliated with CIG, VerseGuide or ShipBit.
