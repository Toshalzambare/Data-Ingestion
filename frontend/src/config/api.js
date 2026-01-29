// Centralized API configuration
// Uses REACT_APP_API_URL from environment, falls back to localhost for development
export const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';

// Helper function to construct API URLs
export const apiUrl = (path) => `${API_BASE_URL}${path.startsWith('/') ? path : '/' + path}`;
