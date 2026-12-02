document.addEventListener('DOMContentLoaded', () => {
    'use strict';
    const $ = selector => document.querySelector(selector);
    const messages = $('.chat-messages');
    const input = $('#message-input');
    const form = $('#message-form');
    const sendButton = $('.send-button');
    const micButton = $('.mic-button');
    const welcome = $('#welcome-screen');
    const scrollArea = $('#conversation-scroll');
    const typing = $('#typing-indicator');
    const errorBox = $('#message-error');
    const announcer = $('#chat-announcements');
    const autoRead = $('#autoReadResponses');
    const stopReading = $('#stop-speaking');
    const voiceStatus = $('#voice-status');
    const clearDialog = $('#clear-dialog');
    const exportButton = $('#export-chat');
    const synth = window.speechSynthesis;
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let conversationContext = {};
    const SESSION_KEY = 'trashtalk.session_id';
    /**
     * Create and persist a new conversation identifier.
     * @returns {string} Random conversation UUID.
     */
    function createSessionId() {
        const id = crypto.randomUUID();
        sessionStorage.setItem(SESSION_KEY, id);
        return id;
    }
    let sessionId =
        sessionStorage.getItem(SESSION_KEY) || createSessionId();
    let busy = false;
    let loadingHistory = true;
    let clearing = false;
    let generation = 0;
    let storageQueue = Promise.resolve();
    let recognition = null;
    let listening = false;
    let speechActive = false;
    let speechGeneration = 0;
    let dictationBase = '';
    let voiceError = false;
    let announcementId = 0;
    autoRead.checked = false; // Also override browser-restored form state.

    function announce(text) {
        const id = ++announcementId;
        announcer.textContent = '';
        requestAnimationFrame(() => {
            if (id === announcementId) announcer.textContent = text;
        });
    }

    function showError(text) {
        errorBox.textContent = text;
        errorBox.hidden = !text;
    }

    function resizeInput() {
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 144) + 'px';
        updateControls();
    }

    function updateControls() {
        const locked = busy || loadingHistory || clearing;
        exportButton.disabled =
            locked || listening || messages.childElementCount === 0;
        sendButton.disabled = locked || listening || !input.value.trim();
        input.readOnly = busy || clearing;
        micButton.disabled = locked || speechActive || !Recognition;
        document.querySelectorAll('.example-card, .message-buttons button').forEach(button => {
            button.disabled = locked || listening;
        });
        sendButton.firstChild.textContent = busy ? 'Sending…' : 'Send';
        form.setAttribute('aria-busy', String(busy));
        welcome.hidden = messages.childElementCount > 0;
    }

    function scrollToLatest() {
        scrollArea.scrollTop = scrollArea.scrollHeight;
    }

    // Keep the existing DB schema and context contract; serialize saves against clearing.
    function store(operation) {
        storageQueue = storageQueue.then(operation).catch(() => {
            showError('This browser could not save the chat history. You can still chat here.');
        });
        return storageQueue;
    }

    function saveMessage(sender, text, timestamp) {
        if (!window.DB) return;
        const context = {
            ...conversationContext
        };
        const currentSessionId = sessionId;
        store(() => window.DB.saveConversation({
            session_id: currentSessionId,
            sender,
            message: text,
            context,
            timestamp: timestamp.toISOString()
        }));
    }

    function renderText(element, value) {
        const text = String(value);
        let position = 0;
        for (const match of text.matchAll(/https?:\/\/[^\s<>"']+/gi)) {
            const urlText = match[0].replace(/[.,!?;:)\]}]+$/, '');
            element.append(document.createTextNode(text.slice(position, match.index)));
            try {
                const url = new URL(urlText);
                if (!['http:', 'https:'].includes(url.protocol)) throw new Error('Unsupported link');
                const link = document.createElement('a');
                link.href = url.href;
                link.textContent = urlText;
                link.target = '_blank';
                link.rel = 'noopener noreferrer';
                link.setAttribute('aria-label', urlText + ' (opens in a new tab)');
                element.append(link);
                element.append(document.createTextNode(match[0].slice(urlText.length)));
            } catch (_) {
                element.append(document.createTextNode(match[0]));
            }
            position = match.index + match[0].length;
        }
        element.append(document.createTextNode(text.slice(position)));
    }

    function addMessage(sender, text, timestamp = new Date(), buttons = []) {
        const row = document.createElement('article');
        row.className = 'message ' + (sender === 'user' ? 'user-message' : 'bot-message');
        if (sender !== 'user') {
            const avatar = document.createElement('span');
            avatar.className = 'message-avatar';
            avatar.setAttribute('aria-hidden', 'true');
            avatar.append($('.brand-mark .icon').cloneNode(true));
            row.append(avatar);
        }
        const content = document.createElement('div');
        content.className = 'message-content';
        const meta = document.createElement('div');
        meta.className = 'message-meta';
        const name = document.createElement('strong');
        name.textContent = sender === 'user' ? 'You' : 'TrashTalk';
        const time = document.createElement('time');
        const date = new Date(timestamp);
        if (!Number.isNaN(date.getTime())) {
            time.dateTime = date.toISOString();
            time.textContent = date.toLocaleTimeString([], {
                hour: '2-digit',
                minute: '2-digit'
            });
            time.title = date.toLocaleString();
        }
        meta.append(name, time);
        const body = document.createElement('div');
        body.className = 'message-text';
        renderText(body, text);
        content.append(meta, body);
        if (Array.isArray(buttons) && buttons.length) {
            const choices = document.createElement('div');
            choices.className = 'message-buttons';
            for (const choice of buttons) {
                if (typeof choice.title !== 'string' || typeof choice.payload !== 'string') continue;
                const button = document.createElement('button');
                button.type = 'button';
                button.textContent = choice.title;
                button.addEventListener('click', () => submitSuggestion(choice.payload));
                choices.append(button);
            }
            content.append(choices);
        }
        row.append(content);
        messages.append(row);
        welcome.hidden = true;
        return row;
    }

    async function sendMessage(event) {
        if (event) event.preventDefault();
        const draft = input.value;
        const message = draft.trim();
        if (!message || busy || loadingHistory || clearing || listening) return;
        // Keep keyboard focus usable when the submitting control is disabled.
        if (
            document.activeElement?.matches(
                '.send-button, .example-card, .message-buttons button'
            )
        ) {
            input.focus({
                preventScroll: true
            });
        }
        busy = true; // Lock synchronously before any promise or UI callback.
        const requestGeneration = generation;
        stopSpeech();
        showError('');
        const sentAt = new Date();
        const pending = addMessage('user', message, sentAt);
        pending.classList.add('pending');
        typing.hidden = false;
        $('#typing-label').textContent = 'TrashTalk is thinking…';
        announce('Message sent. TrashTalk is thinking.');
        updateControls();
        scrollToLatest();
        try {
            const response = await window.rasaAPI.sendMessage(
                message,
                conversationContext,
                sessionId
            );
            if (requestGeneration !== generation) return;
            const replies = Array.isArray(response) ? response : response.messages;
            const readable = replies.filter(reply => reply && typeof reply.text === 'string' && reply.text.trim());
            if (!readable.length) throw new Error('No readable reply.');
            if (response.context && typeof response.context === 'object') {
                conversationContext = {
                    ...conversationContext,
                    ...response.context
                };
            }
            pending.classList.remove('pending');
            saveMessage('user', message, sentAt);
            if (input.value === draft) input.value = '';
            for (const reply of readable) {
                const timestamp = new Date();
                addMessage('bot', reply.text, timestamp, reply.buttons);
                saveMessage('bot', reply.text, timestamp);
            }
            // Existing action hook remains deliberately separate from disposal/session logic.
            if (Array.isArray(response.actions)) response.actions.forEach(executeAction);
            const spokenText = readable.map(reply => reply.text).join('\n\n');
            announce('TrashTalk: ' + spokenText);
            speakText(spokenText);
        } catch (error) {
            if (requestGeneration !== generation) return;
            pending.remove(); // The draft stays intact; retry won't duplicate the user bubble.
            showError(error.name === 'AbortError' ?
                'That took longer than expected. Your message is still below. Please try sending it again.' :
                'We couldn’t get a reply. Your message is still below. Check your connection, then try sending it again.');
        } finally {
            busy = false;
            typing.hidden = true;
            resizeInput();
            // A cleared request is allowed to settle before another POST can begin.
            if (requestGeneration === generation) {
                scrollToLatest();
            } else {
                announce('Ready for your next question.');
            }
        }
    }

    function executeAction(action) {
        // Preserve the existing hook. No disposal actions or session identity are changed here.
        if (action && action.name) console.debug('Unhandled frontend action:', action.name);
    }

    function submitSuggestion(text) {
        if (busy || loadingHistory || clearing || listening) return;
        // A suggestion must never overwrite a participant's unfinished draft.
        if (input.value.trim()) {
            input.focus();
            announce('Your draft is still in the text field. Send or clear it before choosing an example.');
            return;
        }
        input.value = text;
        resizeInput();
        sendMessage();
    }


