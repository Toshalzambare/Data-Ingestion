import React, { useState, useMemo, useRef, useEffect } from 'react';

const ChatHistory = ({ 
  chatSessions = [], 
  activeChatId, 
  onChatSelect, 
  onDeleteChat, 
  onRenameChat, 
  isLoading, 
  searchTerm 
}) => {
  const [contextMenu, setContextMenu] = useState(null);
  const [renamingChat, setRenamingChat] = useState(null);
  const [renameValue, setRenameValue] = useState('');
  const contextMenuRef = useRef(null);
  const renameInputRef = useRef(null);

  // Close context menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (contextMenuRef.current && !contextMenuRef.current.contains(event.target)) {
        setContextMenu(null);
      }
    };

    if (contextMenu) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [contextMenu]);

  // Focus rename input when starting rename
  useEffect(() => {
    if (renamingChat && renameInputRef.current) {
      renameInputRef.current.focus();
      renameInputRef.current.select();
    }
  }, [renamingChat]);

  // Group chats by date
  const groupedChats = useMemo(() => {
    if (!chatSessions.length) return {};

    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const yesterday = new Date(today);
    yesterday.setDate(yesterday.getDate() - 1);
    const thisWeek = new Date(today);
    thisWeek.setDate(thisWeek.getDate() - 7);

    const groups = {
      today: [],
      yesterday: [],
      thisWeek: [],
      older: []
    };

    chatSessions.forEach(chat => {
      // Handle both snake_case (from backend) and camelCase formats
      const chatDate = new Date(chat.updated_at || chat.updatedAt || chat.created_at || chat.createdAt || Date.now());
      const chatDay = new Date(chatDate.getFullYear(), chatDate.getMonth(), chatDate.getDate());

      if (chatDay.getTime() === today.getTime()) {
        groups.today.push(chat);
      } else if (chatDay.getTime() === yesterday.getTime()) {
        groups.yesterday.push(chat);
      } else if (chatDate >= thisWeek) {
        groups.thisWeek.push(chat);
      } else {
        groups.older.push(chat);
      }
    });

    // Sort chats within each group by most recent first
    Object.keys(groups).forEach(key => {
      groups[key].sort((a, b) => 
        new Date(b.updated_at || b.updatedAt || b.created_at || b.createdAt || 0) - 
        new Date(a.updated_at || a.updatedAt || a.created_at || a.createdAt || 0)
      );
    });

    return groups;
  }, [chatSessions]);

  const handleContextMenu = (event, chat) => {
    event.preventDefault();
    event.stopPropagation();
    
    setContextMenu({
      x: event.clientX,
      y: event.clientY,
      chatId: chat.id,
      chatTitle: chat.title
    });
  };

  const handleRename = (chatId, currentTitle) => {
    setRenamingChat(chatId);
    setRenameValue(currentTitle);
    setContextMenu(null);
  };

  const submitRename = (chatId) => {
    if (renameValue.trim() && renameValue !== chatSessions.find(c => c.id === chatId)?.title) {
      onRenameChat(chatId, renameValue.trim());
    }
    setRenamingChat(null);
    setRenameValue('');
  };

  const cancelRename = () => {
    setRenamingChat(null);
    setRenameValue('');
  };

  const handleKeyDown = (event, chatId) => {
    if (event.key === 'Enter') {
      submitRename(chatId);
    } else if (event.key === 'Escape') {
      cancelRename();
    }
  };

  const formatDate = (dateString) => {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now - date;
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    
    return date.toLocaleDateString();
  };

  const truncateTitle = (title, maxLength = 30) => {
    if (!title || typeof title !== 'string') return 'Untitled';
    if (title.length <= maxLength) return title;
    return title.substring(0, maxLength) + '...';
  };

  const generateChatTitle = (chat) => {
    if (chat.title && chat.title !== 'New Chat') return chat.title;
    
    // Generate title from first user message
    const firstUserMessage = chat.messages?.find(msg => msg.sender === 'user');
    if (firstUserMessage && firstUserMessage.text && typeof firstUserMessage.text === 'string') {
      return truncateTitle(firstUserMessage.text, 25);
    }
    
    return 'New Chat';
  };

  const renderChatGroup = (groupName, chats) => {
    if (!chats.length) return null;

    const groupLabels = {
      today: 'Today',
      yesterday: 'Yesterday', 
      thisWeek: 'This Week',
      older: 'Older'
    };

    return (
      <div key={groupName} className="chat-group">
        <h4 className="chat-group-header">{groupLabels[groupName]}</h4>
        <div className="chat-group-items">
          {chats.map((chat) => (
            <div
              key={chat.id}
              className={`chat-item ${activeChatId === chat.id ? 'active' : ''}`}
              onClick={() => onChatSelect(chat.id)}
              onContextMenu={(e) => handleContextMenu(e, chat)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onChatSelect(chat.id);
                }
              }}
              aria-label={`Chat: ${generateChatTitle(chat)}`}
            >
              <div className="chat-item-content">
                {renamingChat === chat.id ? (
                  <input
                    ref={renameInputRef}
                    type="text"
                    value={renameValue}
                    onChange={(e) => setRenameValue(e.target.value)}
                    onBlur={() => submitRename(chat.id)}
                    onKeyDown={(e) => handleKeyDown(e, chat.id)}
                    className="chat-rename-input"
                    maxLength={50}
                  />
                ) : (
                  <>
                    <div className="chat-item-header">
                      <span className="chat-item-title">
                        {generateChatTitle(chat)}
                      </span>
                      <span className="chat-item-time">
                        {formatDate(chat.updated_at || chat.updatedAt || chat.created_at || chat.createdAt || Date.now())}
                      </span>
                    </div>
                    {chat.messages && chat.messages.length > 0 && (
                      <div className="chat-item-preview">
                        {truncateTitle(
                          chat.messages[chat.messages.length - 1]?.text || 'No messages', 
                          35
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
              
              {activeChatId === chat.id && (
                <div className="chat-item-indicator" aria-hidden="true" />
              )}
            </div>
          ))}
        </div>
      </div>
    );
  };

  // Loading skeleton
  if (isLoading) {
    return (
      <div className="chat-history-container">
        <div className="chat-history-loading">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="chat-item-skeleton">
              <div className="skeleton-line skeleton-title"></div>
              <div className="skeleton-line skeleton-preview"></div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  // Empty state
  if (!chatSessions.length) {
    return (
      <div className="chat-history-container">
        <div className="chat-history-empty">
          <div className="empty-state-icon">💬</div>
          <h4 className="empty-state-title">No conversations yet</h4>
          <p className="empty-state-description">
            Start a new chat to see your conversation history here.
          </p>
        </div>
      </div>
    );
  }

  // No search results
  if (searchTerm && !Object.values(groupedChats).some(group => group.length > 0)) {
    return (
      <div className="chat-history-container">
        <div className="chat-history-empty">
          <div className="empty-state-icon">🔍</div>
          <h4 className="empty-state-title">No results found</h4>
          <p className="empty-state-description">
            Try a different search term or browse all conversations.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="chat-history-container">
      <div className="chat-history-list">
        {renderChatGroup('today', groupedChats.today)}
        {renderChatGroup('yesterday', groupedChats.yesterday)}
        {renderChatGroup('thisWeek', groupedChats.thisWeek)}
        {renderChatGroup('older', groupedChats.older)}
      </div>

      {/* Context Menu */}
      {contextMenu && (
        <div
          ref={contextMenuRef}
          className="chat-context-menu"
          style={{
            position: 'fixed',
            top: Math.min(contextMenu.y, window.innerHeight - 200),
            left: Math.min(contextMenu.x, window.innerWidth - 150),
            zIndex: 10000
          }}
          role="menu"
          aria-label="Chat options"
        >
          <button
            className="context-menu-item"
            onClick={() => handleRename(contextMenu.chatId, contextMenu.chatTitle)}
            role="menuitem"
          >
            <span className="context-menu-icon">✏️</span>
            Rename
          </button>
          <button
            className="context-menu-item"
            onClick={() => {
              navigator.clipboard.writeText(contextMenu.chatTitle);
              setContextMenu(null);
            }}
            role="menuitem"
          >
            <span className="context-menu-icon">📋</span>
            Copy Title
          </button>
          <div className="context-menu-divider" role="separator" />
          <button
            className="context-menu-item danger"
            onClick={() => {
              if (window.confirm(`Delete "${contextMenu.chatTitle}"?`)) {
                onDeleteChat(contextMenu.chatId);
              }
              setContextMenu(null);
            }}
            role="menuitem"
          >
            <span className="context-menu-icon">🗑️</span>
            Delete
          </button>
        </div>
      )}
    </div>
  );
};

export default ChatHistory;