# ADetailer QuickPass (Forge)

Adds a 🎭 button next to ✨ under the txt2img preview. It runs your armed
ADetailer tabs on the image you're previewing, with no new diffusion pass.

- **Armed** = tab enabled *and* a detector model picked. Tabs left on `None` are skipped.
- ADetailer's master checkbox can stay off; 🎭 switches it on for that one run only.
- Each tab uses its own positive/negative prompt. Blank tabs and `[PROMPT]` use the
  **image's original prompt** (read from its metadata), not whatever's in the main box now.
- Seed comes from the image. Steps / CFG / sampler come from the tab's override
  toggles, else the main txt2img settings, same as a normal ADetailer run.
- The result replaces the previewed image in the gallery and saves like a ✨ upscale.
- If no tab is armed, the image comes back untouched, isn't re-saved, and a note
  appears under the preview.

txt2img only. Plain ✨ clicks are never affected.

## Files
- `scripts/adetailer_quickpass.py`: hooks the ✨ job (hires off, sampling skipped,
  original prompt restored, ADetailer forced on, armed-tab guard).
- `javascript/adetailer_quickpass.js`: the 🎭 button, which tags the ✨ request.

## Install
Needs Stable Diffusion WebUI Forge with ADetailer installed.

- **Forge:** Extensions → Install from URL → `https://github.com/jynxtraverse-ops/sd-forge-adetailer-quickpass` → Install, then restart Forge.
- **Or by hand:** in Forge's `extensions` folder run
  `git clone https://github.com/jynxtraverse-ops/sd-forge-adetailer-quickpass` and restart Forge.

Updating later: Extensions → Installed → Check for updates, or `git pull` inside the folder.

