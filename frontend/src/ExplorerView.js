// In src/ExplorerView.js

import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from './config/api';

// This component receives a function from App.js to handle tag clicks
export default function ExplorerView({ onTagClick }) {
  const [tags, setTags] = useState({ key_topics: [], project_names: [] });
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const fetchTags = async () => {
      try {
        setIsLoading(true);
        const response = await fetch(`${API_BASE_URL}/tags`, { credentials: 'include' });
        if (response.ok) {
          const data = await response.json();
          setTags(data);
        }
      } catch (error) {
        console.error("Failed to fetch tags:", error);
      } finally {
        setIsLoading(false);
      }
    };
    fetchTags();
  }, []);

  if (isLoading) {
    return <div className="explorer-view"><p>Loading discovered topics...</p></div>;
  }

  return (
    <div className="explorer-view">
      <h2>Explorer</h2>
      <p>Browse the key topics and projects the AI has discovered across all your documents.</p>

      <div className="tag-group">
        <h3>Key Topics</h3>
        <div className="tag-container">
          {tags.key_topics.length > 0 ? (
            tags.key_topics.map(topic => (
              <button key={topic} onClick={() => onTagClick(topic)} className="tag-button">
                {topic}
              </button>
            ))
          ) : (
            <p className="no-tags-message">No topics discovered yet.</p>
          )}
        </div>
      </div>

      <div className="tag-group">
        <h3>Project Names</h3>
        <div className="tag-container">
          {tags.project_names.length > 0 ? (
            tags.project_names.map(project => (
              <button key={project} onClick={() => onTagClick(project)} className="tag-button">
                {project}
              </button>
            ))
          ) : (
            <p className="no-tags-message">No projects discovered yet.</p>
          )}
        </div>
      </div>
    </div>
  );
}