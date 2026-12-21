# Starbuck flight deck

Tap a tab or swipe between pages. **Flight** and **Land** keep speed, heading and altitude in the same place. **Nav**, **Route** and **Jobs** sit together, followed by **Wingman** for audio and reminders.

## Put Starbuck on your tablet

1. In VerseMFD 1.0.11 or later, use **Add-ons → Add from a file** for the Starbuck `.vmfd`. For a manual install, put [starbuck.json](starbuck.json) in the [VerseMFD data folder’s `mfds` directory](https://mfd.verseguide.com/#/customize/mfds/mfd-files). Use one method.
2. Choose **MFD → New MFD → From a template… → Starbuck**. This creates a copy and leaves your existing displays alone.
3. On a trusted home network, open **Status** or **Settings → Other devices**. Enable tablet access, open the address shown on your tablet and enter the pairing code. Choose **Starbuck**. Connected devices can see game data.
4. Use landscape on a 16:10 Fire tablet. Start at 100% text scale. In portrait, VerseMFD rearranges the panels. Return to landscape for the intended button positions.

## Two tablets and a phone

Import [Starbuck Stations](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.9/Starbuck-Stations.vmfd) under **Add-ons → Add from a file**. Then use **MFD → New MFD → From a template** once for each display you want. Open VerseMFD on each device and choose a different display. Each keeps the page you select, even in combat.

**Starbuck Pilot** and **Starbuck Operations** are interchangeable. Their 15 tabs match, and each remembers its own selection while connected. Try **Flight** on one and **Nav** on the other, or **Combat** beside **Crew**. If both tablets change together, press and hold the display, choose **Pick another MFD** and select a different one.

**Starbuck Phone** has four landscape pages. Use **Wilma** for warnings and timers, **Radio** for playback and volume, **Stations** for tuning and Wilma’s warning lights, or **Status** for shields and warnings.

On iPhone, open the PC’s tablet address in Safari. Choose **Share → Add to Home Screen**, then open the icon and enter the code there if prompted. The phone uses your home Wi-Fi. No App Store download or developer mode is needed.

Keep the original **Starbuck** display if you also want one screen that switches pages automatically. The three extra displays work independently of GameGlass.

## Arrange your controls

The Starbuck files already include Wingman Controls and Wingman Flight. When using separate Marketplace copies, add their panels to an existing display. If both versions appear in Add-ons, keep one copy of each, then ask **“Check tablet controls.”**

The **Wingman** tab puts six panels on one page. In the MFD editor, add, move or resize individual panels like any built-in instrument. On **Crew**, Wilma and Timers already sit beside the ship instruments. Both layouts use VerseMFD’s own theme, text, lighting and touch feedback.

The station, volume and next countdown update automatically. **Warning Lights** shows Wilma’s top confirmed alert and clears as soon as its evidence expires. A blank light means no current alert for that group. **No data** means that the panel has no fresh reading. **Last alert** is a separate record of what Wilma said. For a matching cue on your game screen, turn on Wingman’s HUD and information panel, then enable **Show warnings on Wingman HUD** in Wilma.

**Upgrading an older layout?** Import the new file, review **Wingman Controls** in **Add-ons → Modules**, then make a new display from the updated template. Keep the old display until the new one works. Its Radio, Stations and Wilma tabs still work with the updated module.

## Quick access

| Page | How to use it |
| --- | --- |
| Flight | Read speed, heading and altitude across the top. Check fuel, boost, shields and warnings below. |
| HUD | See shields around the FleetYards ship display. Gear, doors and engine power are live touch controls. |
| Wingman · Radio | Change playback and volume. Use the station arrows to browse, then **Tune** within 20 seconds. The presets and personal playlist play immediately. Add **Radio Chatter** separately if you use it. |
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

**Starbuck** switches to Jobs during a jump. Automatic switching waits one second for a new mode. A manual choice stays until that mode changes. Turn off **MFD → Page logic** to keep switching manual.

**HUD, Systems, Crew and Assists open by hand.** Page changes never send game actions. With game actions enabled, a single tap can change engine power, engage quantum travel or switch off a flight assist.

## If a page is empty

The template references panels by ID. Check **Add-ons → Modules** for the relevant module and review its permissions.

- **Wingman Controls** connects [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman), [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma), [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) and Radio Chatter. Enable only the skills you want. Follow the [Wingman setup](../README.md#optional-tablet). Each panel shows its own reply briefly. Station choices last 20 seconds. If you see **CHECK**, verify the result in Wingman before tapping again.
- **VerseGuide** supplies Nav, Route and the location card on Jobs. Connect VerseGuide Desktop and start directions. Some panels also toggle their matching desktop overlay when tapped.
- **FleetYards** supplies HUD. **Download ship pictures** in its settings is optional. A tablet browser may show a symbol in place of artwork.

<details>
<summary>What stayed off the tablet</summary>

Starbuck uses 54 of the 76 stock panels. Of the remaining 22, 16 repeat instruments or readings already visible on these pages. The two recent-change displays have limited tablet support. Four panels bundle actions that are easy to hit by mistake.

- **You · Actions** includes a one-tap helmet toggle alongside inventory and flashlight.
- **Systems · Power**, **Doors** and **Emergency** include main power, locks, ejection and self-destruct.

The [published value list](https://mfd.verseguide.com/#/customize/panels/values) covers your seat, location and proximity warnings. The supplied panels have no nearby-contact list or full crew roster.

</details>

Starbuck is an independent layout. Its automatic priorities follow VerseGuide’s MIT-licensed landscape example and [published page logic](https://mfd.verseguide.com/#/customize/mfds/mfd-files). The template includes no supplier artwork, code, accounts or device settings.