/**
 * Return the completed messages from the current conversation.
 * @returns {Array<Object>} Ordered transcript entries.
 */
function collectTranscript() {
    const rows = messages.querySelectorAll(
        '.message:not(.pending)'
    );

    return Array.from(rows, (row, index) => ({
        message_index: index + 1,
        sender: row.classList.contains('user-message')
            ? 'user'
            : 'assistant',
        timestamp: row.querySelector('time')?.dateTime || null,
        text: row.querySelector('.message-text')?.textContent || ''
    }));
}

/**
 * Export the current transcript using a pseudonymous participant ID.
 */
function exportConversation() {
    if (busy || loadingHistory || clearing || listening) return;

    const transcript = collectTranscript();

    if (!transcript.length) {
        announce('There are no messages to export.');
        return;
    }

    const value = window.prompt(
        'Enter the participant code (e.g. P01). Do not enter a name.'
    );

    if (value === null) return;

    const participantId = value.trim().toUpperCase();

    if (!/^P\d{2,3}$/.test(participantId)) {
        showError('Please use a participant code such as P01.');
        return;
    }

    const data = {
        schema_version: '1.0',
        participant_id: participantId,
        exported_at: new Date().toISOString(),
        user_turns: transcript.filter(
            entry => entry.sender === 'user'
        ).length,
        assistant_messages: transcript.filter(
            entry => entry.sender === 'assistant'
        ).length,
        messages: transcript
    };

    const blob = new Blob(
        [JSON.stringify(data, null, 2)],
        { type: 'application/json' }
    );

    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');

    link.href = url;
    link.download = `trashtalk-${participantId}.json`;

    document.body.append(link);
    link.click();
    link.remove();

    setTimeout(() => URL.revokeObjectURL(url), 1000);

    showError('');
    announce(
        'Conversation export requested. Verify the downloaded file before clearing the chat.'
    );
}


    /**
     * Reset the current conversation and create an isolated session.
     */
    async function clearChat() {
        if (clearing) return;

        const previousSessionId = sessionId;
        sessionId = createSessionId();

        generation++;
        announcementId++;
        clearing = true;

        autoRead.checked = false;
        stopDictation();
        stopSpeech();

        voiceStatus.textContent =
            'Reading aloud is off. The microphone is off.';

        messages.replaceChildren();
        conversationContext = {};
        input.value = '';

        showError('');
        announcer.textContent = '';

        if (busy) {
            $('#typing-label').textContent =
                'Finishing the previous request…';
        }

        resizeInput();

        if (window.DB) {
            await store(() =>
                window.DB.clearConversation(previousSessionId)
            );
        }

        clearing = false;
        updateControls();

        input.focus({
            preventScroll: true
        });

        announce(
            busy ?
            'Chat cleared. Waiting for the previous request to finish.' :
            'Chat cleared. Ready for a new question.'
        );
    }

    function updateConnection(connected) {
        $('#connection-status').dataset.state = connected === true ? 'online' : connected === false ? 'offline' : 'checking';
        $('#connection-label').textContent = connected === true ? 'Ready to chat' : connected === false ? 'Connection unavailable' : 'Checking connection…';
        $('#connection-notice').hidden = connected !== false;
    }


    function stopSpeech() {
        const wasSpeaking = speechActive;

        speechGeneration++;
        speechActive = false;

        if (synth) synth.cancel();

        stopReading.hidden = true;

        if (wasSpeaking) {
            voiceStatus.textContent =
                'Reading stopped. The microphone is off.';
        }

        updateControls();
    }


    function speakText(text) {
        if (!autoRead.checked || !synth || listening) return;
        stopSpeech();
        const token = speechGeneration;
        const utterance = new SpeechSynthesisUtterance(String(text));
        utterance.lang = 'en-GB';
        utterance.rate = 1;
        speechActive = true; // Block the mic before the utterance's onstart callback.
        stopReading.hidden = false;
        voiceStatus.textContent = 'Reading the reply. The microphone is off.';
        updateControls();
        const finish = () => {
            if (token !== speechGeneration) return;
            speechActive = false;
            stopReading.hidden = true;
            voiceStatus.textContent = 'Reading finished. The microphone is off.';
            updateControls();
        };
        utterance.onend = finish;
        utterance.onerror = finish;
        try {
            synth.speak(utterance);
        } catch (_) {
            finish();
        }
    }

    function stopDictation() {
        if (!recognition || !listening) return;
        listening = false; // Ignore results delivered after cancellation or clearing.
        recognition.abort();
        micButton.setAttribute('aria-pressed', 'false');
        micButton.setAttribute('aria-label', 'Dictate a message');
        micButton.title = 'Dictate a message';
        voiceStatus.textContent = 'Microphone off. Review your message before sending.';
        updateControls();
    }

    function toggleDictation() {
        if (listening) {
            stopDictation();
            return;
        }
        if (!recognition || busy || clearing || loadingHistory || speechActive || (synth && synth.speaking)) return;
        stopSpeech();
        dictationBase = input.value;
        voiceError = false;
        listening = true;
        micButton.setAttribute('aria-pressed', 'true');
        micButton.setAttribute('aria-label', 'Stop dictation');
        micButton.title = 'Stop dictation';
        voiceStatus.textContent = 'Listening… Click the microphone to stop. Nothing is sent automatically.';
        updateControls();
        try {
            recognition.start();
        } catch (_) {
            stopDictation();
            voiceStatus.textContent = 'The microphone could not start. You can type your question instead.';
        }
    }

    if (Recognition) {
        recognition = new Recognition();
        recognition.lang = 'en-GB';
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.onresult = event => {
            if (!listening || speechActive) return;
            const transcript = Array.from(event.results, result => result[0].transcript).join(' ');
            input.value = (dictationBase + (dictationBase.trim() ? ' ' : '') + transcript).slice(0, input.maxLength);
            resizeInput();
        };
        recognition.onend = () => {
            listening = false;
            micButton.setAttribute('aria-pressed', 'false');
            micButton.setAttribute('aria-label', 'Dictate a message');
            micButton.title = 'Dictate a message';
            if (!voiceError) voiceStatus.textContent = 'Microphone off. Review your message, then press Send.';
            updateControls();
        };
        recognition.onerror = event => {
            voiceError = true;
            listening = false;
            voiceStatus.textContent = event.error === 'not-allowed' ?
                'Microphone access was not allowed. You can still type your question.' :
                'Dictation stopped. Your text is safe; you can type or try the microphone again.';
            micButton.setAttribute('aria-pressed', 'false');
            micButton.setAttribute('aria-label', 'Dictate a message');
            updateControls();
        };
    } else {
        micButton.title = 'Dictation is not supported in this browser';
        micButton.setAttribute('aria-label', 'Dictation is not supported in this browser');
        voiceStatus.textContent = 'Dictation is unavailable in this browser. You can type instead.';
    }
    if (!synth || !window.SpeechSynthesisUtterance) {
        autoRead.disabled = true;
        autoRead.closest('label').title = 'Reading aloud is not supported in this browser';
    }

    form.addEventListener('submit', sendMessage);
    input.addEventListener('input', () => {
        if (listening) stopDictation();
        resizeInput();
    });
    input.addEventListener('keydown', event => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
            event.preventDefault();
            sendMessage();
        }
    });
    document.querySelectorAll('.example-card').forEach(button => button.addEventListener('click', () => submitSuggestion(button.dataset.question)));
    $('.btn-clear').addEventListener('click', () => {
        clearDialog.returnValue = '';
        clearDialog.showModal();
    });
    clearDialog.addEventListener('close', () => {
        if (clearDialog.returnValue === 'clear') clearChat();
    });
    micButton.addEventListener('click', toggleDictation);
    exportButton.addEventListener('click', exportConversation);
    autoRead.addEventListener('change', () => {
        stopSpeech();
        voiceStatus.textContent = autoRead.checked ? 'New replies will be read aloud. The microphone stays off.' : 'Reading aloud is off. The microphone stays off.';
    });
    stopReading.addEventListener('click', () => {
        stopSpeech();
        voiceStatus.textContent = 'Reading stopped. The microphone is off.';
        autoRead.focus();
    });
    $('#check-connection').addEventListener('click', () => window.rasaAPI.checkAvailability());
    window.addEventListener('trashtalk:connection', event => updateConnection(event.detail.connected));
    window.addEventListener('online', () => window.rasaAPI.checkAvailability());
    window.addEventListener('offline', () => updateConnection(false));
    window.addEventListener('pagehide', () => {
        stopDictation();
        stopSpeech();
        autoRead.checked = false;
    });
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) {
            stopDictation();
            stopSpeech();
        }
    });
    window.speakText = speakText;
    window.toggleSpeechRecognition = toggleDictation;
    window.sendToRasa = submitSuggestion;

    async function restoreHistory() {
        const historyGeneration = generation;
        try {
            if (!window.DB) throw new Error('Storage unavailable');
            const history =
                (await window.DB.getConversations(sessionId)) || [];
            if (historyGeneration !== generation) return;
            history.sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
            if (history.length) conversationContext.history = history.slice(-10);
            for (const item of history) addMessage(item.sender, item.message, item.timestamp);
        } catch (_) {
            if (historyGeneration === generation) showError('Saved history is unavailable in this browser. You can still start a conversation.');
        } finally {
            loadingHistory = false;
            updateControls();
            scrollToLatest();
        }
    }
    updateConnection(window.rasaAPI.isConnected);
    updateControls();
    restoreHistory();
});