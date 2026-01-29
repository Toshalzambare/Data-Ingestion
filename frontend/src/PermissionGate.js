import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { API_BASE_URL } from './config/api';
import './PermissionGate.css';

const serviceDetails = {
  google_drive: {
    icon: '📁',
    name: 'Google Drive',
    description: 'Connect Google Drive to access and manage your files'
  },
  gmail: {
    icon: '📧',
    name: 'Gmail',
    description: 'Connect Gmail to access and manage your emails'
  },
  google_calendar: {
    icon: '📅',
    name: 'Google Calendar',
    description: 'Connect Google Calendar to access your events'
  },
  google_photos: {
    icon: '📷',
    name: 'Google Photos',
    description: 'Connect Google Photos to access your images'
  },
  onedrive: {
    icon: '☁️',
    name: 'Microsoft OneDrive',
    description: 'Connect OneDrive to access and manage your files'
  }
};

function PermissionGate({ 
  children, 
  requiredService, 
  serviceName = 'this service',
  onConnect 
}) {
  const navigate = useNavigate();
  const [hasPermission, setHasPermission] = useState(false);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line no-unused-vars
  const [connectedServices, setConnectedServices] = useState([]);

  useEffect(() => {
    checkPermissions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requiredService]);

  const checkPermissions = async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/auth/connectors/status`, {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setConnectedServices(data.connected_services || []);
        setHasPermission(data.connected_services.includes(requiredService));
      } else if (response.status === 401) {
        // User not authenticated
        navigate('/login');
      }
    } catch (error) {
      console.error('Error checking permissions:', error);
      setHasPermission(false);
    } finally {
      setLoading(false);
    }
  };

  const handleGoToConnectors = () => {
    if (onConnect) {
      onConnect();
    } else {
      navigate('/profile?tab=connectors');
    }
  };

  const handleDirectConnect = async () => {
    // Initiate OAuth connection directly
    try {
      const response = await fetch(`${API_BASE_URL}/auth/connectors/connect`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({ service_name: requiredService })
      });
      
      if (response.ok) {
        const data = await response.json();
        if (data.auth_url) {
          window.location.href = data.auth_url;
        }
      }
    } catch (error) {
      console.error('Error initiating connection:', error);
      // Fall back to navigating to connectors page
      handleGoToConnectors();
    }
  };

  if (loading) {
    return (
      <div className="permission-gate-loading">
        <div className="loading-spinner"></div>
        <p>Checking permissions...</p>
      </div>
    );
  }

  if (!hasPermission) {
    return (
      <div className="permission-gate-overlay">
        <div className="permission-gate-blur">
          {children}
        </div>
        <div className="permission-gate-dialog">
          <div className="gate-icon">
            <svg width="64" height="64" viewBox="0 0 64 64" fill="none">
              <circle cx="32" cy="32" r="30" stroke="currentColor" strokeWidth="4"/>
              <path d="M32 20V34" stroke="currentColor" strokeWidth="4" strokeLinecap="round"/>
              <circle cx="32" cy="42" r="2" fill="currentColor"/>
            </svg>
          </div>
          <h2>Connection Required</h2>
          <p>To access {serviceName}, you need to connect your account first.</p>
          <div className="gate-service-info">
            {getServiceInfo(requiredService)}
          </div>
          <div className="gate-actions">
            <button 
              className="gate-connect-button primary"
              onClick={handleDirectConnect}
            >
              Connect {serviceDetails[requiredService]?.name || serviceName}
            </button>
            <button 
              className="gate-connect-button secondary"
              onClick={handleGoToConnectors}
            >
              Manage All Connectors
            </button>
            <button 
              className="gate-back-button"
              onClick={() => navigate(-1)}
            >
              Go Back
            </button>
          </div>
        </div>
      </div>
    );
  }

  return children;
}

function getServiceInfo(service) {
  const details = serviceDetails[service] || {
    icon: '🔗',
    name: service,
    description: `Connect ${service} to access this feature`
  };

  return (
    <div className="service-info">
      <span className="service-icon">{details.icon}</span>
      <div className="service-text">
        <h3>{details.name}</h3>
        <p>{details.description}</p>
      </div>
    </div>
  );
}

export default PermissionGate;