"""
ADetailer QuickPass for Stable Diffusion WebUI Forge.

Adds a 🎭 button next to ✨ under the txt2img preview. It rides the ✨
(txt2img_upscale) pipeline, then:
  * turns hires fix off for that one job,
  * skips sampling and hands the previewed image straight through,
  * restores the image's ORIGINAL prompt / negative prompt from its infotext,
    so blank ADetailer tabs and [PROMPT] use what the image was made with,
  * switches ADetailer's master toggle on for that one job,
so ADetailer's postprocess_image runs every armed tab (model picked + tab
enabled) on the previewed image, exactly as it would after a normal generation.

The JS side tags the ✨ request by swapping this script's hidden textbox
value (IDLE sentinel) for a JSON payload. A plain ✨ click always carries the
sentinel, so normal hires-fix upscales are never touched.
"""

from __future__ import annotations

import json
import re

import gradio as gr
import numpy as np
import torch

from modules import images, processing, scripts

try:
    from modules.infotext_utils import re_param
except Exception:  # very old / divergent forks
    re_param = re.compile(r'\s*(\w[\w \-/]+):\s*("(?:\\.|[^\\"])+"|[^,]*)(?:,|$)')


TITLE = "ADetailer QuickPass"
IDLE = "__adqp_idle__"
TAG = "[-] ADetailer QuickPass:"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def read_payload(flag) -> dict | None:
    if not isinstance(flag, str) or not flag.startswith("{"):
        return None
    try:
        data = json.loads(flag)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("mode") != "adetailer":
        return None
    return data


def split_infotext_prompts(infotext: str) -> tuple[str, str] | None:
    """Return (prompt, negative_prompt) exactly as stored in an infotext.

    Mirrors the prompt-splitting part of parse_generation_parameters but skips
    its style extraction, so the stored prompt comes back whole and untouched.
    """
    if not isinstance(infotext, str) or not infotext.strip():
        return None

    *lines, lastline = infotext.strip().split("\n")
    if len(re_param.findall(lastline)) < 3:
        lines.append(lastline)

    prompt = ""
    negative = ""
    in_negative = False
    for line in lines:
        line = line.strip()
        if line.startswith("Negative prompt:"):
            in_negative = True
            line = line[16:].strip()
        if in_negative:
            negative += ("" if negative == "" else "\n") + line
        else:
            prompt += ("" if prompt == "" else "\n") + line

    return prompt, negative


def find_adetailer(p):
    runner = getattr(p, "scripts", None)
    if runner is None:
        return None
    for script in runner.alwayson_scripts:
        if type(script).__name__ == "AfterDetailerScript":
            return script
    for script in runner.alwayson_scripts:  # fallback: match by title
        try:
            if str(script.title()).strip().lower() == "adetailer":
                return script
        except Exception:
            continue
    return None


def is_tab_armed(tab: dict) -> bool:
    # Same rule as ADetailerArgs.need_skip(), inverted.
    model = tab.get("ad_model", "None")
    return bool(model) and model != "None" and tab.get("ad_tab_enable", True) is not False


def image_to_decoded_samples(image):
    """PIL image -> the [-1, 1] CHW float batch Forge expects from an already-decoded sample.

    The +0.5 centres each value inside its uint8 bucket, so Forge's
    `(x + 1) / 2 * 255 -> astype(uint8)` round trip lands back on the exact
    original pixel instead of truncating some of them down a shade.
    """
    arr = np.asarray(image.convert("RGB"), dtype=np.float32)
    arr = (arr + 0.5) / 255.0 * 2.0 - 1.0
    tensor = torch.from_numpy(np.ascontiguousarray(np.moveaxis(arr, 2, 0)))
    samples = processing.DecodedSamples()
    samples.append(tensor)
    return samples


# --------------------------------------------------------------------------- #
# script
# --------------------------------------------------------------------------- #

class ADetailerQuickPassScript(scripts.Script):
    create_group = False
    sorting_priority = -1000

    def title(self):
        return TITLE

    def show(self, is_img2img):
        return False if is_img2img else scripts.AlwaysVisible

    def ui(self, is_img2img):
        flag = gr.Textbox(
            value=IDLE,
            visible=False,
            label="ADetailer QuickPass flag",
            elem_id="adqp_flag_txt2img",
        )
        return [flag]

    def before_process(self, p, *args):
        if getattr(p, "_adqp_applied", False):
            return  # ADetailer re-runs before_process on a copy of p
        if not getattr(p, "txt2img_upscale", False):
            return

        payload = read_payload(args[0] if args else None)
        if payload is None:
            return  # an ordinary ✨ click

        p._adqp_applied = True

        source = getattr(p, "firstpass_image", None)
        if source is None:
            # Practically unreachable (Forge validates the gallery first); fall
            # back to plain ✨ behaviour rather than guessing.
            self.note(p, "no source image came through, so this ran as a normal ✨ upscale.")
            return

        # 1. No hires fix for this job, and no stray hires metadata.
        p.enable_hr = False
        p.extra_generation_params.pop("Original Size", None)

        # 2. The image's own prompt feeds blank ADetailer tabs and [PROMPT].
        prompts = split_infotext_prompts(payload.get("infotext"))
        if prompts is None:
            try:
                raw, _ = images.read_info_from_image(source)
            except Exception:
                raw = None
            prompts = split_infotext_prompts(raw)

        if prompts is not None:
            p.prompt, p.negative_prompt = prompts
            p.styles = []  # styles are already baked into the stored prompt
        else:
            self.note(p, "couldn't read the image's original prompt, so blank tabs used the current txt2img prompt.")

        # 3. ADetailer: make sure it exists and at least one tab is armed.
        ad = find_adetailer(p)
        if ad is None or ad.args_from is None:
            self.note(p, "ADetailer isn't loaded in txt2img; image left unchanged and not re-saved.")
            self.make_noop(p, source)
            return

        script_args = list(p.script_args)
        ad_args = script_args[ad.args_from:ad.args_to]
        armed = [a for a in ad_args if isinstance(a, dict) and is_tab_armed(a)]

        if not armed:
            self.note(p, "no ADetailer tab is armed (pick a detector model on an enabled tab); image left unchanged and not re-saved.")
            self.make_noop(p, source)
            return

        # 4. Flip ADetailer's master switch on for this job only.
        if ad_args and isinstance(ad_args[0], bool):
            script_args[ad.args_from] = True
            p.script_args = tuple(script_args)

        # 5. Skip diffusion: the previewed image *is* the "sample".
        p.sample = lambda *a, **k: image_to_decoded_samples(source)

        names = ", ".join(str(a.get("ad_model")) for a in armed)
        print(f"{TAG} running {len(armed)} ADetailer tab(s) on the previewed image ({names}).")

    # ------------------------------------------------------------------ #

    @staticmethod
    def note(p, message: str):
        print(f"{TAG} {message}")
        try:
            p.comment(f"ADetailer QuickPass: {message}")
        except Exception:
            pass

    @staticmethod
    def make_noop(p, source):
        """Hand the image back untouched without writing a duplicate to disk."""
        p.enable_hr = False
        p.do_not_save_samples = True
        p.sample = lambda *a, **k: image_to_decoded_samples(source)
