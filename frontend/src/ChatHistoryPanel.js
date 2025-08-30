import React, { useState, useEffect } from 'react';
import './ChatHistoryPanel.css';
import ChatHistory from './ChatHistory';

const ChatHistoryPanel = ({ 
  currentUser,
  activeChatId,
  onChatSelect,
  onNewChat,
  chatSessions,
  onDeleteChat,
  onRenameChat,
  onPinChat,
  onUnpinChat,
  onAddTag,
  onRemoveTag,
  onShareChat,
  onExportChat,
  isLoading
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filteredChats, setFilteredChats] = useState([]);
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [showCategories, setShowCategories] = useState(false);
  const [showBulkActions, setShowBulkActions] = useState(false);
  const [selectedChats, setSelectedChats] = useState([]);
  const [availableTags] = useState(['work', 'personal', 'research', 'important']);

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
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        document.querySelector('.chat-history-search-input')?.focus();
      } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'N') {
        e.preventDefault();
        handleNewChat();
      } else if (e.key === 'Escape' && document.activeElement?.className === 'chat-history-search-input') {
        setSearchTerm('');
        document.activeElement.blur();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, []);

  const handleNewChat = () => {
    onNewChat();
    setSelectedChats([]);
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

  const handleBulkExport = () => {
    if (selectedChats.length > 0) {
      onExportChat({ selectedChats });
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

  if (!currentUser) {
    return null;
  }

  return (
    <div className="chat-history-panel">
      {/* Panel Header */}
      <div className="chat-history-header">
        <div className="chat-history-title">
          <h3>Chat History</h3>
          <div className="history-actions">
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
              <span>+</span> New Chat
            </button>
          </div>
        </div>
        
        {showBulkActions && selectedChats.length > 0 && (
          <div className="bulk-actions-bar">
            <span className="selected-count">{selectedChats.length} selected</span>
            <div className="bulk-actions">
              <button onClick={handleBulkDelete} className="bulk-delete-btn" title="Delete selected">🗑️</button>
              <button onClick={handleBulkExport} className="bulk-export-btn" title="Export selected">📥</button>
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

      {/* Search Bar */}
      <div className="chat-history-search">
        <div className="search-input-wrapper">
          <span className="search-icon">🔍</span>
          <input
            type="text"
            className="chat-history-search-input"
            placeholder="Search chats... (Ctrl+K)"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            aria-label="Search chat history"
          />
          {searchTerm && (
            <button
              className="search-clear"
              onClick={() => setSearchTerm('')}
              aria-label="Clear search"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* Categories Filter */}
      <div className="chat-categories">
        <button 
          className="categories-toggle"
          onClick={() => setShowCategories(!showCategories)}
          aria-expanded={showCategories}
        >
          <span>Categories</span>
          <span className={`arrow ${showCategories ? 'open' : ''}`}>▶</span>
        </button>
        
        {showCategories && (
          <div className="categories-list">
            {getCategories().map(category => (
              <button
                key={category}
                className={`category-btn ${selectedCategory === category ? 'active' : ''}`}
                onClick={() => setSelectedCategory(category)}
              >
                <span className="category-icon">
                  {category === 'all' ? '📂' : 
                   category === 'pinned' ? '📌' : 
                   category === 'focus' ? '🎯' : '🏷️'}
                </span>
                <span className="category-name">{category}</span>
                <span className="category-count">{getCategoryCount(category)}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Chat History List */}
      <div className="chat-history-content">
        <ChatHistory
          chatSessions={filteredChats}
          activeChatId={activeChatId}
          onChatSelect={handleChatSelect}
          onDeleteChat={onDeleteChat}
          onRenameChat={onRenameChat}
          onPinChat={onPinChat}
          onUnpinChat={onUnpinChat}
          onAddTag={onAddTag}
          onRemoveTag={onRemoveTag}
          onShareChat={onShareChat}
          onExportChat={onExportChat}
          isLoading={isLoading}
          searchTerm={searchTerm}
          showBulkActions={showBulkActions}
          selectedChats={selectedChats}
          availableTags={availableTags}
        />
      </div>

      {/* Quick Stats */}
      <div className="chat-history-footer">
        <div className="chat-stats">
          <span className="stat-item">
            <span className="stat-icon">💬</span>
            <span className="stat-value">{chatSessions?.length || 0}</span>
            <span className="stat-label">Total</span>
          </span>
          <span className="stat-item">
            <span className="stat-icon">📌</span>
            <span className="stat-value">{chatSessions?.filter(c => c.is_pinned).length || 0}</span>
            <span className="stat-label">Pinned</span>
          </span>
          <span className="stat-item">
            <span className="stat-icon">🎯</span>
            <span className="stat-value">{chatSessions?.filter(c => c.is_focus_mode).length || 0}</span>
            <span className="stat-label">Focus</span>
          </span>
        </div>
      </div>
    </div>
  );
};

export default ChatHistoryPanel;