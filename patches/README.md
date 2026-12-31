# Enhancement contract

features.json schema 1 ties a feature set to the US serial and exact track digest. Each entry has a unique key, display label and status. Optional requires and conflicts list other keys. Section.Key values are scalar DuckStation settings applied after the base profile. The launcher reads the shipped manifest as trusted source. Imported user profiles can select known features only. Keep adapter changes and binary compatibility checks in src/profiles.py and src/launch.py.

The reversible proof of concept is **Sharpen shader**. It enables one postprocessing stage using the emulator's own simple-sharpen shader. Toggle off to regenerate the private INI without that stage. Texture correction depends on PGXP geometry. Switching off geometry clears its dependent. Fixed 4:3 conflicts with Wide camera. Pick Original for a clean baseline.

## Experimental camera

The local test used [TheCandidate's SLUS-00597 entry](https://forums.pcsx2.net/Thread-PSOne-Widescreen-Patches?page=128). The payload stays private. This release has no downloader or generic stretch fallback. Wide needs the exact verified local file under local/SLUS-00597/patches/SLUS-00597.cht. The adapter checks its normalized hash, sets a named per-game enable and requests 16:9 with 4:3 for 24-bit scenes. It refuses to overwrite an unfamiliar game override. Disabling wide clears the managed override at next launch. Reboot via Play. Avoid state shortcuts across mode changes. The feature remains experimental pending broader visual tests, original-value checks and distribution review.
