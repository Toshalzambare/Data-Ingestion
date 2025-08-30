// Test file for chat API integration
// This file can be run in the browser console to test API functionality

const testChatIntegration = async () => {
  console.log('Starting Chat API Integration Test...');

  // Test API helper function
  const apiCall = async (url, options = {}, retries = 3) => {
    for (let i = 0; i <= retries; i++) {
      try {
        const response = await fetch(url, {
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            ...options.headers
          },
          ...options
        });
        
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        return await response.json();
      } catch (error) {
        if (i === retries) {
          console.error(`API call failed after ${retries + 1} attempts:`, error);
          throw error;
        }
        // Exponential backoff
        await new Promise(resolve => setTimeout(resolve, Math.pow(2, i) * 1000));
      }
    }
  };

  try {
    // Test 1: Fetch existing chat sessions
    console.log('Test 1: Fetching chat sessions...');
    const sessionsData = await apiCall('http://localhost:8000/chats');
    console.log('✅ Chat sessions fetched:', sessionsData);

    // Test 2: Create a new chat session
    console.log('Test 2: Creating new chat session...');
    const newSession = await apiCall('http://localhost:8000/chats', {
      method: 'POST',
      body: JSON.stringify({
        title: 'Test Chat Session',
        is_focus_mode: false,
        focus_files: []
      })
    });
    console.log('✅ New session created:', newSession);

    // Test 3: Add a message to the chat
    console.log('Test 3: Adding message to chat...');
    const messageResponse = await apiCall(`http://localhost:8000/chats/${newSession.id}/messages`, {
      method: 'POST',
      body: JSON.stringify({
        content: 'Hello, this is a test message!',
        sender: 'user',
        message_type: 'text'
      })
    });
    console.log('✅ Message added:', messageResponse);

    // Test 4: Get chat session with messages
    console.log('Test 4: Retrieving chat session with messages...');
    const fullSession = await apiCall(`http://localhost:8000/chats/${newSession.id}`);
    console.log('✅ Full session retrieved:', fullSession);

    // Test 5: Update chat session
    console.log('Test 5: Updating chat session...');
    const updatedSession = await apiCall(`http://localhost:8000/chats/${newSession.id}`, {
      method: 'PUT',
      body: JSON.stringify({
        title: 'Updated Test Chat Session',
        focus_files: ['test-file-1', 'test-file-2']
      })
    });
    console.log('✅ Session updated:', updatedSession);

    // Test 6: Delete chat session
    console.log('Test 6: Deleting chat session...');
    await apiCall(`http://localhost:8000/chats/${newSession.id}`, {
      method: 'DELETE'
    });
    console.log('✅ Session deleted');

    console.log('🎉 All tests passed! Chat API integration is working correctly.');

  } catch (error) {
    console.error('❌ Test failed:', error);
    console.log('Make sure the backend server is running and you are logged in.');
  }
};

// Uncomment the line below to run the test automatically
// testChatIntegration();

console.log('Chat API Integration Test loaded. Run testChatIntegration() to start the test.');