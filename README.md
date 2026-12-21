# Wingman Navigation

Ask for a route, hear the next turn or put flight instruments on a tablet. One Windows PC is enough.

**[Download the Wingman skill](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.9/wingman_navigation-0.1.9.zip)** · [One display](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.9/Starbuck.vmfd) · [Two tablets and a phone](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.9/Starbuck-Stations.vmfd)

Preview 0.1.9 · Wingman AI 3.2.16 · Star Citizen 5.0

![Illustrated course check. From 315°, turn right 90° to heading 045° with 3.4 km remaining.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.9/docs/course-check.svg)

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

![Illustration of the Wingman tab with six compact panels for radio playback, volume, stations, Wilma, timers and warning lights.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.9/docs/starbuck.svg)

1. Import **Starbuck.vmfd** for one display or **Starbuck-Stations.vmfd** for two independent tablets and a phone. In VerseMFD use **Add-ons → Add from a file**, then **MFD → New MFD → From a template**. Existing displays keep their layout.
2. Under **Status** or **Settings → Other devices**, enable tablet access. On trusted Wi-Fi, open the address shown, enter the pairing code and choose a display.
3. Enable **Tablet controls** on one Wingman pilot. In VerseMFD review **Wingman Controls** and choose **Allow and start**. Ask **“Check tablet controls.”**

**Already using Controls or Flight?** Keep one copy of each add-on. If you use a Marketplace copy, skip the bundled import and add the panels to your existing MFD.

Pick **Pilot** on one tablet and **Operations** on the other. Both have the same tabs. Leave one on **Flight** and use **Nav** for steering, **Route** for overlays or **Jobs** for contracts and jump progress on the other.

Try **“Which radio station is playing?”** or **“How many timers are running?”** The panels follow voice changes too. **Standby** means Wilma is waiting for game data.

Open **Wingman** for six resizable panels. In **Stations**, browse with **Prev** and **Next**, then tap **Tune** within 20 seconds. Browsing keeps the music playing. Station and volume changes, the next timer and Wilma’s most urgent confirmed warning appear automatically. Old warnings clear when their evidence expires. **Last alert** recalls speech separately. [See all layouts and upgrade steps](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/blob/v0.1.9/layout/README.md).

For live updates, use [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman) **0.2.7+**, [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma) **0.1.175+** or [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) **0.1.6+** on the same pilot. Buttons stay disabled for missing skills. Add Radio Chatter separately if you use it. AI chatter can use provider credits. Other pages include game controls. Turn sharing off when finished.

## Connect the bridge

![VerseGuide Desktop draws the cards. Two VerseMFD add-ons connect it to Wingman on this PC.](https://raw.githubusercontent.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/v0.1.9/docs/navigation-link.svg)

- **VerseMFD 1.0.12+** · The **Wingman Navigation** bridge is awaiting VerseGuide access. When approved, install the listed version from the [Marketplace](https://mfd.verseguide.com/#/marketplace).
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

The bridge holds navigation readings in memory. Reports use local clips or Microsoft voices. Wingman providers can process your words and setup replies. Wingman Flight shares seat, travel and airborne status locally. Wingman Controls accepts fixed button requests from your paired display and shares short status updates locally. Paired displays can see game data and configured station names. Private music titles and reminder text stay off these panels.

Bookmarks stay in Wingman settings. Opening one visits VerseGuide. Desktop sends positions from `/showlocation` to your account. [VerseGuide](https://verseguide.com/legal/privacy) keeps the last 20. Delete them under **Profile → Desktop**.

Disable the Wingman add-ons in VerseMFD to stop sharing. To remove the skill, clear bookmarks, disable the skill, quit Wingman and delete `wingman_navigation` from `custom_skills`.

</details>

[Support and privacy](mailto:unexpectedinquisition@gmail.com) · [License](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/blob/v0.1.9/LICENSE) · Independent fan project unaffiliated with CIG, VerseGuide or ShipBit.
