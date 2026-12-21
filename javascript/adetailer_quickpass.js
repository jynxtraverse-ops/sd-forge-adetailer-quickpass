// ADetailer QuickPass: a 🎭 button beside ✨ under the txt2img preview.
//
// Clicking 🎭 arms a short-lived flag, then clicks the real ✨ button. Forge
// runs ✨'s request through window.submit_txt2img_upscale, which we wrap: when
// the flag is fresh, the hidden QuickPass textbox's idle sentinel in the
// outgoing args is swapped for a JSON payload (mode + the image's infotext).
// A plain ✨ click never carries the payload, so hires-fix upscales stay normal.

(function () {
    "use strict";

    const IDLE = "__adqp_idle__";
    const BUTTON_ID = "txt2img_adetailer_quickpass";
    const SOURCE_ID = "txt2img_upscale";
    const ARM_WINDOW_MS = 1000;
    const TOOLTIP =
        "Run your armed ADetailer tabs on the current image. " +
        "Each tab uses its own prompts; blank tabs fall back to the image's original prompt.";

    let armedAt = 0;

    function wrapSubmit() {
        const original = window.submit_txt2img_upscale;
        if (typeof original !== "function" || original.__adqpWrapped) {
            return;
        }

        const wrapped = function () {
            const res = original.apply(this, arguments);
            const fresh = armedAt !== 0 && Date.now() - armedAt < ARM_WINDOW_MS;
            armedAt = 0;
            if (!fresh || !Array.isArray(res)) {
                return res; // ordinary ✨ click
            }

            const slot = res.indexOf(IDLE);
            if (slot < 0) {
                console.warn("[ADetailer QuickPass] flag input not found; this ran as a normal ✨ upscale.");
                return res;
            }

            let infotext = null;
            try {
                const info = JSON.parse(res[3]);
                const index = res[2];
                if (info && Array.isArray(info.infotexts) && index >= 0 && index < info.infotexts.length) {
                    infotext = info.infotexts[index];
                }
            } catch (e) {
                // no generation info yet; Python falls back to the image's own metadata
            }

            res[slot] = JSON.stringify({mode: "adetailer", infotext: infotext});
            return res;
        };

        wrapped.__adqpWrapped = true;
        window.submit_txt2img_upscale = wrapped;
    }

    function addButton() {
        const app = gradioApp();
        if (app.getElementById(BUTTON_ID)) {
            return;
        }

        const source = app.getElementById(SOURCE_ID);
        if (!source) {
            return;
        }

        const button = source.cloneNode(true);
        button.id = BUTTON_ID;
        button.textContent = "🎭";
        button.title = TOOLTIP;
        button.setAttribute("aria-label", "Run ADetailer on the current image");
        button.addEventListener("click", function (event) {
            event.preventDefault();
            event.stopPropagation();
            wrapSubmit();
            armedAt = Date.now();
            source.click();
        });

        source.insertAdjacentElement("afterend", button);
    }

    wrapSubmit();

    onUiLoaded(function () {
        wrapSubmit();
        addButton();
    });

    // Re-add if Gradio ever re-renders the button row.
    onAfterUiUpdate(addButton);
})();
