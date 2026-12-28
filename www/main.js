$(document).ready(function () {

    const chatButton =
        document.getElementById("ChatBtn");

    const historyPeek =
        document.getElementById("HistoryPeek");

    let historyPeekTimer = null;


    function showHistoryPeek() {
        if (
            !historyPeek ||
            document.body.classList.contains(
                "history-open"
            )
        ) {
            return;
        }

        clearTimeout(historyPeekTimer);

        historyPeek.classList.add(
            "is-visible"
        );

        historyPeek.setAttribute(
            "aria-hidden",
            "false"
        );
    }


    function hideHistoryPeekDelayed() {
        clearTimeout(historyPeekTimer);

        historyPeekTimer = setTimeout(
            () => {
                if (
                    historyPeek &&
                    !historyPeek.matches(":hover") &&
                    (!chatButton ||
                        !chatButton.matches(":hover"))
                ) {
                    historyPeek.classList.remove(
                        "is-visible"
                    );

                    historyPeek.setAttribute(
                        "aria-hidden",
                        "true"
                    );
                }
            },
            180
        );
    }


    if (chatButton) {
        chatButton.addEventListener(
            "mouseenter",
            showHistoryPeek
        );

        chatButton.addEventListener(
            "mouseleave",
            hideHistoryPeekDelayed
        );
    }


    if (historyPeek) {
        historyPeek.addEventListener(
            "mouseenter",
            showHistoryPeek
        );

        historyPeek.addEventListener(
            "mouseleave",
            hideHistoryPeekDelayed
        );
    }

    if (historyPeek) {
        historyPeek.addEventListener(
            "click",
            function () {
                openHistorySidebar();
            }
        );
    }

    function prepareSiriWave() {
        const conversationViewer =
            document.getElementById(
                "ConversationViewer"
            );

        const inConversation =
            conversationViewer &&
            conversationViewer.classList.contains(
                "is-visible"
            );

        /*
         * When continuing an existing conversation,
         * keep the conversation viewer on screen.
         * Do not switch to the legacy full-screen SiriWave UI.
         */
        if (inConversation) {
            if (
                typeof window.showConversationVoiceStatus ===
                "function"
            ) {
                window.showConversationVoiceStatus(
                    "Listening..."
                );
            }

            return;
        }

        // Normal JARVIS HUD microphone behavior.
        $("#Oval").attr("hidden", true);
        $("#SiriWave").attr("hidden", false);

        $("#HoodResponse").attr("hidden", true);

        $("#SiriWave .siri-message").show();
        $("#SiriWave #siri-container").show();
    }


    function ShowSiriWave() {
        prepareSiriWave();
    }

    eel.expose(ShowSiriWave);


    /* =========================================================
       HISTORY SIDEBAR
       ========================================================= */

    function openHistorySidebar() {
        const sidebar =
            document.getElementById("HistorySidebar");

        const backdrop =
            document.getElementById("HistoryBackdrop");

        if (!sidebar || !backdrop) {
            return;
        }

        document.body.classList.add("history-open");

        sidebar.classList.add("is-open");
        backdrop.classList.add("is-visible");

        sidebar.setAttribute(
            "aria-hidden",
            "false"
        );

        backdrop.setAttribute(
            "aria-hidden",
            "false"
        );

        if (
            typeof window.refreshConversationHistory ===
            "function"
        ) {
            window.refreshConversationHistory();
        }
    }


    function closeHistorySidebar() {
        const sidebar =
            document.getElementById("HistorySidebar");

        const backdrop =
            document.getElementById("HistoryBackdrop");

        if (!sidebar || !backdrop) {
            return;
        }

        document.body.classList.remove(
            "history-open"
        );

        sidebar.classList.remove("is-open");
        backdrop.classList.remove("is-visible");

        sidebar.setAttribute(
            "aria-hidden",
            "true"
        );

        backdrop.setAttribute(
            "aria-hidden",
            "true"
        );
    }


    function toggleHistorySidebar() {
        const sidebar =
            document.getElementById("HistorySidebar");

        if (
            sidebar &&
            sidebar.classList.contains("is-open")
        ) {
            closeHistorySidebar();
        } else {
            openHistorySidebar();
        }
    }


    window.openHistorySidebar =
        openHistorySidebar;

    window.closeHistorySidebar =
        closeHistorySidebar;


    $("#ChatBtn").on(
        "click",
        function () {
            toggleHistorySidebar();
        }
    );


    $("#HistoryCloseBtn").on(
        "click",
        function () {
            closeHistorySidebar();
        }
    );


    $("#HistoryBackdrop").on(
        "click",
        function () {
            closeHistorySidebar();
        }
    );


    /* =========================================================
       CONVERSATION VIEWER
       ========================================================= */

    function openConversationViewer(title) {
        const viewer =
            document.getElementById(
                "ConversationViewer"
            );

        const titleElement =
            document.getElementById(
                "ConversationViewerTitle"
            );

        if (!viewer) {
            return;
        }

        if (titleElement) {
            titleElement.textContent =
                title || "Conversation";
        }

        const oval =
            document.getElementById("Oval");

        if (oval) {
            oval.classList.add(
                "conversation-mode"
            );
        }

        viewer.classList.add(
            "is-visible"
        );

        viewer.setAttribute(
            "aria-hidden",
            "false"
        );
    }


    function closeConversationViewer() {
        const viewer =
            document.getElementById(
                "ConversationViewer"
            );

        if (!viewer) {
            return;
        }

        const oval =
            document.getElementById("Oval");

        if (oval) {
            oval.classList.remove(
                "conversation-mode"
            );

            // ShowHood() hides both the normal HUD and SiriWave while the
            // transcript viewer is active. Restore the normal HUD when the
            // viewer closes (including via Escape), or the app can be left
            // with every main view hidden and appear completely black.
            oval.hidden = false;
            oval.removeAttribute("hidden");
        }

        const siriWave = document.getElementById("SiriWave");
        if (siriWave) {
            siriWave.hidden = true;
            siriWave.setAttribute("hidden", "");
        }

        viewer.classList.remove(
            "is-visible"
        );

        viewer.setAttribute(
            "aria-hidden",
            "true"
        );
    }


    window.openConversationViewer =
        openConversationViewer;

    window.closeConversationViewer =
        closeConversationViewer;


    $("#ConversationViewerClose").on(
        "click",
        function () {
            closeConversationViewer();
        }
    );

    // Keep chat switching available while continuing an existing conversation.
    // The history sidebar is layered above the viewer and selecting a chat
    // loads it into the same transcript workspace.
    $("#ConversationViewerHistory").on(
        "click",
        function () {
            openHistorySidebar();
        }
    );


    $(document).on(
        "keydown",
        function (event) {

            if (event.key !== "Escape") {
                return;
            }

            const settings =
                document.getElementById(
                    "SettingsPanel"
                );

            if (
                settings &&
                settings.classList.contains(
                    "is-open"
                )
            ) {
                closeSettingsPanel();
                return;
            }
            const sidebar =
                document.getElementById(
                    "HistorySidebar"
                );

            if (
                sidebar &&
                sidebar.classList.contains("is-open")
            ) {
                closeHistorySidebar();
                return;
            }

            const viewer =
                document.getElementById(
                    "ConversationViewer"
                );

            if (
                viewer &&
                viewer.classList.contains("is-visible")
            ) {
                closeConversationViewer();
            }
        }
    );

    /* =========================================================
   SETTINGS
   ========================================================= */

    const settingsPanel =
        document.getElementById(
            "SettingsPanel"
        );

    const settingsBackdrop =
        document.getElementById(
            "SettingsBackdrop"
        );


    async function loadSettings() {
        try {
            const settings =
                await eel.getSettings()();

            if (!settings) {
                return;
            }

            $("#SettingsVoiceEnabled").prop(
                "checked",
                settings.voice_enabled !== false
            );

            $("#SettingsVoiceEn").val(settings.voice_en || "");
            $("#SettingsVoiceHi").val(settings.voice_hi || "");
            $("#SettingsVoiceSpeed").val(String(settings.voice_speed || ""));
            $("#SettingsVisionScreen").prop("checked", settings.vision_screen === true);
            $("#SettingsVisionCamera").prop("checked", settings.vision_camera === true);
            $("#SettingsResponseLanguage").val(
                settings.response_language ||
                "auto"
            );

        } catch (error) {
            console.error(
                "Settings loading failed:",
                error
            );
        }
    }


    async function saveSettings(extra = {}) {
        try {
            const settings = {
                ...extra,
                voice_enabled:
                    $("#SettingsVoiceEnabled")
                        .prop("checked"),

                response_language:
                    $("#SettingsResponseLanguage")
                        .val(),

            };

            const result =
                await eel.saveSettings(
                    settings
                )();

            const status =
                document.getElementById(
                    "SettingsSaveStatus"
                );

            if (
                result &&
                result.success
            ) {
                if (status) {
                    status.textContent =
                        "Settings saved";

                    status.classList.add(
                        "is-visible"
                    );

                    setTimeout(() => {
                        status.classList.remove(
                            "is-visible"
                        );
                    }, 1800);
                }
            } else {
                throw new Error("Settings were not saved.");
            }

        } catch (error) {
            await loadSettings();
            const status = document.getElementById("SettingsSaveStatus");
            if (status) {
                status.textContent = "Settings could not be saved. Check your preferences.";
                status.classList.add("is-visible");
            }
            console.error(
                "Settings save failed:",
                error
            );
        }
    }


    function openSettingsPanel() {
        if (
            !settingsPanel ||
            !settingsBackdrop
        ) {
            return;
        }

        loadSettings();

        settingsPanel.classList.add(
            "is-open"
        );

        settingsBackdrop.classList.add(
            "is-visible"
        );

        settingsPanel.setAttribute(
            "aria-hidden",
            "false"
        );

        settingsBackdrop.setAttribute(
            "aria-hidden",
            "false"
        );

        document.body.classList.add(
            "settings-open"
        );
    }


    function closeSettingsPanel() {
        if (
            !settingsPanel ||
            !settingsBackdrop
        ) {
            return;
        }

        settingsPanel.classList.remove(
            "is-open"
        );

        settingsBackdrop.classList.remove(
            "is-visible"
        );

        settingsPanel.setAttribute(
            "aria-hidden",
            "true"
        );

        settingsBackdrop.setAttribute(
            "aria-hidden",
            "true"
        );

        document.body.classList.remove(
            "settings-open"
        );
    }


    window.openSettingsPanel =
        openSettingsPanel;

    window.closeSettingsPanel =
        closeSettingsPanel;


    $("#SettingsBtn").on(
        "click",
        function () {
            openSettingsPanel();
        }
    );


    $("#ConversationSettingsBtn").on(
        "click",
        function () {
            openSettingsPanel();
        }
    );


    $("#SettingsCloseBtn").on(
        "click",
        function () {
            closeSettingsPanel();
        }
    );


    $("#SettingsBackdrop").on(
        "click",
        function () {
            closeSettingsPanel();
        }
    );


    $("#SettingsVoiceEnabled").on(
        "change",
        function () {
            saveSettings();
        }
    );


    $("#SettingsResponseLanguage").on(
        "change",
        function () {
            saveSettings();
        }
    );


    const preferences = {
        SettingsVoiceEn: "voice_en",
        SettingsVoiceHi: "voice_hi",
        SettingsVoiceSpeed: "voice_speed",
        SettingsVisionScreen: "vision_screen",
        SettingsVisionCamera: "vision_camera",
    };
    for (const [id, key] of Object.entries(preferences)) {
        document.getElementById(id).addEventListener("change", function () {
            const value = this.type === "checkbox" ? this.checked : this.value;
            saveSettings({[key]: value});
        });
    }

    let continuousListeningTransition = false;

    async function toggleContinuousListening() {
        if (continuousListeningTransition) {
            return;
        }

        const primaryButton = document.getElementById(
            "ContinuousListeningBtn"
        );
        const conversationButton = document.getElementById(
            "ConversationContinuousListeningBtn"
        );
        const buttons = [primaryButton, conversationButton].filter(Boolean);
        if (!buttons.length) {
            return;
        }

        const currentlyActive = buttons.some(
            (button) => button.getAttribute("aria-pressed") === "true"
        );
        const enable = !currentlyActive;
        continuousListeningTransition = true;
        buttons.forEach((button) => {
            button.disabled = true;
            button.setAttribute("aria-busy", "true");
        });

        try {
            // The backend remains the authority: it checks successful
            // authentication and guarantees a single microphone worker.
            const runtimeResult = await eel.setContinuousListening(enable)();
            if (!runtimeResult || !runtimeResult.success) {
                console.warn(
                    runtimeResult?.message ||
                    "JARVIS could not change continuous-listening state."
                );
                return;
            }

            // Persist only after the authenticated runtime transition succeeds.
            const saved = await eel.saveSettings({
                continuous_listening: enable
            })();
            if (!saved || !saved.success) {
                if (enable) {
                    await eel.setContinuousListening(false)();
                }
                console.error(
                    "Continuous-listening state could not be saved."
                );
                return;
            }

            if (typeof window.setContinuousListeningStatus === "function") {
                window.setContinuousListeningStatus(
                    enable,
                    enable ? "Listening" : "Paused"
                );
            }
        } catch (error) {
            console.error(
                "Continuous-listening control failed:",
                error
            );
        } finally {
            continuousListeningTransition = false;
            buttons.forEach((button) => {
                button.disabled = false;
                button.removeAttribute("aria-busy");
            });
        }
    }

    [
        "ContinuousListeningBtn",
        "ConversationContinuousListeningBtn"
    ].forEach((id) => {
        const button = document.getElementById(id);
        if (button) {
            button.addEventListener("click", toggleContinuousListening);
        }
    });

    $("#ContinuousListeningPauseBtn").on(
        "click",
        async function () {
            const result = await eel.saveSettings({
                continuous_listening: false
            })();

            if (!result || !result.success) {
                console.error("Could not pause continuous listening.");
            }
        }
    );


    loadSettings();

    /* =========================================================
       SIRI WAVE
       ========================================================= */

    eel.init()();


    $(".text").textillate({
        loop: true,
        sync: true,
        in: {
            effect: "bounceIn",
        },
        out: {
            effect: "bounceOut",
        },
    });


    var siriWave = new SiriWave({
        container:
            document.getElementById(
                "siri-container"
            ),
        width: 800,
        height: 200,
        style: "ios9",
        amplitude: 1,
        speed: 0.3,
        autostart: true,
    });


    /* =========================================================
       MICROPHONE
       ========================================================= */

    $("#MicBtn").click(
        function () {
            eel.playAssistantSound();

            prepareSiriWave();

            eel.allCommands()();
        }
    );


    function doc_keyUp(e) {

        if (
            e.key === "j" &&
            e.metaKey
        ) {
            eel.playAssistantSound();

            prepareSiriWave();

            eel.allCommands()();
        }
    }

    document.addEventListener(
        "keyup",
        doc_keyUp,
        false
    );


    /* =========================================================
       TEXT INPUT
       ========================================================= */

    function PlayAssistant(message) {

        if (message != "") {

            prepareSiriWave();

            eel.allCommands(message);

            $("#chatbox").val("");

            $("#MicBtn").attr(
                "hidden",
                false
            );

            $("#SendBtn").attr(
                "hidden",
                true
            );
        }
    }


    function ShowHideButton(message) {

        if (message.length == 0) {

            $("#MicBtn").attr(
                "hidden",
                false
            );

            $("#SendBtn").attr(
                "hidden",
                true
            );

        } else {

            $("#MicBtn").attr(
                "hidden",
                true
            );

            $("#SendBtn").attr(
                "hidden",
                false
            );
        }
    }


    $("#chatbox").keyup(
        function () {
            let message =
                $("#chatbox").val();

            ShowHideButton(message);
        }
    );


    $("#SendBtn").click(
        function () {
            let message =
                $("#chatbox").val();

            PlayAssistant(message);
        }
    );


    $("#chatbox").keypress(
        function (e) {

            let key = e.which;

            if (key == 13) {

                let message =
                    $("#chatbox").val();

                PlayAssistant(message);
            }
        }
    );

    /* =========================================================
       CONVERSATION INPUT
       ========================================================= */

    function updateConversationInputButtons() {
        const message =
            $("#ConversationChatbox")
                .val()
                .trim();

        if (message.length === 0) {
            $("#ConversationMicBtn").attr(
                "hidden",
                false
            );

            $("#ConversationSendBtn").attr(
                "hidden",
                true
            );
        } else {
            $("#ConversationMicBtn").attr(
                "hidden",
                true
            );

            $("#ConversationSendBtn").attr(
                "hidden",
                false
            );
        }
    }


    function sendConversationMessage() {
        const chatBox =
            $("#ConversationChatbox");

        const message =
            chatBox.val().trim();

        if (!message) {
            updateConversationInputButtons();
            return;
        }

        // Send the message to JARVIS.
        eel.allCommands(message);

        // Clear the input.
        chatBox.val("");

        // Return to microphone state.
        updateConversationInputButtons();

        // Keep focus in the conversation input.
        chatBox.trigger("focus");
    }


    $("#ConversationChatbox").on(
        "input",
        function () {
            updateConversationInputButtons();
        }
    );


    $("#ConversationSendBtn").on(
        "click",
        function () {
            sendConversationMessage();
        }
    );


    $("#ConversationChatbox").on(
        "keypress",
        function (event) {

            if (event.which !== 13) {
                return;
            }

            event.preventDefault();

            sendConversationMessage();
        }
    );


    $("#ConversationMicBtn").on(
        "click",
        function () {
            eel.playAssistantSound();

            prepareSiriWave();

            eel.allCommands()();
        }
    );


    // Ensure the correct button is visible on startup.
    updateConversationInputButtons();
});