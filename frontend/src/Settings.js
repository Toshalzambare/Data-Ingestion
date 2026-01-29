import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE_URL } from './config/api';

export default function Settings({ currentUser }) {
  const [rules, setRules] = useState([]);
  const [newRuleValue, setNewRuleValue] = useState('');
  // Set the default rule type to the new 'file_exclude' option
  const [newRuleType, setNewRuleType] = useState('file_exclude');

  const fetchRules = useCallback(async () => {
    if (!currentUser) return;
    try {
      const response = await fetch(`${API_BASE_URL}/settings/rules`, { credentials: 'include' });
      if (response.ok) {
        const data = await response.json();
        setRules(data.rules || []);
      }
    } catch (error) {
      console.error("Failed to fetch rules:", error);
    }
  }, [currentUser]);

  useEffect(() => {
    fetchRules();
  }, [fetchRules]);

  const handleAddRule = async (e) => {
    e.preventDefault();
    if (!newRuleValue.trim()) return;
    try {
      const response = await fetch(`${API_BASE_URL}/settings/rules`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rule_type: newRuleType, value: newRuleValue }),
        credentials: 'include'
      });
      if (response.ok) {
        setNewRuleValue('');
        fetchRules(); // Refresh the list
      } else {
        alert("Failed to add rule. It might already exist.");
      }
    } catch (error) {
      console.error("Failed to add rule:", error);
    }
  };

  const handleDeleteRule = async (ruleId) => {
    if (!window.confirm("Are you sure you want to delete this rule?")) return;
    try {
      await fetch(`${API_BASE_URL}/settings/rules/${ruleId}`, {
        method: 'DELETE',
        credentials: 'include'
      });
      fetchRules(); // Refresh the list
    } catch (error) {
      console.error("Failed to delete rule:", error);
    }
  };

  // Filter rules for each type
  const folderRules = rules.filter(r => r.rule_type === 'folder_exclude');
  const filetypeRules = rules.filter(r => r.rule_type === 'filetype_exclude');
  const fileRules = rules.filter(r => r.rule_type === 'file_exclude');

  return (
    <div className="settings-view">
      <h3>Ingestion Rules</h3>
      <p>Exclude specific folders, file types, or exact file names from being synced. Rules are case-insensitive.</p>
      
      <form onSubmit={handleAddRule} className="add-rule-form">
        <select value={newRuleType} onChange={(e) => setNewRuleType(e.target.value)}>
          {/* Add the new 'Exclude File Name' option */}
          <option value="file_exclude">Exclude File Name</option>
          <option value="folder_exclude">Exclude Folder</option>
          <option value="filetype_exclude">Exclude File Type</option>
        </select>
        <input 
          type="text" 
          value={newRuleValue} 
          onChange={(e) => setNewRuleValue(e.target.value)} 
          // Make the placeholder text dynamic to guide the user
          placeholder={
            newRuleType === 'folder_exclude' ? 'Enter folder name...' :
            newRuleType === 'filetype_exclude' ? 'Enter extension (e.g., .zip)...' :
            'Enter exact file name (e.g., report.pdf)...'
          }
        />
        <button type="submit" className="button-primary">+</button>
      </form>

      <div className="rules-display">
        {/* Add a new column to display the file exclusion rules */}
        <div className="rule-column">
          <h4>Excluded File Names</h4>
          <ul className="rule-list">
            {fileRules.map(rule => (
              <li key={rule.id}>
                <span>{rule.value}</span>
                <button onClick={() => handleDeleteRule(rule.id)} className="button-delete-small">x</button>
              </li>
            ))}
             {fileRules.length === 0 && <li className="empty-rule-list">No file name rules added.</li>}
          </ul>
        </div>
        <div className="rule-column">
          <h4>Excluded Folders</h4>
          <ul className="rule-list">
            {folderRules.map(rule => (
              <li key={rule.id}>
                <span>{rule.value}</span>
                <button onClick={() => handleDeleteRule(rule.id)} className="button-delete-small">x</button>
              </li>
            ))}
            {folderRules.length === 0 && <li className="empty-rule-list">No folder rules added.</li>}
          </ul>
        </div>
        <div className="rule-column">
          <h4>Excluded File Types</h4>
          <ul className="rule-list">
            {filetypeRules.map(rule => (
              <li key={rule.id}>
                <span>{rule.value}</span>
                <button onClick={() => handleDeleteRule(rule.id)} className="button-delete-small">x</button>
              </li>
            ))}
            {filetypeRules.length === 0 && <li className="empty-rule-list">No file type rules added.</li>}
          </ul>
        </div>
      </div>
    </div>
  );
}
