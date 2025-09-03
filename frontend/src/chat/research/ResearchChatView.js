import React, { useState, useEffect, useRef, useCallback } from 'react';
import ChatHistorySidebar from '../shared/ChatHistorySidebar';
import FocusTray from './FocusTray';
import FocusSessionList from './FocusSessionList';
import FileSearchPanel from './FileSearchPanel';
import FocusCitationPanel from './FocusCitationPanel';
import FilePreviewModal from '../shared/FilePreviewModal';
import FilePreviewWindow from '../shared/FilePreviewWindow';
import { useChatState } from '../hooks/useChatState';
import './ResearchChatView.css';

const ResearchChatView = ({ setIsLoading: setParentLoading }) => {
  const {
    sessions,
    currentSession,
    messages,
    focusSessions,
    activeFocusSession,
    isLoading,
    error,
    loadSessions,
    createSession,
    loadSession,
    deleteSession,
    renameSession,
    sendMessage,
    searchFiles,
    createFocusSession,
    closeFocusSession,
    reenterFocusSession,
    addFilesToFocusSession,
    getFilePreview,
    setError
  } = useChatState('research');

  const [inputValue, setInputValue] = useState('');
  const [pinnedFiles, setPinnedFiles] = useState([]);
  const [searchResults, setSearchResults] = useState([]);
  const [focusCitations, setFocusCitations] = useState([]);
  const [previewFile, setPreviewFile] = useState(null);
  const [windowPreviewFile, setWindowPreviewFile] = useState(null);
  const [isInFocusMode, setIsInFocusMode] = useState(false);
  const [showFocusNameDialog, setShowFocusNameDialog] = useState(false);
  const [focusName, setFocusName] = useState('');
  const [showAddFilesDialog, setShowAddFilesDialog] = useState(false);
  const [sessionToResume, setSessionToResume] = useState(null);
  
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  // Load sessions on mount
  useEffect(() => {
    loadSessions(15);
  }, [loadSessions]);

  // Update parent loading state
  useEffect(() => {
    setParentLoading(isLoading);
  }, [isLoading, setParentLoading]);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Handle session selection
  const handleSelectSession = async (session) => {
    if (session.id !== currentSession?.id) {
      await loadSession(session.id);
      setSearchResults([]);
      setPinnedFiles([]);
      setFocusCitations([]);
      setIsInFocusMode(false);
    }
  };

  // Handle new chat
  const handleNewChat = async () => {
    const newSession = await createSession('New Research');
    if (newSession) {
      setSearchResults([]);
      setPinnedFiles([]);
      setFocusCitations([]);
      setIsInFocusMode(false);
    }
  };

  // Handle input submission
  const handleSubmit = async () => {
    if (!inputValue.trim() || isLoading) return;

    const query = inputValue.trim();
    setInputValue('');
    
    // Create session if needed
    let session = currentSession;
    if (!session) {
      session = await createSession('Research: ' + query.substring(0, 30));
      if (!session) return;
    }

    // In Research Mode, not in focus mode = always do file search
    if (!isInFocusMode) {
      // Always perform file search in research mode when not in focus
      const chatHistory = messages
        .filter(m => !m.focus_session_id)
        .slice(-5)
        .map(m => ({
          sender: m.sender,
          content: m.content
        }));

      try {
        const result = await searchFiles(query, chatHistory);
        
        if (result?.status === 'success' && result.files?.length > 0) {
          // Update search results in the citation panel
          setSearchResults(result.files.map(file => ({
            ...file,
            relevance_score: file.score || file.relevance_score,
            description: file.chunk_content || file.description || ''
          })));
        } else {
          setSearchResults([]);
        }
      } catch (err) {
        console.error('Failed to search files:', err);
        setError('Failed to search files. Please try again.');
      }
    } else {
      // In focus mode - send message with focus context
      const chatHistory = messages
        .filter(m => m.focus_session_id === activeFocusSession.id)
        .map(m => ({ sender: m.sender, content: m.content }));

      try {
        const result = await sendMessage(
          query, 
          chatHistory,
          activeFocusSession.id
        );
        
        // Update focus citations
        if (result?.citations?.length > 0) {
          setFocusCitations(result.citations);
        }
      } catch (err) {
        console.error('Failed to send message:', err);
        setError('Failed to send message. Please try again.');
      }
    }
  };

  // Handle pin file
  const handlePinFile = (file) => {
    if (!pinnedFiles.some(f => f.file_id === file.file_id)) {
      setPinnedFiles([...pinnedFiles, {
        file_id: file.file_id,
        file_name: file.file_name,
        file_type: file.file_name?.split('.').pop() || 'unknown'
      }]);
    }
  };

  // Handle unpin file
  const handleUnpinFile = (fileId) => {
    setPinnedFiles(pinnedFiles.filter(f => f.file_id !== fileId));
  };

  // Handle start focus mode
  const handleStartFocus = () => {
    if (pinnedFiles.length === 0) {
      alert('Please pin at least one file to start focus mode');
      return;
    }
    setShowFocusNameDialog(true);
    setFocusName(`Focus ${new Date().toLocaleTimeString()}`);
  };

  // Confirm focus session creation
  const handleConfirmFocusCreation = async () => {
    if (!focusName.trim()) {
      alert('Please enter a name for this focus session');
      return;
    }

    const result = await createFocusSession(focusName, pinnedFiles);
    if (result) {
      setIsInFocusMode(true);
      setPinnedFiles([]);
      setFocusCitations([]);
      setShowFocusNameDialog(false);
      setFocusName('');
    }
  };

  // Handle stop focus mode
  const handleStopFocus = async () => {
    if (activeFocusSession) {
      await closeFocusSession(activeFocusSession.id);
      setIsInFocusMode(false);
      setFocusCitations([]);
    }
  };

  // Handle focus session resume
  const handleResumeSession = (session) => {
    setSessionToResume(session);
    setShowAddFilesDialog(true);
  };

  // Handle confirm resume
  const handleConfirmResume = async (addFiles) => {
    if (addFiles && searchResults.length > 0) {
      // Get files that aren't already in the session
      const existingFileIds = new Set(sessionToResume.focus_files?.map(f => f.file_id) || []);
      const availableFiles = searchResults.filter(f => !existingFileIds.has(f.file_id));
      
      if (availableFiles.length > 0) {
        // For now, add all available files (in real app, user would select)
        await addFilesToFocusSession(sessionToResume.id, availableFiles);
      }
    }
    
    await reenterFocusSession(sessionToResume.id);
    setIsInFocusMode(true);
    setShowAddFilesDialog(false);
    setSessionToResume(null);
  };

  // Handle citation click
  const handleCitationClick = async (citation) => {
    if (citation.file_id && citation.chunk_content) {
      setWindowPreviewFile(citation);
      setTimeout(() => setWindowPreviewFile(null), 100);
    }
  };

  // Parse message content for citations
  const renderMessageContent = (content) => {
    // Look for citation patterns like [1], [2], etc and make them clickable
    const citationPattern = /\[(\d+)\]/g;
    const parts = [];
    let lastIndex = 0;
    let match;

    while ((match = citationPattern.exec(content)) !== null) {
      if (match.index > lastIndex) {
        parts.push(content.substring(lastIndex, match.index));
      }
      parts.push(
        <span key={match.index} className="inline-citation">
          {match[0]}
        </span>
      );
      lastIndex = match.index + match[0].length;
    }
    
    if (lastIndex < content.length) {
      parts.push(content.substring(lastIndex));
    }

    return parts.length > 0 ? parts : content;
  };

  return (
    <div className="research-chat-view">
      {/* Left Sidebar - Chat History */}
      <ChatHistorySidebar
        sessions={sessions}
        currentSession={currentSession}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewChat}
        onDeleteSession={deleteSession}
        onRenameSession={renameSession}
        mode="research"
      />

      {/* Center Panel - Main Chat */}
      <div className="chat-main-panel">
        {/* Focus Tray - Always visible when files are pinned */}
        {pinnedFiles.length > 0 && !isInFocusMode && (
          <FocusTray
            pinnedFiles={pinnedFiles}
            onUnpin={handleUnpinFile}
            onStartFocus={handleStartFocus}
          />
        )}

        {/* Active Focus Mode Banner */}
        {isInFocusMode && activeFocusSession && (
          <div className="focus-mode-banner">
            <div className="focus-info">
              <span className="focus-icon">🎯</span>
              <span className="focus-name">{activeFocusSession.name}</span>
              <span className="focus-files">
                ({activeFocusSession.focus_files?.length || 0} files)
              </span>
            </div>
            <button className="stop-focus-btn" onClick={handleStopFocus}>
              Stop Focus
            </button>
          </div>
        )}

        {/* Focus Sessions List - Show saved sessions */}
        {!isInFocusMode && focusSessions && focusSessions.length > 0 && (
          <FocusSessionList
            focusSessions={focusSessions}
            onResume={handleResumeSession}
            onDelete={closeFocusSession}
          />
        )}

        {/* Chat Messages */}
        <div className="chat-messages">
          {messages
            .filter(m => isInFocusMode 
              ? m.focus_session_id === activeFocusSession?.id
              : !m.focus_session_id
            )
            .map((message) => (
              <div
                key={message.id}
                className={`chat-message ${message.sender}`}
              >
                <div className="message-header">
                  <span className="message-sender">
                    {message.sender === 'user' ? 'You' : 'Assistant'}
                  </span>
                  <span className="message-time">
                    {new Date(message.timestamp || Date.now()).toLocaleTimeString()}
                  </span>
                </div>
                <div className="message-content">
                  {renderMessageContent(message.content)}
                </div>
                {message.citations && message.citations.length > 0 && (
                  <div className="message-citations">
                    <span className="citations-label">Sources:</span>
                    {message.citations.map((citation, idx) => (
                      <span 
                        key={idx}
                        className="citation-chip"
                        onClick={() => handleCitationClick(citation)}
                      >
                        [{idx + 1}] {citation.file_name}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          
          {isLoading && (
            <div className="chat-message assistant loading">
              <div className="message-header">
                <span className="message-sender">Assistant</span>
              </div>
              <div className="typing-indicator">
                <span></span>
                <span></span>
                <span></span>
              </div>
            </div>
          )}
          
          <div ref={messagesEndRef} />
        </div>

        {/* Input Area */}
        <div className="chat-input-container">
          <input
            ref={inputRef}
            type="text"
            className="chat-input"
            placeholder={
              isInFocusMode 
                ? `Ask questions about ${activeFocusSession?.name || 'focused files'}...`
                : searchResults.length > 0
                  ? "Ask questions about the search results or search for more files..."
                  : "Search for files (e.g., 'Find all presentations about Project Phoenix')..."
            }
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            disabled={isLoading}
          />
          <button
            className="send-button"
            onClick={handleSubmit}
            disabled={isLoading || !inputValue.trim()}
          >
            {isLoading ? (
              <div className="loading-spinner"></div>
            ) : (
              'Send'
            )}
          </button>
        </div>
      </div>

      {/* Right Panel - Dynamic Citation Panel */}
      {isInFocusMode ? (
        <FocusCitationPanel
          focusSession={activeFocusSession}
          citations={focusCitations}
          onCitationClick={handleCitationClick}
          onExitFocus={handleStopFocus}
        />
      ) : (
        <FileSearchPanel
          searchResults={searchResults}
          onCitationClick={handleCitationClick}
          onPinFile={handlePinFile}
          pinnedFiles={pinnedFiles}
        />
      )}

      {/* Focus Name Dialog */}
      {showFocusNameDialog && (
        <div className="modal-overlay" onClick={() => setShowFocusNameDialog(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <h2>Name Your Focus Session</h2>
            <p>You're about to start a focused research session with {pinnedFiles.length} files.</p>
            <input
              type="text"
              placeholder="Enter session name..."
              value={focusName}
              onChange={(e) => setFocusName(e.target.value)}
              onKeyPress={(e) => {
                if (e.key === 'Enter') {
                  handleConfirmFocusCreation();
                }
              }}
              autoFocus
            />
            <div className="modal-files">
              <h4>Files in this session:</h4>
              {pinnedFiles.map((file, idx) => (
                <div key={idx} className="modal-file">
                  📄 {file.file_name}
                </div>
              ))}
            </div>
            <div className="modal-actions">
              <button onClick={() => setShowFocusNameDialog(false)}>
                Cancel
              </button>
              <button className="primary" onClick={handleConfirmFocusCreation}>
                Begin Focus
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add Files Dialog for Resume */}
      {showAddFilesDialog && sessionToResume && (
        <div className="modal-overlay" onClick={() => setShowAddFilesDialog(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <h2>Resume '{sessionToResume.name}' Session</h2>
            <p>This session contains {sessionToResume.focus_files?.length || 0} files.</p>
            
            {searchResults.length > 0 && (
              <div className="modal-option">
                <p>Do you want to add more files from your current search results before you begin?</p>
              </div>
            )}
            
            <div className="modal-actions">
              <button onClick={() => setShowAddFilesDialog(false)}>
                Cancel
              </button>
              {searchResults.length > 0 && (
                <button onClick={() => handleConfirmResume(true)}>
                  Add Files & Resume
                </button>
              )}
              <button className="primary" onClick={() => handleConfirmResume(false)}>
                Continue without Adding
              </button>
            </div>
          </div>
        </div>
      )}

      {/* File Preview Window */}
      {windowPreviewFile && (
        <FilePreviewWindow
          file={windowPreviewFile}
          getFilePreview={getFilePreview}
        />
      )}
      
      {/* File Preview Modal */}
      {previewFile && (
        <FilePreviewModal
          file={previewFile}
          onClose={() => setPreviewFile(null)}
        />
      )}

      {/* Error Toast */}
      {error && (
        <div className="error-toast">
          <span>{error}</span>
          <button onClick={() => setError(null)}>✕</button>
        </div>
      )}
    </div>
  );
};

export default ResearchChatView;