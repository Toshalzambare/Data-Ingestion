import React, { useState, useEffect } from 'react';
import GeneralChatView from './general/GeneralChatView';
import ResearchChatView from './research/ResearchChatView';
import './ChatApp.css';

const ChatApp = () => {
  const [activeTab, setActiveTab] = useState('general');
  const [isLoading, setIsLoading] = useState(false);

  // Load saved tab preference
  useEffect(() => {
    const savedTab = localStorage.getItem('chatAppActiveTab');
    if (savedTab && ['general', 'research'].includes(savedTab)) {
      setActiveTab(savedTab);
    }
  }, []);

  // Save tab preference
  const handleTabChange = (tab) => {
    setActiveTab(tab);
    localStorage.setItem('chatAppActiveTab', tab);
  };

  return (
    <div className="chat-app">
      <div className="chat-app-header">
        <div className="chat-tabs">
          <button
            className={`chat-tab ${activeTab === 'general' ? 'active' : ''}`}
            onClick={() => handleTabChange('general')}
            disabled={isLoading}
          >
            <svg className="tab-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
            </svg>
            General Chat
          </button>
          <button
            className={`chat-tab ${activeTab === 'research' ? 'active' : ''}`}
            onClick={() => handleTabChange('research')}
            disabled={isLoading}
          >
            <svg className="tab-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
            </svg>
            Research Mode
          </button>
        </div>
        <div className="chat-app-info">
          {activeTab === 'general' ? (
            <span className="info-text">Ask questions across your entire knowledge base</span>
          ) : (
            <span className="info-text">Search files and conduct focused research</span>
          )}
        </div>
      </div>

      <div className="chat-app-content">
        {activeTab === 'general' ? (
          <GeneralChatView setIsLoading={setIsLoading} />
        ) : (
          <ResearchChatView setIsLoading={setIsLoading} />
        )}
      </div>
    </div>
  );
};

export default ChatApp;