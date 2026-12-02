(function() {
    // Initialize Dexie
    const db = new Dexie('chatbot');

    // Define database schema
    db.version(1).stores({
        conversations: '++id, timestamp, sender, message, context',
    });

    db.version(2).stores({
        conversations: '++id, timestamp, sender, message, context, session_id',
    });

    /**
     * Save a conversation to the database
     * @param {Object} conversationData - Conversation data to save
     * @returns {Promise} - Promise that resolves with the new conversation ID
     */
    async function saveConversation(conversationData) {
        try {
            const id = await db.conversations.add({
                ...conversationData,
                timestamp: conversationData.timestamp || new Date().toISOString()
            });
            console.log(`Conversation saved with ID: ${id}`);
            return id;
        } catch (error) {
            console.error('Error saving conversation:', error);
            throw error;
        }
    }

    /**
     * Return messages belonging to the specified session.
     * @param {string} sessionId - Conversation UUID.
     * @returns {Promise<Array>} Session messages.
     */
    async function getConversations(sessionId) {
        return db.conversations
            .where('session_id')
            .equals(sessionId)
            .toArray();
    }

    /**
     * Delete messages belonging to the specified session.
     * @param {string} sessionId - Conversation UUID.
     * @returns {Promise<number>} Number of deleted messages.
     */
    async function clearConversation(sessionId) {
        return db.conversations
            .where('session_id')
            .equals(sessionId)
            .delete();
    }

    // Export functions to global scope to ensure they're accessible
    window.DB = {
        saveConversation,
        getConversations,
        clearConversation,
        db
    };

    // Log that initialization is complete
    console.log('DB initialized successfully');
})();