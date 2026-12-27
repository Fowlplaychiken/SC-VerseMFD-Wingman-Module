# Build the Windows setup ZIP

Players can [download the finished ZIP](../README.md#connect-the-panels). Release maintainers use Python 3.11 and run `python kit.py` from the repository root. The output is `dist/VerseMFD-Wingman-Setup.zip`. Start with an empty output directory or use `--out` to select another. Installing from the extracted ZIP works offline.

## When a skill changes

1. Start from a reviewed **public release**. Keep the skill’s original license and dependency notices. Never bundle an installed skill folder, a player profile or a private build.
2. In [skills.json](skills.json), pin the new version, ZIP digest and immutable commit for downloads kept in Git. Build Navigation directly from this checkout. Add the previous release’s verified file fingerprint to `upgrade_from` so setup can recognize clean upgrades. The fingerprint comes from the previous ZIP’s `skills.json` after checking its archive and files.
3. Check each dependency on a clean Wingman profile and with the other skills already present. The four folders must have distinct Wingman names. Standalone skills keep their own imports. The builder rejects differences in the shared panel reader.
4. Run `python kit.py --cache PATH` with the pinned ZIPs and websockets wheel. Compare its SHA-256 with a fresh online build. Set `WINGMAN_KIT_CACHE` to the same folder, run `python -m pytest -q` with the project dependencies available, then run `node --test tests/*.cjs` with a shell or Node version that expands the pattern.
5. Check the release links in the README, layout and guide. Publish the complete kit before updating a Marketplace module that needs the new skill. Recheck the downloadable bytes, the published Controls version and the upgrade path.

To preview an installation on Windows, run `& '.\Install Skills.ps1' -CheckOnly -Quiet` in the extracted folder. Review any skipped copies manually. Setup never changes a player’s selected skills, saved settings or VerseMFD permissions.
