import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from './config/api';
import './NavigationMenu.css';

const NavigationMenu = ({ 
  isOpen, 
  onToggle, 
  currentUser, 
  activeView, 
  onViewChange,
  onSignOut,
  pendingUpdateCount,
  onShowProfile 
}) => {
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  
  // Map pathnames to view IDs
  const getViewFromPath = (pathname) => {
    if (pathname === '/' || pathname === '/dashboard') return 'dashboard';
    if (pathname === '/chat') return 'chat';
    if (pathname === '/connections') return 'connections';
    if (pathname === '/email') return 'email';
    if (pathname === '/drive/google') return 'drive_management';
    if (pathname === '/drive/onedrive') return 'onedrive_management';
    if (pathname === '/explorer') return 'explorer';
    return 'dashboard'; // default
  };
  
  const currentView = getViewFromPath(activeView);

  // Close menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (isOpen && !e.target.closest('.navigation-menu') && !e.target.closest('.nav-hamburger-btn')) {
        onToggle();
      }
    };

    if (isOpen) {
      document.addEventListener('click', handleClickOutside);
    }

    return () => {
      document.removeEventListener('click', handleClickOutside);
    };
  }, [isOpen, onToggle]);

  // Close menu on escape key
  useEffect(() => {
    const handleEscape = (e) => {
      if (e.key === 'Escape' && isOpen) {
        onToggle();
      }
    };

    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [isOpen, onToggle]);

  const handleViewChange = (view) => {
    // Handle dashboard navigation
    if (view === 'dashboard') {
      onViewChange('dashboard');
    } else {
      onViewChange(view);
    }
    onToggle(); // Close menu after selection
  };

  const navigationItems = [
    { id: 'dashboard', label: 'Dashboard', icon: '🏠' },
    { id: 'chat', label: 'Chat', icon: '💬' },
    { id: 'connections', label: 'Data Source', icon: '🔗' },
    { id: 'email', label: 'Email', icon: '📧' },
    { 
      id: 'drive_management', 
      label: 'Google Drive', 
      icon: '📁',
      badge: pendingUpdateCount > 0 ? pendingUpdateCount : null
    },
    { id: 'onedrive_management', label: 'OneDrive', icon: '☁️' },
    { id: 'explorer', label: 'Explorer', icon: '🔍' }
  ];

  return (
    <>
      {/* Hamburger Button */}
      <button 
        className="nav-hamburger-btn"
        onClick={onToggle}
        aria-label="Toggle navigation menu"
        aria-expanded={isOpen}
      >
        <span className={`hamburger-icon ${isOpen ? 'active' : ''}`}>
          <span></span>
          <span></span>
          <span></span>
        </span>
      </button>

      {/* Overlay */}
      {isOpen && (
        <div 
          className="nav-menu-overlay" 
          aria-hidden="true"
        />
      )}

      {/* Navigation Menu */}
      <nav 
        className={`navigation-menu ${isOpen ? 'open' : ''}`}
        role="navigation"
        aria-label="Main navigation"
      >
        {/* Menu Header */}
        <div className="nav-menu-header">
          <div className="nav-brand">
            <h1 className="nav-brand-title">
              <span className="brand-icon">🚀</span>
              Data Hub
            </h1>
          </div>

          {currentUser && (
            <div className="nav-profile-section">
              <button 
                className="nav-profile-btn"
                onClick={() => setIsProfileOpen(!isProfileOpen)}
                aria-expanded={isProfileOpen}
              >
                <img 
                  src={currentUser.picture} 
                  alt={currentUser.name}
                  className="nav-profile-img"
                />
                <div className="nav-profile-info">
                  <span className="nav-profile-name">{currentUser.name}</span>
                  <span className="nav-profile-email">{currentUser.email}</span>
                </div>
                <span className={`nav-profile-arrow ${isProfileOpen ? 'open' : ''}`}>
                  ▼
                </span>
              </button>

              {isProfileOpen && (
                <div className="nav-profile-dropdown">
                  <button 
                    className="nav-profile-action"
                    onClick={() => {
                      onShowProfile();
                      setIsProfileOpen(false);
                      onToggle();
                    }}
                  >
                    <span className="action-icon">👤</span>
                    Profile & Settings
                  </button>
                  <button 
                    className="nav-profile-action"
                    onClick={onSignOut}
                  >
                    <span className="action-icon">🚪</span>
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Navigation Items */}
        {currentUser ? (
          <div className="nav-menu-items">
            {navigationItems.map(item => (
              <button
                key={item.id}
                className={`nav-menu-item ${currentView === item.id ? 'active' : ''}`}
                onClick={() => handleViewChange(item.id)}
              >
                <span className="nav-item-icon">{item.icon}</span>
                <span className="nav-item-label">{item.label}</span>
                {item.badge && (
                  <span className="nav-item-badge">{item.badge}</span>
                )}
              </button>
            ))}
          </div>
        ) : (
          <div className="nav-login-prompt">
            <p>Please sign in to access all features</p>
            <a href={`${API_BASE_URL}/login/google`} className="nav-login-link">
              <button className="nav-login-btn">
                <span className="google-icon">🔷</span>
                Sign In with Google
              </button>
            </a>
          </div>
        )}

        {/* Menu Footer */}
        <div className="nav-menu-footer">
          <div className="nav-status">
            {currentUser ? (
              <span className="status-indicator online">● Connected</span>
            ) : (
              <span className="status-indicator offline">● Offline</span>
            )}
          </div>
        </div>
      </nav>
    </>
  );
};

export default NavigationMenu;