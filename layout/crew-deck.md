# Crew Deck

Keep Discord audio, alerts and timers together while you fly. On foot, vitals replace the ship instruments. The tablet controls stay in the same place.

![Illustrated Crew tab with turrets, scanning, warnings, timers and Voice Comms](../docs/crew-deck.svg)

## Choose a template

| Screen | Template | Behavior |
| --- | --- | --- |
| One tablet | Crew Deck | Switches pages as you play. Choose **Crew** for comms. |
| Two tablets | Crew Pilot and Crew Operations | Same tabs, independent selection. Keep **Flight** open on one and **Crew** on the other. |
| Landscape phone | Crew Compact | Tap the five large tabs at the top or swipe between pages. **Crew** pairs Voice Comms with vitals. **Radio** uses the full width. |

## Add it to VerseMFD

1. Install [Wingman Controls from Flight Deck](README.md#choose-one-file) and [Voice Comms](https://github.com/Fowlplaychiken/VerseMFD-Discord-Voice#set-up-on-windows) on the same Windows PC. Start the Voice Comms companion. For radio, timers and alerts, follow [Wingman setup](../README.md#add-a-display).
2. [Download one layout file](https://github.com/Fowlplaychiken/SC-VerseMFD-Wingman-Module/releases/tag/displays-v0.1.5). Choose **Crew-Deck.vmfd** if both modules came from GitHub. Choose **Crew-Deck-Marketplace.vmfd** if you installed both [Wingman Controls](https://mfd.verseguide.com/#/marketplace/modules?open=wingman-controls-dbz6t) and [Voice Comms](https://mfd.verseguide.com/#/marketplace/modules?open=voice-comms-4x81p) from Marketplace. Neither file installs modules. If you mix sources, add the **Voice Comms** panel to an existing page instead.
3. In VerseMFD 1.0.12 or later choose **Add-ons → Add from a file**, then **MFD → New MFD → From a template**. Select a Crew template. Keep your current display until you have [paired and tried the new one](README.md#pair-over-wi-fi).

**Off**, **Lower** and **Silence** affect only [SC Radio](https://github.com/Fowlplaychiken/SC-Radio-Wingman/blob/NewRepo/docs/usage.md#make-room-for-voice-chat-on-windows) with its optional Discord setting enabled. **Lower** plays at a quarter of your chosen level. The meter reacts to Discord output, including notifications. Speaker names and microphone controls need separate [Discord approval](https://github.com/Fowlplaychiken/VerseMFD-Discord-Voice/blob/NewRepo/docs/discord-access.md).

Use a trusted screen. Voice Comms sends no game inputs. Standard game panels keep their normal controls, including seat and tracking actions.
