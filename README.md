# Wingman Navigation

Ask for a route, hear the next turn or put flight instruments on a tablet. One Windows PC is enough.

**[Download the Wingman skill](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.6/wingman_navigation-0.1.6.zip)** · [One display](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.6/Starbuck.vmfd) · [Two tablets and a phone](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.6/Starbuck-Stations.vmfd)

Preview 0.1.6 · Wingman AI 3.2.16 · Star Citizen 5.0

![Illustrated course check. From 315°, turn right 90° to heading 045° with 3.4 km remaining.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.6/docs/course-check.svg)

> [!IMPORTANT]
> **VerseMFD 1.0.12+** requires an [approved bridge](https://mfd.verseguide.com/#/modules/verseguide) for spoken VerseGuide readings, the flight director and voice control of cards. This preview does not include that approval. Desktop overlays, tablet buttons and Starmap requests work independently.

## Start with voice

1. Quit Wingman. Extract the ZIP and copy `wingman_navigation` into `%APPDATA%\ShipBit\WingmanAI\custom_skills`. Inside it you should see `main.py` and `default_config.yaml`.
2. Reopen Wingman. Enable **Wingman Navigation** for your pilot. Say or type **“Set up navigation.”**
3. For surface routes, say **“Install VerseGuide Desktop”** and **“Install VerseMFD.”** Confirm each in your next reply within 45 seconds. Or get [Desktop](https://apps.microsoft.com/detail/9PNN60CC01N4) and [VerseMFD](https://apps.microsoft.com/detail/9NM4M4D0R6M6) from the Microsoft Store. Say **“Start navigation”** to open both.
4. Sign in under **Connect** in Desktop. Enable **Settings → Local API**. Leave **Allow other PCs** off. Enable Star Citizen telemetry.
5. In **VerseMFD → Add-ons → Modules**, review **VerseGuide**. Choose **Allow and start** and approve pairing in Desktop. For spoken reports, also [connect the bridge](#connect-the-bridge).

## Choose a destination

| What you want | What to say or do |
| --- | --- |
| Plot an in-game route | **“Set my GPS to Lorville.”** With the optional **SetRouteAI** skill enabled and calibrated, Wingman requests a Starmap route. Check the map for the result. |
| Find a surface location | **“Find New Babbage in VerseGuide.”** Pick the location, select **Directions**, choose your start and **Send to VerseGuide Desktop**. |
| Save a favorite | Put `Home = https://verseguide.com/location/STANTON/IV` in **VerseGuide bookmarks**, one public link per line. **“Set my GPS to Home”** opens it. Saved names take priority. |
| Get a fresh position | Type `/showlocation` in Star Citizen chat. **“Refresh my GPS”** checks the current fix. Wingman can prompt after a jump, seat change or completed job. It never types into chat. |

## Optional tablet

![Illustration of the Wingman tab with six compact panels for radio playback, volume, stations, warnings, timers and chatter.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.6/docs/starbuck.svg)

1. Import **Starbuck.vmfd** for one display or **Starbuck-Stations.vmfd** for separate Pilot, Operations and Phone views. In VerseMFD use **Add-ons → Add from a file**, then **MFD → New MFD → From a template**. Existing displays keep their layout.
2. Under **Status** or **Settings → Other devices**, enable tablet access. On trusted Wi-Fi, open the address shown, enter the pairing code and choose a display.
3. Enable **Tablet controls** on one Wingman pilot. In VerseMFD review **Wingman Controls** and choose **Allow and start**. Ask **“Check tablet controls.”**

Open **Wingman** on Starbuck or Operations for six resizable panels. Move just **Timers** or **Wailing Wilma** beside your flight instruments. [See all layouts and upgrade steps](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/blob/v0.1.6/layout/README.md).

Add [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman), [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma) or [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) as needed. Buttons stay disabled for missing skills. Optional AI chatter can use provider credits. Other pages include game controls. Turn sharing off when finished.

## Connect the bridge

![VerseGuide Desktop draws the cards. Two VerseMFD add-ons connect it to Wingman on this PC.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.6/docs/navigation-link.svg)

- **VerseMFD 1.0.12+** · Look for the approved **Wingman Navigation** version in the [Marketplace](https://mfd.verseguide.com/#/marketplace). Pairing alone does not grant access.
- **Already on 1.0.11** · Say **“Install the navigation bridge”** and restart VerseMFD.

Under **Add-ons → Modules**, review **Wingman Navigation**. Choose **Allow and start**. Say **“Check navigation setup.”**

| Try saying | Result |
| --- | --- |
| “Which way do I turn?” | Turn and heading, with a warning for an estimate. |
| “Approach brief.” | Turn, distance and destination height when available. |
| “What’s my route ETA?” · “When is sunset?” | Estimated arrival or daylight at your location. |
| “Hide the directions.” · “Show the heading guide.” | Change the visible cards. |
| “Clear my VerseGuide route.” | Say **“Confirm clear VerseGuide route”** within 45 seconds. |

<details>
<summary>Optional flight director</summary>

The director starts off and never steers. Choose **Start HUD cues by voice** or **Start spoken cues by voice** in the skill. If Wingman lacks native pilot telemetry, say **“Install Wingman Flight”**, restart VerseMFD and allow **Wingman Flight** in Modules.

With a current route in flight, say **“Start flight director”** or **“Start flight director at 2000 meters above destination.”** Height is relative to the destination. Terrain along the way may be higher. **“Stop flight director”** ends cues.

</details>

<details>
<summary>Radar, troubleshooting and updates</summary>

- Say **“Install Planetary Radar.”** Review the [add-on](https://verseguide.com/tools/addons) in Desktop. Choose **Settings → Extra overlay 1 → Card → Planetary Radar**.
- Bring Star Citizen to the front. **Ctrl+Shift+N** toggles Desktop cards. For voice issues, check bridge access, the output device and installed Microsoft voices.
- Updating? Replace the skill folder with Wingman closed. Use Marketplace updates for approved bridges. For a compatible local bridge, say **“Update the navigation bridge.”** Restart VerseMFD and review permissions.
- Ask **“Open VerseMFD panel builder”** to [customize a panel](https://mfd.verseguide.com/#/builder).

</details>

<details>
<summary>Privacy and removal</summary>

The bridge holds navigation readings in memory. Reports use local clips or Microsoft voices. Wingman providers can process your words and setup replies. Wingman Flight shares seat, travel and airborne status locally. Wingman Controls accepts fixed button requests from your paired display. Tablet access can expose game data and controls to connected devices.

Bookmarks stay in Wingman settings. Opening one visits VerseGuide. Desktop sends positions from `/showlocation` to your account. [VerseGuide](https://verseguide.com/legal/privacy) keeps the last 20. Delete them under **Profile → Desktop**.

Disable the Wingman add-ons in VerseMFD to stop sharing. To remove the skill, clear bookmarks, disable the skill, quit Wingman and delete `wingman_navigation` from `custom_skills`.

</details>

[Support and privacy](mailto:unexpectedinquisition@gmail.com) · [License](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/blob/v0.1.6/LICENSE) · Independent fan project unaffiliated with CIG, VerseGuide or ShipBit.
