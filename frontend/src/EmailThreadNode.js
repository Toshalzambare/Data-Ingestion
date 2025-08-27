// In frontend/src/EmailThreadNode.js

import React, { useState } from 'react';
import EmailNode from './EmailNode';

export default function EmailThreadNode({ thread, isSyncedMap, setIsSyncing, onActionComplete }) {
  const [isOpen, setIsOpen] = useState(false);

  if (thread.length === 1) {
    const email = thread[0];
    return (
      <EmailNode
        email={email}
        isSynced={isSyncedMap.get(email.id)}
        setIsSyncing={setIsSyncing}
        onActionComplete={onActionComplete}
      />
    );
  }

  const firstEmail = thread[0];
  const otherEmails = thread.slice(1);

  return (
    <div className="email-thread-node">
      <div className="thread-header">
        <EmailNode
          email={firstEmail}
          isSynced={isSyncedMap.get(firstEmail.id)}
          setIsSyncing={setIsSyncing}
          onActionComplete={onActionComplete}
        />
        <button className="thread-toggle" onClick={() => setIsOpen(!isOpen)}>
          {isOpen ? 'Collapse' : `Show ${otherEmails.length} more...`}
        </button>
      </div>
      {isOpen && (
        <div className="thread-children">
          {otherEmails.map(email => (
            <EmailNode
              key={email.id}
              email={email}
              isSynced={isSyncedMap.get(email.id)}
              setIsSyncing={setIsSyncing}
              onActionComplete={onActionComplete}
            />
          ))}
        </div>
      )}
    </div>
  );
}