import React, { useState, useEffect, useCallback } from 'react';
import './ChatSidebar.css';
import ChatHistory from './ChatHistory';

const ChatSidebar = ({ 
  isOpen, 
  onToggle, 
  currentUser, 
  activeView, 
  activeChatId, 
  onChatSelect, 
  onNewChat,
  chatSessions,
  onDeleteChat,
  onRenameChat,
  onPinChat,
  onUnpinChat,
  onAddTag,
  onRemoveTag 
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [isLoading] = useState(false); // setIsLoading not used currently
  const [filteredChats, setFilteredChats] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [showCategories, setShowCategories] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(320);
  const [isResizing, setIsResizing] = useState(false);
  const [pinnedChats, setPinnedChats] = useState([]);
  const [showBulkActions, setShowBulkActions] = useState(false);
  const [selectedChats, setSelectedChats] = useState([]);
  const [availableTags, setAvailableTags] = useState(['work', 'personal', 'research', 'important']);

  // Filter chats based on search term and category
  useEffect(() => {
    if (!chatSessions) {
      setFilteredChats([]);
      return;
    }

    let filtered = [...chatSessions];

    // Filter by search term
    if (searchTerm.trim()) {
      filtered = filtered.filter(chat => 
        chat.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (chat.messages && chat.messages.some(msg => 
          msg.text && msg.text.toLowerCase().includes(searchTerm.toLowerCase())
        )) ||
        (chat.tags && chat.tags.some(tag => 
          tag.toLowerCase().includes(searchTerm.toLowerCase())
        ))
      );
    }

    // Filter by category
    if (selectedCategory === 'pinned') {
      filtered = filtered.filter(chat => chat.is_pinned);
    } else if (selectedCategory === 'focus') {
      filtered = filtered.filter(chat => chat.is_focus_mode);
    } else if (selectedCategory !== 'all') {
      filtered = filtered.filter(chat => 
        chat.tags && chat.tags.includes(selectedCategory)
      );
    }

    // Sort: pinned first, then by updated date
    filtered.sort((a, b) => {
      if (a.is_pinned && !b.is_pinned) return -1;
      if (!a.is_pinned && b.is_pinned) return 1;
      return new Date(b.updated_at || b.created_at) - new Date(a.updated_at || a.created_at);
    });

    setFilteredChats(filtered);
  }, [chatSessions, searchTerm, selectedCategory]);

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e) => {
      // Only handle shortcuts when sidebar is open and chat view is active
      if (!isOpen || activeView !== 'chat') return;

      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        document.querySelector('.chat-search-input')?.focus();
      } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'N') {
        e.preventDefault();
        handleNewChat();
      } else if (e.key === 'Escape' && document.activeElement?.className === 'chat-search-input') {
        setSearchTerm('');
        document.activeElement.blur();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, activeView]);

  // Resize functionality
  const handleMouseDown = useCallback((e) => {
    setIsResizing(true);
    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleMouseUp);
  }, []);

  const handleMouseMove = useCallback((e) => {
    if (!isResizing) return;
    const newWidth = e.clientX;
    if (newWidth >= 250 && newWidth <= 600) {
      setSidebarWidth(newWidth);
    }
  }, [isResizing]);

  const handleMouseUp = useCallback(() => {
    setIsResizing(false);
    document.removeEventListener('mousemove', handleMouseMove);
    document.removeEventListener('mouseup', handleMouseUp);
  }, [handleMouseMove]);

  const handleNewChat = () => {
    onNewChat();
    setSelectedChats([]);
    // Auto-close sidebar on mobile after creating new chat
    if (window.innerWidth <= 768) {
      onToggle();
    }
  };

  const handleChatSelect = (chatId) => {
    if (showBulkActions) {
      // In bulk mode, toggle selection
      setSelectedChats(prev => 
        prev.includes(chatId) 
          ? prev.filter(id => id !== chatId)
          : [...prev, chatId]
      );
    } else {
      onChatSelect(chatId);
      // Auto-close sidebar on mobile after selecting chat
      if (window.innerWidth <= 768) {
        onToggle();
      }
    }
  };

  const handlePinChat = async (chatId) => {
    try {
      if (onPinChat) {
        await onPinChat(chatId);
      }
    } catch (error) {
      console.error('Failed to pin chat:', error);
    }
  };

  const handleUnpinChat = async (chatId) => {
    try {
      if (onUnpinChat) {
        await onUnpinChat(chatId);
      }
    } catch (error) {
      console.error('Failed to unpin chat:', error);
    }
  };

  const handleBulkDelete = async () => {
    if (!window.confirm(`Are you sure you want to delete ${selectedChats.length} chat${selectedChats.length > 1 ? 's' : ''}?`)) {
      return;
    }

    try {
      for (const chatId of selectedChats) {
        await onDeleteChat(chatId);
      }
      setSelectedChats([]);
      setShowBulkActions(false);
    } catch (error) {
      console.error('Failed to delete chats:', error);
      alert('Failed to delete some chats. Please try again.');
    }
  };

  const handleBulkTag = async (tag) => {
    try {
      for (const chatId of selectedChats) {
        if (onAddTag) {
          await onAddTag(chatId, tag);
        }
      }
      setSelectedChats([]);
      setShowBulkActions(false);
    } catch (error) {
      console.error('Failed to tag chats:', error);
      alert('Failed to tag some chats. Please try again.');
    }
  };

  const getCategories = () => {
    const categories = new Set(['all', 'pinned', 'focus']);
    
    chatSessions?.forEach(chat => {
      if (chat.tags) {
        chat.tags.forEach(tag => categories.add(tag));
      }
    });
    
    return Array.from(categories);
  };

  const getCategoryCount = (category) => {
    if (!chatSessions) return 0;
    
    switch (category) {
      case 'all': return chatSessions.length;
      case 'pinned': return chatSessions.filter(chat => chat.is_pinned).length;
      case 'focus': return chatSessions.filter(chat => chat.is_focus_mode).length;
      default: return chatSessions.filter(chat => chat.tags?.includes(category)).length;
    }
  };

  // Only show chat sidebar when in chat view
  if (activeView !== 'chat' || !currentUser) {
    return null;
  }

  return (
    <>
      {/* Overlay for mobile */}
      {isOpen && (
        <div 
          className="chat-sidebar-overlay" 
          onClick={onToggle}
          aria-hidden="true"
        />
      )}
      
      {/* Sidebar Container */}
      <div 
        className={`chat-sidebar ${isOpen ? 'open' : 'closed'} ${isResizing ? 'resizing' : ''}`}
        role="complementary"
        aria-label="Chat history sidebar"
        style={{ width: isOpen && window.innerWidth > 768 ? `${sidebarWidth}px` : undefined }}
      >
        {/* Sidebar Header */}
        <div className="chat-sidebar-header">
          <button
            className="chat-sidebar-toggle"
            onClick={onToggle}
            aria-label={isOpen ? 'Close chat history' : 'Open chat history'}
            aria-expanded={isOpen}
          >
            <span className={`hamburger ${isOpen ? 'active' : ''}`}>
              <span className="hamburger-line"></span>
              <span className="hamburger-line"></span>
              <span className="hamburger-line"></span>
            </span>
          </button>
          
          {isOpen && (
            <div className="chat-sidebar-title">
              <div className="sidebar-title-content">
                <h3>Chat History</h3>
                <div className="sidebar-actions">
                  <button
                    className="bulk-action-btn"
                    onClick={() => setShowBulkActions(!showBulkActions)}
                    aria-label="Toggle bulk actions"
                    title={showBulkActions ? 'Exit bulk mode' : 'Enter bulk mode'}
                  >
                    {showBulkActions ? '✓' : '☰'}
                  </button>
                  <button
                    className="new-chat-btn"
                    onClick={handleNewChat}
                    aria-label="Start new chat (Ctrl+Shift+N)"
                    title="Start new chat (Ctrl+Shift+N)"
                  >
                    <span className="new-chat-icon">+</span>
                    {window.innerWidth > 768 ? 'New Chat' : ''}
                  </button>
                </div>
              </div>
              
              {showBulkActions && selectedChats.length > 0 && (
                <div className="bulk-actions-bar">
                  <span className="selected-count">{selectedChats.length} selected</span>
                  <div className="bulk-actions">
                    <button onClick={handleBulkDelete} className="bulk-delete-btn">🗑️</button>
                    <select onChange={(e) => e.target.value && handleBulkTag(e.target.value)} className="bulk-tag-select">
                      <option value="">Add tag...</option>
                      {availableTags.map(tag => (
                        <option key={tag} value={tag}>{tag}</option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Sidebar Content */}
        {isOpen && (
          <div className="chat-sidebar-content">
            {/* Search Bar */}
            <div className="chat-search-container">
              <div className="chat-search-input-wrapper">
                <span className="chat-search-icon" aria-hidden="true">🔍</span>
                <input
                  type="text"
                  className="chat-search-input"
                  placeholder="Search conversations... (Ctrl+K)"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  aria-label="Search chat history"
                />
                {searchTerm && (
                  <button
                    className="chat-search-clear"
                    onClick={() => setSearchTerm('')}
                    aria-label="Clear search"
                    title="Clear search"
                  >
                    ×
                  </button>
                )}
              </div>
            </div>

            {/* Categories Filter */}
            <div className="chat-categories">
              <div className="categories-header">
                <button 
                  className="categories-toggle"
                  onClick={() => setShowCategories(!showCategories)}
                  aria-expanded={showCategories}
                >
                  Categories {showCategories ? '▼' : '▶'}
                </button>
              </div>
              
              {showCategories && (
                <div className="categories-list">
                  {getCategories().map(category => (
                    <button
                      key={category}
                      className={`category-btn ${selectedCategory === category ? 'active' : ''}`}
                      onClick={() => setSelectedCategory(category)}
                    >
                      <span className="category-name">
                        {category === 'all' ? '📂' : 
                         category === 'pinned' ? '📌' : 
                         category === 'focus' ? '🎯' : '🏷️'}
                        {category}
                      </span>
                      <span className="category-count">{getCategoryCount(category)}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Chat History Component */}
            <ChatHistory
              chatSessions={filteredChats}
              activeChatId={activeChatId}
              onChatSelect={handleChatSelect}
              onDeleteChat={onDeleteChat}
              onRenameChat={onRenameChat}
              onPinChat={handlePinChat}
              onUnpinChat={handleUnpinChat}
              onAddTag={onAddTag}
              onRemoveTag={onRemoveTag}
              isLoading={isLoading}
              searchTerm={searchTerm}
              showBulkActions={showBulkActions}
              selectedChats={selectedChats}
              availableTags={availableTags}
            />
          </div>
        )}

        {/* Resize Handle for Desktop */}
        {isOpen && window.innerWidth > 768 && (
          <div 
            className="chat-sidebar-resize-handle"
            onMouseDown={handleMouseDown}
            aria-hidden="true"
            style={{ cursor: isResizing ? 'ew-resize' : 'col-resize' }}
          />
        )}
      </div>
    </>
  );
};

export default ChatSidebar;