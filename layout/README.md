# Starbuck flight deck

Use one tablet for flight instruments, navigation, music and reminders. The first six of 16 tabs are **Flight → HUD → Wingman → Nav → Route → Jobs**. Tap a tab to jump straight there, swipe left for the next page or right to go back.

## Put Starbuck on your tablet

1. In VerseMFD 1.0.11 or later, use **Add-ons → Add from a file** for the Starbuck `.vmfd`. For a manual install, put [starbuck.json](starbuck.json) in the [VerseMFD data folder’s `mfds` directory](https://mfd.verseguide.com/#/customize/mfds/mfd-files). Use one method.
2. Choose **MFD → New MFD → From a template… → Starbuck**. This creates a copy and leaves your existing displays alone.
3. On a trusted home network, open **Status** or **Settings → Other devices**. Enable tablet access, open the address shown on your tablet and enter the pairing code. Choose **Starbuck**. Connected devices can see game data.
4. Use landscape on a 16:10 Fire tablet. Start at 100% text scale. In portrait, VerseMFD rearranges the panels. Return to landscape for the intended button positions.

## Two tablets and a phone

Import [Starbuck Stations](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/v0.1.6/Starbuck-Stations.vmfd) under **Add-ons → Add from a file**. Then use **MFD → New MFD → From a template** once for each display you want. Open VerseMFD on each device and choose a different display. Each keeps the page you select, even in combat.

| Display | Pages |
| --- | --- |
| **Starbuck Pilot** | Flight, HUD, Watch, Combat, Land, Quantum and Assists |
| **Starbuck Operations** | Nav, Route, Jobs, Wingman, Systems, Mining, Salvage, Crew, On foot and Info |
| **Starbuck Phone** | Wilma, Radio, Stations and Status. Turn the phone sideways. |

On iPhone, open the PC’s tablet address in Safari. Choose **Share → Add to Home Screen**, then open the icon and enter the code there if prompted. The phone uses your home Wi-Fi. No App Store download or developer mode is needed.

Keep the original **Starbuck** display if you also want one screen that switches pages automatically. The three extra displays work independently of GameGlass.

## Arrange your controls

The **Wingman** tab puts six panels on one page. In the MFD editor, add, move or resize individual panels like any built-in instrument. For example, place **Timers** next to **Wailing Wilma** below shields and warning lights. Pilot’s **Watch** page starts that way.

**Upgrading an older layout?** Import the new file, review **Wingman Controls** in **Add-ons → Modules**, then make a new display from the updated template. Keep the old display until the new one works. Its Radio, Stations and Wilma tabs still work with the updated module.

## Quick access

| Page | How to use it |
| --- | --- |
| Flight | Read speed, heading and altitude across the top. Check fuel, boost, shields and warnings below. |
| HUD | See shields around the FleetYards ship display. Gear, doors and engine power are live touch controls. |
| Wingman · Radio | Control playback and volume, choose a station or playlist and check Radio Chatter. Turning on AI chatter can use your configured provider. |
| Wingman · Watch | Recall the last warning category, mute or unmute Wilma, count timers or start a reminder for 5 or 15 minutes. |
| Nav · Route | Follow heading and steps or toggle overlays on Nav. Check the destination, location accuracy and daylight on Route. |
| Jobs | Tap a contract tab for its giver, current objective and completed count. Check your location, quantum destination, jurisdiction and wallet alongside it. |

[Contract tabs](https://mfd.verseguide.com/#/customize/panels/lists) show still-open jobs tracked this session, most recently changed first. Selecting one changes the display only. The game controls which job you track.

## In the field

| Page | How to use it |
| --- | --- |
| Combat | Check weapons, countermeasures and alerts. Enter a remote turret or adjust fire settings. |
| Land · Quantum | Flight instruments stay in place for landing. Manage gear and speed limits or follow jump progress and ETA. |
| On foot | Check suit oxygen, ambient air, pressure, temperature, radiation, gravity and intoxication. The movement tile distinguishes EVA from walking. |
| Mining · Salvage | Scan, activate mining modules or adjust salvage heads. The stock Mining panel includes **Jettison** behind two taps. |
| Systems | Read power and warnings, select an operator mode or use ATC, docking, ping and hail. |
| Crew | Check your seat, ship, defenses and turret access. On foot, gestures take their place. Head tracking, VR and FOIP controls stay along the bottom. |
| Assists | Adjust flight assists, light amplification and HUD options. Speed and G instruments fill the feedback strip when its signal is missing. |
| Menu | Review session data, location, performance and diagnostics. |

**Automatic switching** waits one second for a new mode. A manual choice stays until that mode changes. Turn off **MFD → Page logic** to keep switching manual.

**HUD, Systems, Crew and Assists open by hand.** Page changes never send game actions. With game actions enabled, a single tap can change engine power, engage quantum travel or switch off a flight assist.

## If a page is empty

The template references panels by ID. Check **Add-ons → Modules** for the relevant module and review its permissions.

- **Wingman Controls** connects [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman), [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma), [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) and Radio Chatter. Enable only the skills you want. Follow the [Wingman setup](../README.md#optional-tablet). Each panel shows its own reply for up to 20 seconds. If you see **CHECK**, verify the result in Wingman before tapping again.
- **VerseGuide** supplies Nav, Route and the location card on Jobs. Connect VerseGuide Desktop and start directions. Some panels also toggle their matching desktop overlay when tapped.
- **FleetYards** supplies HUD. **Download ship pictures** in its settings is optional. A tablet browser may show a symbol in place of artwork.

<details>
<summary>What stayed off the tablet</summary>

Starbuck uses 52 of the 76 stock panels. Of the remaining 24, 18 repeat instruments or readings already visible on these pages. The two recent-change displays have limited tablet support. Four panels bundle actions that are easy to hit by mistake.

- **You · Actions** includes a one-tap helmet toggle alongside inventory and flashlight.
- **Systems · Power**, **Doors** and **Emergency** include main power, locks, ejection and self-destruct.

The [published value list](https://mfd.verseguide.com/#/customize/panels/values) covers your seat, location and proximity warnings. The supplied panels have no nearby-contact list or full crew roster.

</details>

Starbuck is an independent layout. Its automatic priorities follow VerseGuide’s MIT-licensed landscape example and [published page logic](https://mfd.verseguide.com/#/customize/mfds/mfd-files). The template includes no supplier artwork, code, accounts or device settings.
