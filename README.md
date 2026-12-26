# Wingman Navigation

Give the [Wingman AI](https://www.wingman-ai.com/) voice assistant a destination in Star Citizen, or use [VerseMFD](https://mfd.verseguide.com/) on a phone or tablet to follow a route, tune music and check warnings.

**[Download the Windows preview](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/tag/v0.1.17)** · [Choose a Marketplace add-on](docs/guide.md#which-add-on-do-i-need) · [Display layouts](layout/README.md)

![One compact radio with station picker and volume above warnings, reminders, vitals, fuel and shields](docs/flight-deck.svg)

## Start with voice

1. Download the `wingman_navigation` ZIP. Quit Wingman and extract the `wingman_navigation` folder into `%APPDATA%\ShipBit\WingmanAI\custom_skills`.
2. Reopen Wingman, enable **Wingman Navigation** on your assistant and say **“Set up navigation.”**
3. Try **“Find New Babbage in VerseGuide.”** Pick a result and send directions to [VerseGuide Desktop](https://apps.microsoft.com/detail/9PNN60CC01N4). For the in-game map, [see the separate Starmap option](docs/guide.md#choose-a-destination).

**Want spoken directions?** Say **“Open the Wingman Navigation listing”** or [get the bridge from VerseMFD](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-nav-7n9km). [Connect it](docs/guide.md#connect-the-bridge) to hear turns and arrival estimates. Desktop overlays and tablet controls work independently.

Using Wingman’s built-in cockpit? [Check the telemetry setting](docs/guide.md#wingman-telemetry-and-cockpit) if directions pause after an update.

## Add a display

1. Add [Wingman Controls](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-controls-dbz6t) from the Marketplace. [Download Flight-Deck-Layouts.vmfd](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/download/displays-v0.1.5/Flight-Deck-Layouts.vmfd) and import it under **Add-ons → Add from a file**. Already using the full **Flight-Deck.vmfd** bundle? Skip this step to avoid duplicate controls.
2. Choose **MFD → New MFD → From a template**. Pick **Flight Deck** for a tablet or **Compact** for a landscape phone. Under **Other devices**, pair the display on trusted Wi-Fi.
3. Enable **Tablet controls** for one assistant, allow **Wingman Controls** in VerseMFD and ask **“Check tablet controls.”**

The **Wingman** tab works with these optional skills on the same assistant. The illustration shows the controls bundled with this preview.

| Skill | What you get |
| --- | --- |
| [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman) | Browse your stations, see song titles and adjust volume on one panel. |
| [Enhanced Timers](https://github.com/Fowlplaychiken/wingman-enhanced-timers) | Start a reminder and see the next countdown. |
| [Wailing Wilma](https://github.com/Fowlplaychiken/Wailing-Wilma) | See current ship warnings and recall the last spoken alert. |

**Using Discord?** [Crew Deck](layout/crew-deck.md) adds an optional [Voice Comms](https://mfd.verseguide.com/#/marketplace/modules?open=voice-comms-4x81p) panel beside the crew instruments. It can lower SC Radio when Discord plays sound.

The Wingman buttons control your assistant. Other VerseMFD pages can send game inputs.

[Help and privacy](docs/guide.md#privacy-and-removal) · [License](LICENSE)
