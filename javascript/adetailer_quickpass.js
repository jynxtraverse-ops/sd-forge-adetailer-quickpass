// ADetailer QuickPass: a 🎭 button beside ✨ under the txt2img preview.
//
// Clicking 🎭 marks the next ✨ request as an ADetailer run, then clicks the
// real ✨ button. Forge runs ✨'s request through window.submit_txt2img_upscale,
// which we wrap: while the mark is set, the hidden QuickPass textbox's idle
// sentinel in the outgoing args is swapped for a JSON payload (mode + the
// image's infotext) and the mark is used up.
//
// The mark has no time limit: a busy page can take as long as it needs to send
// the request. A real (user) click on ✨ clears it first, so a plain ✨ upscale
// can never be mistaken for a 🎭 run.

(function () {
    "use strict";

    const IDLE = "__adqp_idle__";
    const BUTTON_ID = "txt2img_adetailer_quickpass";
    const SOURCE_ID = "txt2img_upscale";
    const TAG = "[ADetailer QuickPass]";
    const TOOLTIP =
        "Run your armed ADetailer tabs on the current image. " +
        "Each tab uses its own prompts; blank tabs fall back to the image's original prompt.";

    let armed = false;
    let armedAt = 0;

    function wrapSubmit() {
        const original = window.submit_txt2img_upscale;
        if (typeof original !== "function" || original.__adqpWrapped) {
            return;
        }

        const wrapped = function () {
            const res = original.apply(this, arguments);
            if (!armed) {
                return res; // ordinary ✨ click
            }
            armed = false;
            const waited = Date.now() - armedAt;

            if (!Array.isArray(res)) {
                console.warn(`${TAG} unexpected request shape; this ran as a normal ✨ upscale.`);
                return res;
            }
            const slot = res.indexOf(IDLE);
            if (slot < 0) {
                console.warn(`${TAG} flag input not found; this ran as a normal ✨ upscale.`);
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
            console.info(`${TAG} 🎭 handed to Forge as an ADetailer run (request sent ${waited} ms after the click).`);
            return res;
        };

        wrapped.__adqpWrapped = true;
        window.submit_txt2img_upscale = wrapped;
    }

    // A real click on ✨ (mouse, touch or keyboard) always means a plain upscale.
    // Capture phase on the document runs before Gradio's own handler on the button;
    // the 🎭 button's programmatic source.click() is untrusted and passes through.
    function onAnyClick(event) {
        if (!armed || !event.isTrusted) {
            return;
        }
        const target = event.target && event.target.closest ? event.target.closest(`#${SOURCE_ID}`) : null;
        if (target) {
            armed = false;
            console.info(`${TAG} a ✨ click cleared the pending 🎭 run; this one is a normal upscale.`);
        }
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
            armed = true;
            armedAt = Date.now();
            console.info(`${TAG} 🎭 clicked; the next ✨ request will run ADetailer.`);
            const current = gradioApp().getElementById(SOURCE_ID) || source;
            current.click();
        });

        source.insertAdjacentElement("afterend", button);
    }

    wrapSubmit();
    document.addEventListener("click", onAnyClick, true);

    onUiLoaded(function () {
        wrapSubmit();
        addButton();
    });

    // Re-add if Gradio ever re-renders the button row.
    onAfterUiUpdate(addButton);
})();
