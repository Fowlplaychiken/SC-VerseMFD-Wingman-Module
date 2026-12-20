# Wingman Navigation

Ask which way to turn, how far you have left or when the sun sets. Wingman reads your VerseGuide route aloud. You fly the ship.

**[Download Wingman Navigation v0.1.4 (ZIP)](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.4/wingman_navigation-0.1.4.zip)** · Windows · Star Citizen 5.0 · Wingman AI 3.2.16

![Example course check. From 315°, turn right 90° to heading 045° with 3.4 km remaining.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.4/docs/course-check.svg)

## Set up once

Run all three apps on your Windows game PC. One monitor is enough. No tablet required. **Say or type** each request in Wingman.

![VerseGuide Desktop draws the cards. Two VerseMFD add-ons connect it to Wingman for spoken reports on the same Windows PC.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.4/docs/navigation-link.svg)

1. Quit Wingman. Extract the ZIP and copy `wingman_navigation` into `%APPDATA%\ShipBit\WingmanAI\custom_skills`. The `wingman_navigation` folder should open directly to `default_config.yaml` and `main.py`.
2. Reopen Wingman, enable **Wingman Navigation** for your pilot and say **“Set up navigation.”**
3. Say **“Install VerseGuide Desktop”** and **“Install VerseMFD”** separately. Confirm each when prompted, or use the Microsoft Store links for [VerseGuide Desktop](https://apps.microsoft.com/detail/9PNN60CC01N4) and [VerseMFD](https://apps.microsoft.com/detail/9NM4M4D0R6M6). Open both apps.
4. In **VerseGuide Desktop**, sign in under **Connect**. Turn on **Settings → Local API**. Leave **Allow other PCs** off.
5. Say **“Install the navigation bridge.”** Restart VerseMFD. In **VerseMFD → Add-ons → Modules**, review **VerseGuide** and **Wingman Navigation**. Choose **Allow and start** for each if you agree. Approve the connection in **VerseGuide Desktop**.
6. Ask **“Check navigation setup.”** If Wingman says it’s connected and waiting for game telemetry, the apps are paired.

**Next flight** · Say **“Start navigation”** to open both apps together. You can leave Windows auto-start off. Quit the apps when you finish flying.

**Updating?** Replace the skill folder with Wingman closed. Reopen Wingman, say **“Update the navigation bridge”** and restart VerseMFD if the bridge changed. Review any new permissions in **Add-ons → Modules**.

## Fly your first route

1. In Star Citizen, enable game telemetry. Type `/showlocation` in game chat to get a position fix.
2. Say **“Find New Babbage in VerseGuide.”** Select New Babbage on the microTech page. For another destination, try **“Open VerseGuide search.”**
3. Choose **Directions**, pick a starting point and select **Send to VerseGuide Desktop**. Return to the game and ask **“Which way do I turn?”**

## What to say in flight

| Say or type | What happens |
| --- | --- |
| “Which way do I turn?” | Turn and target heading. For estimates, you hear the uncertainty first. |
| “How far to my destination?” | Distance, with a reminder if it comes from your last fix. |
| “What’s my route ETA?” | Estimated arrival time when available. |
| “Arrival check.” | Remaining distance and height difference when available. |
| “When is sunset?” | Daylight at your last fix or estimated position. |
| “Any terrain warnings?” | Active VerseGuide alerts take priority over other readings. |
| “Hide the directions.” | Keep the route. Say “Show the directions” to restore the card. |
| “Show the heading guide.” | See the bearing. Try “Toggle the heading guide” when Wingman knows whether it’s visible. |
| “Hide all navigation cards.” | “Show all navigation cards” restores the enabled cards. |
| “Bring back the location card.” | Recall your last location without taking a new fix. |
| “Clear my VerseGuide route.” | Reply “Confirm clear VerseGuide route” to proceed. |

Confirm app installs and route clears in your **next reply within 45 seconds**.

## Favorites and optional radar

**Save a favorite.** In the skill’s **VerseGuide bookmarks**, enter one public location link per line. Leave out sign-in and invitation links.

```text
Home = https://verseguide.com/location/STANTON/IV
```

Say **“Open Home in VerseGuide.”** You still choose when to send directions.

**Add radar.** Say **“Install Planetary Radar.”** Review [Verse Planetary Radar](https://verseguide.com/tools/addons) in VerseGuide Desktop. Choose **Settings → Extra overlay 1 → Card → Planetary Radar**. The default position is bottom left. Ask **“Check Planetary Radar”** or **“Show Planetary Radar.”**

## Quick fixes

- **Missing cards?** Bring Star Citizen to the front. **Ctrl+Shift+N** toggles the VerseGuide cards. For radar, check the **Card** selection. **None** disables the slot. There’s no separate on switch.
- **Uncertain position?** Ask **“How old is my fix?”** Type `/showlocation` again after a jump or when Wingman asks for a fresh fix.
- **Wrong command?** Existing voice shortcuts take priority. Turn off **Instant navigation commands** to use Wingman’s normal AI tool.
- **No spoken report?** Check Wingman’s audio output and your installed Windows speech voices.

## Permissions and privacy

[VerseGuide Desktop](https://verseguide.com/tools/desktop) draws the cards. [VerseMFD](https://mfd.verseguide.com/#/modules/verseguide) shares selected readings with the skill on this PC. VerseMFD groups display controls under *game actions*. The bridge requests only overlay changes and confirmed route clears. It sends no game inputs.

The skill speaks readings locally using Windows speech by default. Your usual Wingman providers handle ordinary conversation. [VerseGuide’s privacy policy](https://verseguide.com/legal/privacy) covers its services.

Independent fan project unaffiliated with Cloud Imperium Games, VerseGuide or ShipBit. [License](LICENSE)
