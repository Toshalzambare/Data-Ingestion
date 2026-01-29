import { useState, useEffect, useCallback, useRef } from 'react';

// Use environment variable for API URL, fallback to empty string for same-origin requests through nginx
const API_BASE_URL = process.env.REACT_APP_API_URL || '';

export const useChatState = (mode = 'general') => {
  const [sessions, setSessions] = useState([]);
  const [currentSession, setCurrentSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [focusSessions, setFocusSessions] = useState([]);
  const [activeFocusSession, setActiveFocusSession] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  
  const abortControllerRef = useRef(null);

  // Load sessions
  const loadSessions = useCallback(async (days = 15) => {
    try {
      const params = new URLSearchParams();
      if (mode) params.append('mode', mode);
      if (mode === 'research' && days) params.append('days', days);
      
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/sessions?${params}`,
        { credentials: 'include' }
      );
      
      if (!response.ok) throw new Error('Failed to load sessions');
      
      const data = await response.json();
      setSessions(data.sessions || []);
      return data.sessions;
    } catch (err) {
      setError(err.message);
      console.error('Error loading sessions:', err);
      return [];
    }
  }, [mode]);

  // Create new session
  const createSession = useCallback(async (title = 'New Conversation') => {
    try {
      setIsLoading(true);
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/sessions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ title, mode })
      });
      
      if (!response.ok) throw new Error('Failed to create session');
      
      const newSession = await response.json();
      setSessions(prev => [newSession, ...prev]);
      setCurrentSession(newSession);
      setMessages([]);
      setFocusSessions([]);
      setActiveFocusSession(null);
      
      return newSession;
    } catch (err) {
      setError(err.message);
      console.error('Error creating session:', err);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [mode]);

  // Load session details
  const loadSession = useCallback(async (sessionId) => {
    try {
      setIsLoading(true);
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/sessions/${sessionId}`,
        { credentials: 'include' }
      );
      
      if (!response.ok) throw new Error('Failed to load session');
      
      const data = await response.json();
      setCurrentSession(data);
      setMessages(data.messages || []);
      setFocusSessions(data.focus_sessions || []);
      
      // Find active focus session
      const active = (data.focus_sessions || []).find(fs => fs.state === 'active');
      setActiveFocusSession(active || null);
      
      // Return full data including search_results
      return data;
    } catch (err) {
      setError(err.message);
      console.error('Error loading session:', err);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Delete session
  const deleteSession = useCallback(async (sessionId) => {
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/sessions/${sessionId}`,
        { 
          method: 'DELETE',
          credentials: 'include' 
        }
      );
      
      if (!response.ok) throw new Error('Failed to delete session');
      
      setSessions(prev => prev.filter(s => s.id !== sessionId));
      if (currentSession?.id === sessionId) {
        setCurrentSession(null);
        setMessages([]);
        setFocusSessions([]);
        setActiveFocusSession(null);
      }
      
      return true;
    } catch (err) {
      setError(err.message);
      console.error('Error deleting session:', err);
      return false;
    }
  }, [currentSession]);

  // Rename session
  const renameSession = useCallback(async (sessionId, newTitle) => {
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/sessions/${sessionId}/rename`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ title: newTitle })
        }
      );
      
      if (!response.ok) throw new Error('Failed to rename session');
      
      setSessions(prev => prev.map(s => 
        s.id === sessionId ? { ...s, title: newTitle } : s
      ));
      
      if (currentSession?.id === sessionId) {
        setCurrentSession(prev => ({ ...prev, title: newTitle }));
      }
      
      return true;
    } catch (err) {
      setError(err.message);
      console.error('Error renaming session:', err);
      return false;
    }
  }, [currentSession]);

  // Send message
  const sendMessage = useCallback(async (question, chatHistory = [], focusSessionId = null) => {
    if (!currentSession) {
      throw new Error('No active session');
    }

    // Cancel any pending request
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }

    try {
      setIsLoading(true);
      setError(null);
      
      // Create new abort controller
      abortControllerRef.current = new AbortController();
      
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        signal: abortControllerRef.current.signal,
        body: JSON.stringify({
          question,
          chat_history: chatHistory,
          session_id: currentSession.id,
          active_files: focusSessionId ? (focusSessions.find(fs => fs.id === focusSessionId)?.focus_files || []) : (activeFocusSession?.focus_files || [])
        })
      });
      
      if (!response.ok) throw new Error('Failed to send message');
      
      const result = await response.json();
      
      // Add user message
      const userMessage = {
        id: Date.now(),
        content: question,
        sender: 'user',
        timestamp: new Date().toISOString(),
        message_type: 'query',
        focus_session_id: activeFocusSession?.id,
        citations: []
      };
      
      // Add assistant response
      const assistantMessage = {
        id: result.message_id || Date.now() + 1,
        content: result.answer,
        sender: 'assistant',
        timestamp: new Date().toISOString(),
        message_type: 'response',
        focus_session_id: result.focus_session_id,
        citations: result.citations || []
      };
      
      setMessages(prev => [...prev, userMessage, assistantMessage]);
      
      return result;
    } catch (err) {
      if (err.name === 'AbortError') {
        console.log('Request aborted');
        return null;
      }
      setError(err.message);
      console.error('Error sending message:', err);
      throw err;
    } finally {
      setIsLoading(false);
      abortControllerRef.current = null;
    }
  }, [currentSession, activeFocusSession, focusSessions]);

  // Search files (research mode)
  const searchFiles = useCallback(async (query, chatHistory = []) => {
    if (!currentSession || currentSession.mode !== 'research') {
      throw new Error('File search requires research mode');
    }

    try {
      setIsLoading(true);
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/file-search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          query,
          session_id: currentSession.id,
          chat_history: chatHistory
        })
      });
      
      if (!response.ok) throw new Error('Failed to search files');
      
      const result = await response.json();
      
      // Add search query and results to messages
      const searchMessage = {
        id: Date.now(),
        content: query,
        sender: 'user',
        timestamp: new Date().toISOString(),
        message_type: 'file_search',
        citations: []
      };
      
      if (result.status === 'success' && result.files?.length > 0) {
        const resultsMessage = {
          id: result.message_id || Date.now() + 1,
          content: `Found ${result.files.length} relevant file(s)`,
          sender: 'assistant',
          timestamp: new Date().toISOString(),
          message_type: 'file_search',
          citations: result.files.map(f => ({
            file_name: f.file_name,
            file_id: f.file_id,
            chunk_content: f.description
          })),
          searchResults: result.files
        };
        
        setMessages(prev => [...prev, searchMessage, resultsMessage]);
      } else {
        setMessages(prev => [...prev, searchMessage]);
      }
      
      return result;
    } catch (err) {
      setError(err.message);
      console.error('Error searching files:', err);
      throw err;
    } finally {
      setIsLoading(false);
    }
  }, [currentSession]);

  // Create focus session
  const createFocusSession = useCallback(async (name, files) => {
    if (!currentSession || currentSession.mode !== 'research') {
      throw new Error('Focus sessions require research mode');
    }

    try {
      setIsLoading(true);
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/sessions/${currentSession.id}/focus`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ name, files })
        }
      );
      
      if (!response.ok) throw new Error('Failed to create focus session');
      
      const newFocusSession = await response.json();
      setFocusSessions(prev => [...prev, newFocusSession]);
      setActiveFocusSession(newFocusSession);
      
      return newFocusSession;
    } catch (err) {
      setError(err.message);
      console.error('Error creating focus session:', err);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [currentSession]);

  // Close focus session (changes state to 'closed')
  const closeFocusSession = useCallback(async (focusId) => {
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/focus/${focusId}/close`,
        {
          method: 'POST',
          credentials: 'include'
        }
      );
      
      if (!response.ok) throw new Error('Failed to close focus session');
      
      // Change the state to 'closed' instead of removing it
      setFocusSessions(prev => prev.map(fs =>
        fs.id === focusId ? { ...fs, state: 'closed' } : fs
      ));
      
      if (activeFocusSession?.id === focusId) {
        setActiveFocusSession(null);
      }
      
      return true;
    } catch (err) {
      setError(err.message);
      console.error('Error closing focus session:', err);
      return false;
    }
  }, [activeFocusSession]);
  
  // Delete focus session (removes it completely)
  const deleteFocusSession = useCallback(async (focusId) => {
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/focus/${focusId}`,
        {
          method: 'DELETE',
          credentials: 'include'
        }
      );
      
      if (!response.ok) throw new Error('Failed to delete focus session');
      
      // Remove the focus session from the list completely
      setFocusSessions(prev => prev.filter(fs => fs.id !== focusId));
      
      if (activeFocusSession?.id === focusId) {
        setActiveFocusSession(null);
      }
      
      return true;
    } catch (err) {
      setError(err.message);
      console.error('Error deleting focus session:', err);
      return false;
    }
  }, [activeFocusSession]);

  // Re-enter focus session
  const reenterFocusSession = useCallback(async (focusId) => {
    try {
      setIsLoading(true);
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/focus/${focusId}/reenter`,
        {
          method: 'POST',
          credentials: 'include'
        }
      );
      
      if (!response.ok) throw new Error('Failed to re-enter focus session');
      
      const result = await response.json();
      
      // Update focus sessions state
      setFocusSessions(prev => prev.map(fs => ({
        ...fs,
        state: fs.id === focusId ? 'active' : (fs.state === 'active' ? 'closed' : fs.state)
      })));
      
      // Set as active focus session
      setActiveFocusSession(result.focus_session);
      
      return result.focus_session;
    } catch (err) {
      setError(err.message);
      console.error('Error re-entering focus session:', err);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Add files to focus session
  const addFilesToFocusSession = useCallback(async (focusId, files) => {
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v2/chat/focus/${focusId}/files`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ files })
        }
      );
      
      if (!response.ok) throw new Error('Failed to add files to focus session');
      
      const result = await response.json();
      
      // Update focus sessions state
      setFocusSessions(prev => prev.map(fs =>
        fs.id === focusId ? result.focus_session : fs
      ));
      
      if (activeFocusSession?.id === focusId) {
        setActiveFocusSession(result.focus_session);
      }
      
      return result.focus_session;
    } catch (err) {
      setError(err.message);
      console.error('Error adding files to focus session:', err);
      return null;
    }
  }, [activeFocusSession]);

  // Get file preview
  const getFilePreview = useCallback(async (fileId, chunkText, contextLines = 10, question = null) => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/v2/chat/file-preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          file_id: fileId,
          chunk_text: chunkText,
          context_lines: contextLines,
          question: question  // Pass the question for context-aware highlighting
        })
      });
      
      if (!response.ok) throw new Error('Failed to get file preview');
      
      return await response.json();
    } catch (err) {
      setError(err.message);
      console.error('Error getting file preview:', err);
      return null;
    }
  }, []);

  // Clean up on unmount
  useEffect(() => {
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    };
  }, []);

  return {
    // State
    sessions,
    currentSession,
    messages,
    focusSessions,
    activeFocusSession,
    isLoading,
    error,
    
    // Actions
    loadSessions,
    createSession,
    loadSession,
    deleteSession,
    renameSession,
    sendMessage,
    searchFiles,
    createFocusSession,
    closeFocusSession,
    deleteFocusSession,
    reenterFocusSession,
    addFilesToFocusSession,
    getFilePreview,
    
    // Setters
    setCurrentSession,
    setMessages,
    setError,
    setFocusSessions
  };
};