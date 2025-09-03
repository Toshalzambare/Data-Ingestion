import React, { useState } from 'react';
import './ChatHistorySidebar.css';

const ChatHistorySidebar = ({
  sessions,
  currentSession,
  onSelectSession,
  onNewChat,
  onDeleteSession,
  onRenameSession,
  mode
}) => {
  const [editingId, setEditingId] = useState(null);
  const [editValue, setEditValue] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [contextMenu, setContextMenu] = useState(null);

  // Filter sessions by search
  const filteredSessions = sessions.filter(session =>
    session.title.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // Handle rename
  const handleRename = (session) => {
    setEditingId(session.id);
    setEditValue(session.title);
    setContextMenu(null);
  };

  const handleRenameSubmit = async (sessionId) => {
    if (editValue.trim() && editValue !== sessions.find(s => s.id === sessionId)?.title) {
      await onRenameSession(sessionId, editValue.trim());
    }
    setEditingId(null);
    setEditValue('');
  };

  // Handle context menu
  const handleContextMenu = (e, session) => {
    e.preventDefault();
    setContextMenu({
      x: e.clientX,
      y: e.clientY,
      session
    });
  };

  // Close context menu when clicking outside
  React.useEffect(() => {
    const handleClick = () => setContextMenu(null);
    if (contextMenu) {
      document.addEventListener('click', handleClick);
      return () => document.removeEventListener('click', handleClick);
    }
  }, [contextMenu]);

  return (
    <div className="chat-history-sidebar">
      <div className="sidebar-header">
        <h3>Chat History</h3>
        <button 
          className="new-chat-btn"
          onClick={onNewChat}
          title="New Chat"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
              d="M12 4v16m8-8H4" />
          </svg>
        </button>
      </div>

      <div className="sidebar-search">
        <input
          type="text"
          placeholder="Search conversations..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="search-input"
        />
        {searchQuery && (
          <button 
            className="search-clear"
            onClick={() => setSearchQuery('')}
          >
            ×
          </button>
        )}
      </div>

      <div className="sessions-list">
        {filteredSessions.length === 0 ? (
          <div className="no-sessions">
            {searchQuery ? 'No matching conversations' : 'No conversations yet'}
          </div>
        ) : (
          filteredSessions.map(session => (
            <div
              key={session.id}
              className={`session-item ${currentSession?.id === session.id ? 'active' : ''}`}
              onClick={() => onSelectSession(session)}
              onContextMenu={(e) => handleContextMenu(e, session)}
            >
              {editingId === session.id ? (
                <input
                  type="text"
                  value={editValue}
                  onChange={(e) => setEditValue(e.target.value)}
                  onBlur={() => handleRenameSubmit(session.id)}
                  onKeyPress={(e) => {
                    if (e.key === 'Enter') {
                      handleRenameSubmit(session.id);
                    }
                  }}
                  onClick={(e) => e.stopPropagation()}
                  className="rename-input"
                  autoFocus
                />
              ) : (
                <>
                  <div className="session-info">
                    <div className="session-title">{session.title}</div>
                    <div className="session-meta">
                      <span className="session-date">
                        {new Date(session.updated_at).toLocaleDateString()}
                      </span>
                      {session.message_count > 0 && (
                        <span className="session-messages">
                          {session.message_count} messages
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    className="session-menu-btn"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleContextMenu(e, session);
                    }}
                  >
                    <svg viewBox="0 0 24 24" fill="currentColor">
                      <circle cx="12" cy="5" r="1.5" />
                      <circle cx="12" cy="12" r="1.5" />
                      <circle cx="12" cy="19" r="1.5" />
                    </svg>
                  </button>
                </>
              )}
            </div>
          ))
        )}
      </div>

      {contextMenu && (
        <div 
          className="context-menu"
          style={{ top: contextMenu.y, left: contextMenu.x }}
        >
          <button onClick={() => handleRename(contextMenu.session)}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
            </svg>
            Rename
          </button>
          <button 
            onClick={() => {
              onDeleteSession(contextMenu.session.id);
              setContextMenu(null);
            }}
            className="delete"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
            Delete
          </button>
        </div>
      )}
    </div>
  );
};

export default ChatHistorySidebar;