import React from 'react';
import { useNavigate } from 'react-router-dom';
import './Dashboard.css';

const Dashboard = ({ currentUser }) => {
  const navigate = useNavigate();

  const dashboardCards = [
    {
      id: 'chat',
      title: 'Chat Assistant',
      description: 'Ask questions and get intelligent responses',
      icon: '💬',
      color: 'blue',
      path: '/chat'
    },
    {
      id: 'connections',
      title: 'Data Source',
      description: 'Manage your data source connections',
      icon: '🔗',
      color: 'green',
      path: '/connections'
    },
    {
      id: 'email',
      title: 'Email Explorer',
      description: 'Browse and search your email content',
      icon: '📧',
      color: 'purple',
      path: '/email'
    },
    {
      id: 'google-drive',
      title: 'Google Drive',
      description: 'Access and manage Google Drive files',
      icon: '📁',
      color: 'yellow',
      path: '/drive/google'
    },
    {
      id: 'onedrive',
      title: 'OneDrive',
      description: 'Access and manage OneDrive files',
      icon: '☁️',
      color: 'cyan',
      path: '/drive/onedrive'
    },
    {
      id: 'explorer',
      title: 'Explorer',
      description: 'Browse all your indexed files',
      icon: '🔍',
      color: 'orange',
      path: '/explorer'
    }
  ];

  const handleCardClick = (path) => {
    navigate(path);
  };

  return (
    <div className="dashboard-container">
      <div className="dashboard-header">
        <h1>Welcome, {currentUser?.name || 'User'}!</h1>
        <p className="dashboard-subtitle">Select a feature to get started</p>
      </div>

      <div className="dashboard-grid">
        {dashboardCards.map(card => (
          <div
            key={card.id}
            className={`dashboard-card card-${card.color}`}
            onClick={() => handleCardClick(card.path)}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                handleCardClick(card.path);
              }
            }}
          >
            <div className="card-icon">{card.icon}</div>
            <h3 className="card-title">{card.title}</h3>
            <p className="card-description">{card.description}</p>
            <div className="card-arrow">→</div>
          </div>
        ))}
      </div>

      <div className="dashboard-stats">
        <div className="stat-card">
          <span className="stat-number">0</span>
          <span className="stat-label">Files Indexed</span>
        </div>
        <div className="stat-card">
          <span className="stat-number">0</span>
          <span className="stat-label">Active Connections</span>
        </div>
        <div className="stat-card">
          <span className="stat-number">0</span>
          <span className="stat-label">Chat Sessions</span>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;