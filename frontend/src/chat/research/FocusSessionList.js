import React from 'react';
import './FocusSessionList.css';

const FocusSessionList = ({ focusSessions, activeFocusSession, onSelectSession }) => {
  return (
    <div className="focus-session-list">
      <div className="focus-list-header">
        <h4>Focus Sessions</h4>
        <span className="session-count">{focusSessions.length}</span>
      </div>
      
      <div className="sessions-container">
        {focusSessions.length === 0 ? (
          <div className="no-sessions">
            No focus sessions yet
          </div>
        ) : (
          focusSessions.map(session => (
            <div
              key={session.id}
              className={`focus-session-item ${
                activeFocusSession?.id === session.id ? 'active' : ''
              } ${session.state === 'closed' ? 'closed' : ''}`}
              onClick={() => onSelectSession(session)}
            >
              <div className="session-header">
                <span className="session-name">{session.name}</span>
                {session.state === 'active' && (
                  <span className="active-indicator"></span>
                )}
              </div>
              
              <div className="session-details">
                <span className="file-count">
                  {session.focus_files?.length || 0} files
                </span>
                <span className="message-count">
                  {session.message_count || 0} messages
                </span>
              </div>
              
              <div className="session-files">
                {session.focus_files?.slice(0, 2).map((file, index) => (
                  <span key={index} className="file-tag">
                    {file.file_name?.split('/').pop() || file.file_name}
                  </span>
                ))}
                {session.focus_files?.length > 2 && (
                  <span className="more-files">
                    +{session.focus_files.length - 2} more
                  </span>
                )}
              </div>
              
              <div className="session-time">
                {new Date(session.created_at).toLocaleString()}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default FocusSessionList;