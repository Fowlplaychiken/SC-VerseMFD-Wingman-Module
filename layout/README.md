# Flight Deck

[Get the skills and displays](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.18/VerseMFD-Wingman-Setup.zip) · [Connect the panels](../README.md#connect-the-panels) · [Navigation guide](../docs/guide.md)

![Example of the six controls you can resize separately on the Wingman page.](../docs/flight-deck.svg)

## Choose one file

Start with the **Displays** folder from the setup ZIP. Already have a display you like? Skip this import and [enable the included Wingman skills](../README.md#connect-the-panels).

- **Using the Marketplace?** Add [Wingman Controls](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-controls-dbz6t), then import **Flight-Deck-Layouts.vmfd** for the four templates. Add [Wingman Flight](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-flight-6v7kf) if you need seat and travel context.
- **Prefer one file?** Import **Flight-Deck.vmfd** for all four templates, Wingman Controls and Wingman Flight. Skip the separate Controls and Flight downloads to avoid duplicates.

In VerseMFD 1.0.11 or later, choose **Add-ons → Add from a file**, then **MFD → New MFD → From a template**. Make one display for each screen. Existing displays keep their layout.

| Template | Best for |
| --- | --- |
| **Flight Deck** | One screen. It switches pages as you fly, land, jump or go on foot. |
| **Pilot** and **Operations** | Two independent screens. All 15 tabs are identical. Keep one on Flight while you check Nav, Jobs or Crew on the other. |
| **Compact** | Four large tabs along the top of a landscape phone. Check warnings, timers, music, vitals and ship status. |

## Pair over Wi-Fi

1. In **Status** or **Settings → Other devices**, enable tablet access on a trusted network. Connected devices can see game data.
2. Open the address shown in your device’s browser, enter the pairing code and select a display. On iPhone, use Safari and **Share → Add to Home Screen**. If available, turn on **Open as Web App**. Open the new icon and pair there if asked.
3. Hold an empty part of the display to choose **Keep the screen on**. Full screen may need a tap after the PC restarts. Use a charger during long sessions.
4. Start in landscape at 100% text size. If the screens switch together, press and hold the display, choose **Pick another MFD** and select a different one.

**Already have a phone display?** Create a new **Compact** or [**Crew Compact**](crew-deck.md) from the updated templates. Pick it on the phone before removing your old display. On VerseMFD 1.0.13 the large tabs sit above the instruments, clear of the Home indicator. You can also swipe sideways between pages.

## Add Discord audio

[Optional Crew Deck layouts](crew-deck.md) keep the same instruments and add Voice Comms to the Crew page. The standard Flight Deck works without it.

## Arrange your controls

The **Wingman** tab groups music, alerts and reminders above your vitals, fuel and shields. For live updates use [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman) 0.2.7+, [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma) 0.1.175+ or [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) 0.1.6+ on the same assistant. Missing skills leave their buttons unavailable. In the MFD editor, add, move or resize individual panels like any built-in instrument. On **Crew**, Wilma and Timers already sit beside the ship instruments. Both layouts use VerseMFD’s own theme, text, lighting and touch feedback.

The station, volume and next countdown update automatically. **Warning Lights** shows Wilma’s top confirmed alert and clears as soon as its evidence expires. A blank light means no current alert for that group. **No data** means that the panel has no fresh reading. **Last alert** is a separate record of what Wilma said. For a matching cue on your game screen, turn on Wingman’s HUD and information panel, then enable **Show warnings on Wingman HUD** in Wilma.

**Upgrading an older layout?** Import the new file, review **Wingman Controls** in **Add-ons → Modules**, then make a new display from the updated template. Keep the old display until the new one works. Its Radio, Stations and Wilma tabs still work with the updated module.

### Radio console

In **Wingman Controls 0.1.4** or later, one strip replaces the separate music panels. **Prev** and **Next** browse your SC Radio station list, including stations you add. **Tune** switches to the previewed name within 20 seconds. A volume change keeps your preview open. **Back** and **Skip** move through tracks. **List** starts your personal playlist.

With **SC Radio 0.2.9** or later, a station can also show the current song. Long titles scroll during playback. Personal song tags are opt-in in SC Radio. If a source supplies no title, the station stays visible.

Choose a level from **20%** to **80%**. **Lower** and **Raise** change it by ten points. For an exact value say “Set music volume to 35%.” Muting keeps the chosen level. The older Radio, Volume and Stations panels remain available if you prefer your own arrangement.

<details>
<summary>All 15 tabs and their game controls</summary>

## Quick access

| Page | How to use it |
| --- | --- |
| Flight | Read speed, heading and altitude across the top. Check fuel, boost, shields and warnings below. |
| HUD | See shields around the FleetYards ship display. Gear, doors and engine power are live touch controls. |
| Wingman · Radio | Change playback and volume. Use the station arrows to browse, then **Tune** within 20 seconds. **List** starts your playlist. The separate Radio Chatter panel can use provider credits. |
| Wingman · Timers | Recall the last warning category, mute or unmute Wilma, check the next countdown or start a reminder for 5 or 15 minutes. |
| Nav · Route | Follow turns, distance, ETA, altitude and speed on Nav. Check the destination, current fix and daylight or toggle the overlays on Route. |
| Jobs | Tap a contract tab for its giver, current objective and completed count. Check jump progress, ETA, both fuels, your location, jurisdiction and wallet beside the objective. |

[Contract tabs](https://mfd.verseguide.com/#/customize/panels/lists) show still-open jobs tracked this session, most recently changed first. Selecting one changes the display only. The game controls which job you track.

## In the field

| Page | How to use it |
| --- | --- |
| Combat | Check weapons, countermeasures and alerts. Enter a remote turret or adjust fire settings. |
| Land | Manage gear, lights and speed limits beside the flight instruments. |
| On foot | Check suit oxygen, ambient air, pressure, temperature, radiation, gravity and intoxication. The movement tile distinguishes EVA from walking. |
| Mining · Salvage | Scan, activate mining modules or adjust salvage heads. The stock Mining panel includes **Jettison** behind two taps. |
| Systems | Read power and warnings, select an operator mode or use ATC, docking, ping and hail. |
| Crew | Check your seat, ship, defenses and turret access. Keep Wilma and timers in view alongside tracking controls. On foot, check vitals beside gestures. |
| Assists | Adjust flight assists, light amplification and HUD options. Speed and G instruments fill the feedback strip when its signal is missing. |
| Info | Review session data, location, performance and diagnostics. |

**Flight Deck** switches to Jobs during a jump. Automatic switching waits one second for a new mode. A manual choice stays until that mode changes. Turn off **MFD → Page logic** to keep switching manual.

**HUD, Systems, Crew and Assists open by hand.** Page changes never send game actions. With game actions enabled, a single tap can change engine power, engage quantum travel or switch off a flight assist.

</details>

## If a page is empty

The template references panels by ID. Check **Add-ons → Modules** for the relevant module and review its permissions.

- **Wingman Controls** connects [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman), [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma), [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) and Radio Chatter. Enable only the skills you want. Follow the [Wingman setup](../README.md#add-a-display). Each panel shows its own reply briefly. Station choices last 20 seconds. If you see **CHECK**, verify the result in Wingman before tapping again.
- **VerseGuide** supplies Nav, Route and the location card on Jobs. Connect VerseGuide Desktop and start directions. Some panels also toggle their matching desktop overlay when tapped.
- **FleetYards** supplies HUD. **Download ship pictures** in its settings is optional. A tablet browser may show a symbol in place of artwork.

<details>
<summary>What stayed off the tablet</summary>

Flight Deck uses 54 of the 76 stock panels. Of the remaining 22, 16 repeat instruments or readings already visible on these pages. The two recent-change displays have limited tablet support. Four panels bundle actions that are easy to hit by mistake.

- **You · Actions** includes a one-tap helmet toggle alongside inventory and flashlight.
- **Systems · Power**, **Doors** and **Emergency** include main power, locks, ejection and self-destruct.

The [published value list](https://mfd.verseguide.com/#/customize/panels/values) covers your seat, location and proximity warnings. The supplied panels have no nearby-contact list or full crew roster.

</details>

Flight Deck is an independent layout. Its automatic priorities follow VerseGuide’s MIT-licensed landscape example and [published page logic](https://mfd.verseguide.com/#/customize/mfds/mfd-files). The template includes no supplier artwork, code, accounts or device settings.
