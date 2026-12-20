# Wingman Navigation

Get a spoken course correction, check daylight or hide a flight card without leaving the cockpit. For **Star Citizen 5.0 on Windows** with Wingman AI 3.2.16. One monitor is enough.

![Example course report showing a 17 degree right turn to heading 012, with 3.4 kilometers left](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/NewRepo/docs/course-check.svg)

## Set up once

1. [Download the skill ZIP](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.3/wingman_navigation-0.1.3.zip). Close Wingman. Extract it and copy the **wingman_navigation** folder into `%APPDATA%\ShipBit\WingmanAI\custom_skills`. The folder should open directly to `default_config.yaml` and `main.py`.
2. Reopen Wingman and enable **Wingman Navigation** for your pilot. Ask **“Set up navigation.”** You can type any command if your mic is off.
3. Say **“Install VerseGuide Desktop”** and **“Install VerseMFD”** separately. Confirm each when asked. Or use the Store links for [VerseGuide Desktop](https://apps.microsoft.com/detail/9PNN60CC01N4) and [VerseMFD](https://apps.microsoft.com/detail/9NM4M4D0R6M6). Open both apps on the game PC.
4. In VerseGuide Desktop, sign in under **Connect**. Turn on **Settings → Local API**. Leave **Allow other PCs** off for this setup.
5. Say **“Install the navigation bridge.”** Restart VerseMFD. In **Add-ons**, review **VerseGuide** and **Wingman Navigation**. Choose **Allow and start** for each if you agree. Approve the connection in VerseGuide Desktop. Ask **“Check navigation setup.”**

**Upgrading?** Replace the skill folder with Wingman closed. Reopen it, say **“Update the navigation bridge”** and restart VerseMFD. Review any permission prompts in Add-ons.

## Fly your first route

Enable game telemetry in Star Citizen. Type `/showlocation` in game chat. Say **“Find New Babbage in VerseGuide”** or **“Open VerseGuide search.”** Select the destination on the site, choose **Directions**, pick a start and click **Send to VerseGuide Desktop**. Return to the game.

| Say | What to expect |
| --- | --- |
| “Which way do I turn?” | Turn and target heading. With an estimated position, you hear the uncertainty first. |
| “How far to my destination?” | Live distance or a distance clearly marked as coming from your last fix. |
| “Arrival check.” | Remaining distance and height difference when available. |
| “When is sunset?” | Daylight at your last known or estimated position. |
| “Hide the directions.” | Hides the card and keeps the route. Use “Show the heading guide” to bring up the bearing. |
| “Hide all navigation cards.” | Clears the view. Say “Show all navigation cards” to bring back the enabled cards. |
| “Toggle the heading guide.” | Switches the guide on or off if its current state is known. |
| “Bring back the location card.” | Shows the last location again. It doesn’t take a new fix. |
| “Clear my VerseGuide route.” | Asks you to confirm before clearing it. |

**Save a favorite.** In the skill’s **VerseGuide bookmarks**, paste one location link per line, for example `Home = https://verseguide.com/location/STANTON/IV`. Say **“Open Home in VerseGuide.”** You choose when to send directions to Desktop.

**Add the optional radar.** Say **“Install Planetary Radar.”** Review [Verse Planetary Radar](https://verseguide.com/tools/addons), assign it to an extra overlay and turn that slot on. Ask **“Check Planetary Radar”** or **“Show Planetary Radar.”**

## If the cards disappear

- Bring the game to the front. **Ctrl+Shift+N** toggles all VerseGuide cards. A card needs its own switch on in Desktop settings.
- Ask **“How old is my fix?”** Type `/showlocation` again after a jump or if the location is uncertain.
- If a phrase already runs another command, your existing shortcut wins. Turn off **Instant navigation commands** to use the normal AI tool for every request.

[VerseGuide Desktop](https://verseguide.com/tools/desktop) draws the overlays. [VerseMFD](https://mfd.verseguide.com/#/modules/verseguide) passes selected readings to the skill on this PC. The skill speaks readings locally, using Windows speech by default. Your usual Wingman providers still handle ordinary conversation. [VerseGuide’s privacy policy](https://verseguide.com/legal/privacy) covers its own services.

VerseMFD groups display controls under *game actions*. The bridge only requests overlay changes and confirmed route clears. It sends no game inputs. This independent fan project is unaffiliated with Cloud Imperium Games, VerseGuide and ShipBit.
