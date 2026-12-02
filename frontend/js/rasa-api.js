/* One in-flight POST, no automatic retries of non-idempotent chat messages. */
class RasaAPI {
    constructor() {
        this.baseUrl = '/api/send_message';
        this.defaultTimeout = 35000; // Flask's upstream timeout is 30 seconds.
        this.pendingRequest = null;
        this.controller = null;
        this.isConnected = null;
        this.healthRequest = null;
        this.connectionCheckInterval = setInterval(() => {
            if (!this.pendingRequest) this.checkAvailability();
        }, 30000);
        this.checkAvailability();
    }

    setConnected(connected) {
        if (connected === this.isConnected) return;
        this.isConnected = connected;
        window.dispatchEvent(new CustomEvent('trashtalk:connection', {
            detail: {
                connected
            }
        }));
    }

    async sendMessage(message, context, sessionId) {
        if (this.pendingRequest) throw new Error('A message is already being processed.');
        const task = this.executeRequest(message, context, sessionId);
        this.pendingRequest = task;
        try {
            return await task;
        } finally {
            if (this.pendingRequest === task) this.pendingRequest = null;
        }
    }

    async executeRequest(message, context, sessionId) {
        const controller = new AbortController();
        this.controller = controller;
        const timeout = setTimeout(() => controller.abort(), this.defaultTimeout);
        try {
            const response = await fetch(this.baseUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    message,
                    context,
                    session_id: sessionId
                }),
                signal: controller.signal
            });
            if (!response.ok) throw new Error('The assistant could not complete this request.');
            const data = await response.json();
            if (!data || data.error || (!Array.isArray(data) && !Array.isArray(data.messages))) {
                throw new Error('The assistant returned an incomplete response.');
            }
            this.setConnected(true);
            return data;
        } catch (error) {
            this.setConnected(false);
            throw error;
        } finally {
            clearTimeout(timeout);
            if (this.controller === controller) this.controller = null;
        }
    }

    async checkAvailability() {
        if (this.healthRequest) return this.healthRequest;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 4000);
        this.healthRequest = (async () => {
            try {
                const response = await fetch('/api/check_rasa', {
                    signal: controller.signal
                });
                const data = response.ok ? await response.json() : null;
                this.setConnected(Boolean(data && data.status === 'available'));
                return this.isConnected;
            } catch (_) {
                this.setConnected(false);
                return false;
            } finally {
                clearTimeout(timeout);
            }
        })();
        try {
            return await this.healthRequest;
        } finally {
            this.healthRequest = null;
        }
    }

    destroy() {
        clearInterval(this.connectionCheckInterval);
        if (this.controller) this.controller.abort();
    }
}
window.rasaAPI = new RasaAPI();
window.addEventListener('pagehide', event => {
    if (!event.persisted) window.rasaAPI.destroy();
});