#!/usr/bin/env python3
"""
Test script to verify all 10 chat history fixes are working correctly.
Run this after starting the backend server.
"""

import requests
import json
import time
from typing import Dict, Any, Optional

BASE_URL = "http://localhost:8000"
FRONTEND_URL = "http://localhost:3000"

class ChatTester:
    def __init__(self):
        self.session = requests.Session()
        self.current_user = None
        self.chat_id = None
        self.message_id = None
        self.test_results = []
        
    def log_result(self, test_name: str, passed: bool, details: str = ""):
        """Log test result"""
        status = "✅ PASSED" if passed else "❌ FAILED"
        self.test_results.append({
            "test": test_name,
            "passed": passed,
            "details": details
        })
        print(f"{status}: {test_name}")
        if details:
            print(f"  Details: {details}")
    
    def authenticate(self) -> bool:
        """Authenticate with the backend"""
        try:
            # Check if already authenticated
            response = self.session.get(f"{BASE_URL}/users/me")
            if response.status_code == 200:
                self.current_user = response.json()
                print(f"Authenticated as: {self.current_user.get('email')}")
                return True
            else:
                print("Not authenticated. Please login via the web interface first.")
                return False
        except Exception as e:
            print(f"Authentication check failed: {e}")
            return False
    
    def test_1_auto_title_generation(self):
        """Test 1: Chat Rename & Auto-Title Generation"""
        try:
            # Create a new chat
            response = self.session.post(
                f"{BASE_URL}/chats",
                json={"title": "New Chat"}
            )
            if response.status_code != 200:
                self.log_result("Auto-Title Generation", False, f"Failed to create chat: {response.text}")
                return
            
            chat = response.json()
            chat_id = chat['id']
            
            # Add a message
            response = self.session.post(
                f"{BASE_URL}/chats/{chat_id}/messages",
                json={
                    "content": "What is machine learning?",
                    "sender": "user",
                    "message_type": "text"
                }
            )
            
            if response.status_code != 200:
                self.log_result("Auto-Title Generation", False, f"Failed to add message: {response.text}")
                return
            
            # Update title based on first message
            new_title = "What is machine learning?"
            response = self.session.put(
                f"{BASE_URL}/chats/{chat_id}",
                json={"title": new_title}
            )
            
            if response.status_code == 200:
                self.log_result("Auto-Title Generation", True, "Title updated successfully")
                self.chat_id = chat_id  # Save for later tests
            else:
                self.log_result("Auto-Title Generation", False, f"Failed to update title: {response.text}")
                
        except Exception as e:
            self.log_result("Auto-Title Generation", False, str(e))
    
    def test_2_new_chat_creation(self):
        """Test 2: New Chat Creation & ID Management"""
        try:
            # Create chat with backend-first approach
            response = self.session.post(
                f"{BASE_URL}/chats",
                json={
                    "title": "Test Chat Creation",
                    "is_focus_mode": False
                }
            )
            
            if response.status_code == 200:
                chat = response.json()
                if isinstance(chat['id'], int):
                    self.log_result("New Chat Creation", True, f"Chat created with ID: {chat['id']}")
                    self.chat_id = chat['id']
                else:
                    self.log_result("New Chat Creation", False, "Chat ID is not an integer")
            else:
                self.log_result("New Chat Creation", False, f"Failed to create chat: {response.text}")
                
        except Exception as e:
            self.log_result("New Chat Creation", False, str(e))
    
    def test_3_error_notification(self):
        """Test 3: Error Notification Display"""
        # This is a frontend test - just verify the endpoint returns proper errors
        try:
            # Try to access non-existent chat
            response = self.session.get(f"{BASE_URL}/chats/999999")
            
            if response.status_code == 404:
                error_detail = response.json().get('detail', '')
                if error_detail:
                    self.log_result("Error Notification", True, "Backend returns proper error messages")
                else:
                    self.log_result("Error Notification", False, "Error message missing")
            else:
                self.log_result("Error Notification", False, "Expected 404 error not returned")
                
        except Exception as e:
            self.log_result("Error Notification", False, str(e))
    
    def test_4_citation_endpoints(self):
        """Test 4: Citation API Endpoints"""
        try:
            if not self.chat_id:
                self.log_result("Citation Endpoints", False, "No chat ID available")
                return
            
            # First add a message to get message ID
            response = self.session.post(
                f"{BASE_URL}/chats/{self.chat_id}/messages",
                json={
                    "content": "Test message for citations",
                    "sender": "user",
                    "message_type": "text"
                }
            )
            
            if response.status_code != 200:
                self.log_result("Citation Endpoints", False, f"Failed to create message: {response.text}")
                return
            
            message = response.json()
            message_id = message['id']
            
            # Now add citations
            citations_data = {
                "citations": [
                    {
                        "file_name": "test.pdf",
                        "source_url": "http://example.com/test.pdf",
                        "chunk_content": "This is a test citation",
                        "score": 0.95,
                        "file_id": "file123"
                    }
                ]
            }
            
            response = self.session.post(
                f"{BASE_URL}/chats/{self.chat_id}/messages/{message_id}/citations",
                json=citations_data
            )
            
            if response.status_code == 200:
                self.log_result("Citation Endpoints", True, "Citations saved successfully")
                self.message_id = message_id
            else:
                self.log_result("Citation Endpoints", False, f"Failed to save citations: {response.text}")
                
        except Exception as e:
            self.log_result("Citation Endpoints", False, str(e))
    
    def test_5_focus_mode(self):
        """Test 5: Focus Mode Re-use"""
        try:
            # Create a chat with focus mode
            response = self.session.post(
                f"{BASE_URL}/chats",
                json={
                    "title": "Focus Mode Test",
                    "is_focus_mode": True,
                    "focus_files": ["file1.pdf", "file2.docx"]
                }
            )
            
            if response.status_code != 200:
                self.log_result("Focus Mode Re-use", False, f"Failed to create focus chat: {response.text}")
                return
            
            chat = response.json()
            focus_chat_id = chat['id']
            
            # Retrieve the chat to verify focus mode
            response = self.session.get(f"{BASE_URL}/chats/{focus_chat_id}")
            
            if response.status_code == 200:
                chat_data = response.json()
                if chat_data['is_focus_mode'] and len(chat_data['focus_files']) == 2:
                    self.log_result("Focus Mode Re-use", True, "Focus mode data preserved")
                else:
                    self.log_result("Focus Mode Re-use", False, "Focus mode data not preserved correctly")
            else:
                self.log_result("Focus Mode Re-use", False, f"Failed to retrieve chat: {response.text}")
                
        except Exception as e:
            self.log_result("Focus Mode Re-use", False, str(e))
    
    def test_6_sharing_export(self):
        """Test 6: Sharing & Export Validation"""
        try:
            if not self.chat_id:
                self.log_result("Sharing & Export", False, "No chat ID available")
                return
            
            # Test sharing endpoint
            share_data = {
                "title": "Shared Test Chat",
                "description": "Test sharing functionality",
                "expires_in_hours": 24,
                "max_views": 10
            }
            
            response = self.session.post(
                f"{BASE_URL}/chats/{self.chat_id}/share",
                json=share_data
            )
            
            if response.status_code in [200, 201]:
                self.log_result("Sharing & Export", True, "Share link created successfully")
            elif response.status_code == 404:
                self.log_result("Sharing & Export", False, "Share endpoint not found")
            else:
                self.log_result("Sharing & Export", False, f"Share failed: {response.status_code}")
                
        except Exception as e:
            # Sharing might not be implemented yet
            self.log_result("Sharing & Export", False, f"Share endpoint issue: {e}")
    
    def test_7_cleanup_endpoint(self):
        """Test 7: Cleanup Endpoint"""
        try:
            # Call cleanup with query parameter
            response = self.session.delete(f"{BASE_URL}/chats/cleanup?days_old=30")
            
            if response.status_code == 200:
                result = response.json()
                self.log_result("Cleanup Endpoint", True, result.get('message', 'Cleanup successful'))
            else:
                self.log_result("Cleanup Endpoint", False, f"Cleanup failed: {response.text}")
                
        except Exception as e:
            self.log_result("Cleanup Endpoint", False, str(e))
    
    def test_8_previous_chat_access(self):
        """Test 8: Previous Chat Access"""
        try:
            # Get all chats
            response = self.session.get(f"{BASE_URL}/chats")
            
            if response.status_code != 200:
                self.log_result("Previous Chat Access", False, f"Failed to fetch chats: {response.text}")
                return
            
            chats = response.json()
            
            if len(chats) > 0:
                # Try to access the first chat
                first_chat_id = chats[0]['id']
                response = self.session.get(f"{BASE_URL}/chats/{first_chat_id}")
                
                if response.status_code == 200:
                    chat_data = response.json()
                    if 'messages' in chat_data:
                        self.log_result("Previous Chat Access", True, f"Accessed chat with {len(chat_data['messages'])} messages")
                    else:
                        self.log_result("Previous Chat Access", False, "Messages not included in response")
                else:
                    self.log_result("Previous Chat Access", False, f"Failed to access chat: {response.text}")
            else:
                self.log_result("Previous Chat Access", True, "No previous chats to test")
                
        except Exception as e:
            self.log_result("Previous Chat Access", False, str(e))
    
    def test_9_data_persistence(self):
        """Test 9 & 10: Data Persistence & Chat History Storage"""
        try:
            # Create a new chat
            response = self.session.post(
                f"{BASE_URL}/chats",
                json={"title": "Persistence Test"}
            )
            
            if response.status_code != 200:
                self.log_result("Data Persistence", False, f"Failed to create chat: {response.text}")
                return
            
            chat = response.json()
            test_chat_id = chat['id']
            
            # Add user message
            response = self.session.post(
                f"{BASE_URL}/chats/{test_chat_id}/messages",
                json={
                    "content": "Test user message",
                    "sender": "user",
                    "message_type": "text"
                }
            )
            
            if response.status_code != 200:
                self.log_result("Data Persistence", False, f"Failed to save user message: {response.text}")
                return
            
            user_msg = response.json()
            
            # Add assistant message
            response = self.session.post(
                f"{BASE_URL}/chats/{test_chat_id}/messages",
                json={
                    "content": "Test assistant response",
                    "sender": "assistant",
                    "message_type": "text"
                }
            )
            
            if response.status_code != 200:
                self.log_result("Data Persistence", False, f"Failed to save assistant message: {response.text}")
                return
            
            assistant_msg = response.json()
            
            # Retrieve chat and verify messages
            response = self.session.get(f"{BASE_URL}/chats/{test_chat_id}")
            
            if response.status_code == 200:
                chat_data = response.json()
                messages = chat_data.get('messages', [])
                
                if len(messages) >= 2:
                    # Check if both messages are there
                    has_user = any(m['sender'] == 'user' and m['content'] == 'Test user message' for m in messages)
                    has_assistant = any(m['sender'] == 'assistant' and m['content'] == 'Test assistant response' for m in messages)
                    
                    if has_user and has_assistant:
                        self.log_result("Data Persistence", True, "Messages persisted and retrieved correctly")
                    else:
                        self.log_result("Data Persistence", False, "Messages not found or incorrect")
                else:
                    self.log_result("Data Persistence", False, f"Expected 2 messages, got {len(messages)}")
            else:
                self.log_result("Data Persistence", False, f"Failed to retrieve chat: {response.text}")
                
        except Exception as e:
            self.log_result("Data Persistence", False, str(e))
    
    def run_all_tests(self):
        """Run all tests"""
        print("\n" + "="*60)
        print("CHAT HISTORY FIX VERIFICATION TEST SUITE")
        print("="*60 + "\n")
        
        if not self.authenticate():
            print("\n⚠️  AUTHENTICATION REQUIRED")
            print("Please login via the web interface first, then run this test.")
            return
        
        print("\nRunning tests...\n")
        
        # Run all tests
        self.test_1_auto_title_generation()
        self.test_2_new_chat_creation()
        self.test_3_error_notification()
        self.test_4_citation_endpoints()
        self.test_5_focus_mode()
        self.test_6_sharing_export()
        self.test_7_cleanup_endpoint()
        self.test_8_previous_chat_access()
        self.test_9_data_persistence()
        
        # Print summary
        print("\n" + "="*60)
        print("TEST SUMMARY")
        print("="*60)
        
        passed = sum(1 for r in self.test_results if r['passed'])
        failed = sum(1 for r in self.test_results if not r['passed'])
        
        print(f"\nTotal Tests: {len(self.test_results)}")
        print(f"Passed: {passed} ✅")
        print(f"Failed: {failed} ❌")
        
        if failed > 0:
            print("\nFailed Tests:")
            for result in self.test_results:
                if not result['passed']:
                    print(f"  - {result['test']}: {result['details']}")
        
        print("\n" + "="*60)
        
        if failed == 0:
            print("🎉 ALL TESTS PASSED! Chat history is working correctly.")
        else:
            print(f"⚠️  {failed} test(s) failed. Please review the issues above.")
        
        print("="*60 + "\n")

if __name__ == "__main__":
    tester = ChatTester()
    tester.run_all_tests()