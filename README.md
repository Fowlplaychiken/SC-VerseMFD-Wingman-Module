# Wingman Navigation and Tablet Controls

Give the [Wingman AI](https://www.wingman-ai.com/) voice assistant a destination in Star Citizen, or use [VerseMFD](https://mfd.verseguide.com/) on a phone or tablet to follow a route, tune music and check warnings.

**[Download the Windows setup ZIP](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/latest/download/VerseMFD-Wingman-Setup.zip)** · [Manual setup](docs/guide.md#install-by-hand) · [Display layouts](layout/README.md)

**“Open Wingman” even though it’s open?** The panels need the **Wingman Navigation** skill inside Wingman AI. The setup ZIP includes it, SC Radio, Enhanced Timers, Wailing Wilma and the display files. Keep your existing panels.

**Updating?** Use the same ZIP. The installer backs up recognized older skills and leaves customized copies alone. Your radio stays muted when switching stations, and reconnecting a display keeps the countdown you already started.

![One compact radio with station picker and volume above warnings, reminders, vitals, fuel and shields](docs/flight-deck.svg)

## Connect the panels

1. Open [Wingman AI](https://www.wingman-ai.com/) and [VerseMFD from Microsoft Store](https://apps.microsoft.com/detail/9NM4M4D0R6M6) once on the same PC. Quit Wingman completely.
2. **Extract All** from the ZIP. Open **START HERE.html** for the offline guide. Right-click **Install Skills.ps1 → Run with PowerShell**, or [copy the folders by hand](docs/guide.md#install-by-hand).
3. Reopen Wingman. On **one assistant**, enable **Wingman Navigation & Tablet Controls**. Turn on **Tablet controls** in its settings and save. Enable **SC Radio** on the same assistant.
4. In **VerseMFD → Add-ons → Modules**, allow **Wingman Controls**. [No panels yet?](#add-a-display) Ask Wingman **“Check tablet controls.”** Listen for **“connected”** and **“SC Radio.”**

You can test before starting the game. Tap **Next** to preview your own stations and **Tune** to play one. [Connection help](docs/guide.md#check-the-panels)

## Start with voice

Say **“Set up navigation”** and try **“Find New Babbage in VerseGuide.”** Pick a result and send directions to [VerseGuide Desktop](https://apps.microsoft.com/detail/9PNN60CC01N4). For the in-game map, [see the separate Starmap option](docs/guide.md#choose-a-destination).

**Want spoken directions?** Say **“Open the Wingman Navigation listing”** or [get the bridge from VerseMFD](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-nav-7n9km). [Connect it](docs/guide.md#connect-the-bridge) to hear turns and arrival estimates. Desktop overlays and tablet controls work independently.

**Want GPS checks while you fly?** Say **“Start auto GPS”** and then **“Confirm auto GPS.”** Wingman checks VerseGuide every 30 seconds until you leave the pilot seat or say **“Stop auto GPS.”** [Change the interval or get a new fix](docs/guide.md#auto-gps).

**Flying with Wingman telemetry on?** Try **“Read the landing radar,” “Check quantum suite”** or **“Read the power panel.”** These [local readouts](docs/guide.md#flight-instruments) work without a tablet.

Using Wingman’s built-in cockpit? [Check the telemetry setting](docs/guide.md#wingman-telemetry-and-cockpit) if directions pause after an update.

## Add a display

1. Under **Add-ons → Add from a file**, choose one file from **Displays** in the ZIP. Use **Flight-Deck.vmfd** for a first install. Already have Marketplace Controls? Use **Flight-Deck-Layouts.vmfd** for templates only. Skip both if you like your existing display.
2. Choose **MFD → New MFD → From a template**. Pick **Flight Deck** for a tablet or **Compact** for a landscape phone. Under **Other devices**, pair the display on trusted Wi-Fi.
3. Enable **Tablet controls** for one assistant, allow **Wingman Controls** in VerseMFD and ask **“Check tablet controls.”**

These optional skills are included. Enable only what you use on the same assistant.

| Skill | What you get |
| --- | --- |
| [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman) | Browse stations and adjust volume. To play **Flight Mix**, select MP3 or WAV files under **SC Radio → Personal playlist**, then choose **Flight Mix → Tune**. Windows x64 playback is included. |
| [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) | Start a reminder and see the countdown. Finish existing timers and disable the built-in **Timer** before enabling this skill. |
| [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma) | See current ship warnings and recall the last spoken alert. |

**Using Discord?** [Crew Deck](layout/crew-deck.md) adds an optional [Voice Comms](https://mfd.verseguide.com/#/marketplace/modules?open=voice-comms-4x81p) panel beside the crew instruments. It can lower SC Radio when Discord plays sound.

The Wingman buttons control your assistant. Other VerseMFD pages can send game inputs.

[Help and privacy](docs/guide.md#privacy-and-removal) · [License](LICENSE)
