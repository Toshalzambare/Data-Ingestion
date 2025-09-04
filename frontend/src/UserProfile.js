import React, { useState, useEffect } from 'react';
import './UserProfile.css';

function UserProfile({ currentUser, onClose }) {
  const [activeTab, setActiveTab] = useState('profile');
  const [profileData, setProfileData] = useState({
    name: '',
    email: '',
    username: '',
    mobile_number: '',
    profile_picture: '',
    has_password: false
  });
  const [editMode, setEditMode] = useState(false);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');
  const [connectors, setConnectors] = useState([]);
  const [connectorsLoading, setConnectorsLoading] = useState(false);
  const [passwordData, setPasswordData] = useState({
    current_password: '',
    new_password: '',
    confirm_password: ''
  });

  // Connector service configurations
  const connectorInfo = {
    google_drive: {
      name: 'Google Drive',
      icon: '📁',
      description: 'Access and sync files from Google Drive',
      color: '#4285F4'
    },
    gmail: {
      name: 'Gmail',
      icon: '📧',
      description: 'Access and sync emails from Gmail',
      color: '#EA4335'
    },
    google_calendar: {
      name: 'Google Calendar',
      icon: '📅',
      description: 'Access calendar events',
      color: '#34A853'
    },
    google_photos: {
      name: 'Google Photos',
      icon: '📷',
      description: 'Access photos and albums',
      color: '#FBBC05'
    },
    onedrive: {
      name: 'Microsoft OneDrive',
      icon: '☁️',
      description: 'Access and sync files from OneDrive',
      color: '#0078D4'
    }
  };

  useEffect(() => {
    fetchUserProfile();
    if (activeTab === 'connectors') {
      fetchConnectors();
    }
  }, [activeTab]);

  const fetchUserProfile = async () => {
    try {
      const response = await fetch('http://localhost:8000/auth/me', {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setProfileData(data);
      }
    } catch (error) {
      console.error('Error fetching profile:', error);
    }
  };

  const fetchConnectors = async () => {
    setConnectorsLoading(true);
    try {
      const response = await fetch('http://localhost:8000/auth/connectors', {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setConnectors(data);
      }
    } catch (error) {
      console.error('Error fetching connectors:', error);
    } finally {
      setConnectorsLoading(false);
    }
  };

  const handleProfileUpdate = async (e) => {
    e.preventDefault();
    setLoading(true);
    setMessage('');

    try {
      const response = await fetch('http://localhost:8000/auth/me', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({
          name: profileData.name,
          mobile_number: profileData.mobile_number
        })
      });

      if (response.ok) {
        setMessage('Profile updated successfully');
        setEditMode(false);
        fetchUserProfile();
      } else {
        const error = await response.json();
        setMessage(error.detail || 'Failed to update profile');
      }
    } catch (error) {
      setMessage('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    
    if (passwordData.new_password !== passwordData.confirm_password) {
      setMessage('New passwords do not match');
      return;
    }

    setLoading(true);
    setMessage('');

    try {
      const response = await fetch('http://localhost:8000/auth/me/change-password', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({
          current_password: passwordData.current_password,
          new_password: passwordData.new_password
        })
      });

      if (response.ok) {
        setMessage('Password changed successfully');
        setPasswordData({
          current_password: '',
          new_password: '',
          confirm_password: ''
        });
      } else {
        const error = await response.json();
        setMessage(error.detail || 'Failed to change password');
      }
    } catch (error) {
      setMessage('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const handleConnect = async (serviceName) => {
    try {
      const response = await fetch('http://localhost:8000/auth/connectors/connect', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({
          service_name: serviceName,
          return_url: window.location.href
        })
      });

      if (response.ok) {
        const data = await response.json();
        window.location.href = data.auth_url;
      } else {
        const error = await response.json();
        setMessage(error.detail || 'Failed to initiate connection');
      }
    } catch (error) {
      setMessage('Network error. Please try again.');
    }
  };

  const handleDisconnect = async (serviceName) => {
    if (!window.confirm(`Are you sure you want to disconnect ${connectorInfo[serviceName]?.name}?`)) {
      return;
    }

    try {
      const response = await fetch('http://localhost:8000/auth/connectors/disconnect', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({
          service_name: serviceName
        })
      });

      if (response.ok) {
        setMessage(`${connectorInfo[serviceName]?.name} disconnected successfully`);
        fetchConnectors();
      } else {
        const error = await response.json();
        setMessage(error.detail || 'Failed to disconnect service');
      }
    } catch (error) {
      setMessage('Network error. Please try again.');
    }
  };

  return (
    <div className="profile-modal-overlay" onClick={onClose}>
      <div className="profile-modal" onClick={(e) => e.stopPropagation()}>
        <div className="profile-header">
          <h2>User Profile & Settings</h2>
          <button className="close-button" onClick={onClose}>×</button>
        </div>

        <div className="profile-tabs">
          <button
            className={`tab ${activeTab === 'profile' ? 'active' : ''}`}
            onClick={() => setActiveTab('profile')}
          >
            My Profile
          </button>
          <button
            className={`tab ${activeTab === 'connectors' ? 'active' : ''}`}
            onClick={() => setActiveTab('connectors')}
          >
            Connectors
          </button>
        </div>

        {message && (
          <div className={`profile-message ${message.includes('success') ? 'success' : 'error'}`}>
            {message}
          </div>
        )}

        <div className="profile-content">
          {activeTab === 'profile' && (
            <div className="profile-section">
              <div className="profile-avatar-section">
                <div className="profile-avatar">
                  {profileData.profile_picture ? (
                    <img src={profileData.profile_picture} alt={profileData.name} />
                  ) : (
                    <span>{profileData.name?.charAt(0) || profileData.username?.charAt(0) || '?'}</span>
                  )}
                </div>
                <div className="profile-info">
                  <h3>{profileData.name || profileData.username}</h3>
                  <p>{profileData.email}</p>
                  {profileData.username && <p className="username">@{profileData.username}</p>}
                </div>
              </div>

              {!editMode ? (
                <div className="profile-details">
                  <div className="detail-row">
                    <label>Full Name:</label>
                    <span>{profileData.name || 'Not set'}</span>
                  </div>
                  <div className="detail-row">
                    <label>Email:</label>
                    <span>{profileData.email}</span>
                  </div>
                  {profileData.username && (
                    <div className="detail-row">
                      <label>Username:</label>
                      <span>@{profileData.username}</span>
                    </div>
                  )}
                  <div className="detail-row">
                    <label>Mobile:</label>
                    <span>{profileData.mobile_number || 'Not set'}</span>
                  </div>
                  <button 
                    className="edit-button"
                    onClick={() => setEditMode(true)}
                  >
                    Edit Profile
                  </button>
                </div>
              ) : (
                <form onSubmit={handleProfileUpdate} className="profile-form">
                  <div className="form-group">
                    <label>Full Name</label>
                    <input
                      type="text"
                      value={profileData.name}
                      onChange={(e) => setProfileData({...profileData, name: e.target.value})}
                      placeholder="Enter your full name"
                    />
                  </div>
                  <div className="form-group">
                    <label>Mobile Number</label>
                    <input
                      type="tel"
                      value={profileData.mobile_number || ''}
                      onChange={(e) => setProfileData({...profileData, mobile_number: e.target.value})}
                      placeholder="Enter your mobile number"
                    />
                  </div>
                  <div className="form-actions">
                    <button type="submit" disabled={loading}>
                      {loading ? 'Saving...' : 'Save Changes'}
                    </button>
                    <button type="button" onClick={() => setEditMode(false)}>
                      Cancel
                    </button>
                  </div>
                </form>
              )}

              {profileData.has_password && (
                <div className="password-section">
                  <h4>Change Password</h4>
                  <form onSubmit={handlePasswordChange} className="password-form">
                    <div className="form-group">
                      <label>Current Password</label>
                      <input
                        type="password"
                        value={passwordData.current_password}
                        onChange={(e) => setPasswordData({...passwordData, current_password: e.target.value})}
                        required
                      />
                    </div>
                    <div className="form-group">
                      <label>New Password</label>
                      <input
                        type="password"
                        value={passwordData.new_password}
                        onChange={(e) => setPasswordData({...passwordData, new_password: e.target.value})}
                        required
                      />
                    </div>
                    <div className="form-group">
                      <label>Confirm New Password</label>
                      <input
                        type="password"
                        value={passwordData.confirm_password}
                        onChange={(e) => setPasswordData({...passwordData, confirm_password: e.target.value})}
                        required
                      />
                    </div>
                    <button type="submit" disabled={loading}>
                      {loading ? 'Changing...' : 'Change Password'}
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}

          {activeTab === 'connectors' && (
            <div className="connectors-section">
              <div className="connectors-intro">
                <p>Connect your favorite services to access and manage your data in one place.</p>
              </div>

              {connectorsLoading ? (
                <div className="loading">Loading connectors...</div>
              ) : (
                <div className="connectors-grid">
                  {connectors.map(connector => {
                    const info = connectorInfo[connector.service_name];
                    return (
                      <div key={connector.service_name} className={`connector-card ${connector.is_connected ? 'connected' : ''}`}>
                        <div className="connector-header" style={{ borderTopColor: info?.color }}>
                          <span className="connector-icon">{info?.icon}</span>
                          <h4>{info?.name}</h4>
                        </div>
                        <p className="connector-description">{info?.description}</p>
                        
                        {connector.is_connected ? (
                          <div className="connector-status connected">
                            <div className="status-info">
                              <span className="status-dot"></span>
                              <span>Connected</span>
                            </div>
                            {connector.service_email && (
                              <p className="service-email">{connector.service_email}</p>
                            )}
                            <button 
                              className="disconnect-button"
                              onClick={() => handleDisconnect(connector.service_name)}
                            >
                              Disconnect
                            </button>
                          </div>
                        ) : (
                          <div className="connector-status">
                            <button 
                              className="connect-button"
                              onClick={() => handleConnect(connector.service_name)}
                              style={{ backgroundColor: info?.color }}
                            >
                              Connect
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default UserProfile;