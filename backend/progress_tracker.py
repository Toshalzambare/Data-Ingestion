"""
Progress tracking system for concurrent task execution
"""
import redis
import json
from typing import Optional

class ProgressTracker:
    """Thread-safe progress tracker for concurrent tasks"""
    
    def __init__(self, redis_host='localhost', redis_port=6379, redis_db=0):
        self.redis_client = redis.Redis(host=redis_host, port=redis_port, db=redis_db, decode_responses=True)
    
    def init_sync(self, user_email: str, total_tasks: int, total_weight: int):
        """Initialize a new sync operation"""
        key = f"sync:{user_email}"
        data = {
            'total_tasks': total_tasks,
            'total_weight': total_weight,
            'completed_tasks': 0,
            'completed_weight': 0,
            'status': 'running'
        }
        self.redis_client.hset(key, mapping={k: json.dumps(v) for k, v in data.items()})
        self.redis_client.expire(key, 3600)  # Expire after 1 hour
        
    def update_task_progress(self, user_email: str, task_weight: int, file_name: str = None, 
                           is_complete: bool = False, progress_percent: int = None):
        """Update progress for a single task (thread-safe)"""
        key = f"sync:{user_email}"
        tasks_key = f"sync_tasks:{user_email}"
        
        # Use Redis pipeline for atomic operations
        pipe = self.redis_client.pipeline()
        
        # Track individual file progress
        if file_name and progress_percent is not None:
            pipe.hset(tasks_key, file_name, json.dumps({
                'progress': progress_percent,
                'weight': task_weight,
                'complete': is_complete
            }))
            pipe.expire(tasks_key, 3600)
        
        if is_complete:
            # Increment completed tasks and weight atomically
            pipe.hincrby(key, 'completed_tasks', 1)
            pipe.hincrby(key, 'completed_weight', task_weight)
            
            # Mark file as complete
            if file_name:
                pipe.hset(tasks_key, file_name, json.dumps({
                    'progress': 100,
                    'weight': task_weight,
                    'complete': True
                }))
        
        # Get current state and all task statuses
        pipe.hgetall(key)
        pipe.hgetall(tasks_key)
        results = pipe.execute()
        
        if results[-2]:  # If sync key exists
            state = {k: json.loads(v) if v else 0 for k, v in results[-2].items()}
            tasks_status = results[-1] or {}
            
            # Calculate true weighted progress based on all files
            total_weight = state.get('total_weight', 1)
            weighted_progress = 0
            
            for task_data in tasks_status.values():
                task_info = json.loads(task_data)
                file_progress = task_info.get('progress', 0)
                file_weight = task_info.get('weight', 1)
                # Add weighted contribution of this file
                weighted_progress += (file_progress / 100) * file_weight
            
            # Calculate overall progress percentage
            progress = min(100, int((weighted_progress / total_weight) * 100)) if total_weight > 0 else 0
            
            completed_tasks = state.get('completed_tasks', 0)
            total_tasks = state.get('total_tasks', 1)
            
            # Get list of in-progress files
            in_progress_files = []
            for fname, data in tasks_status.items():
                info = json.loads(data)
                if not info.get('complete', False) and info.get('progress', 0) > 0:
                    in_progress_files.append(fname)
            
            return {
                'progress': progress,
                'completed_tasks': completed_tasks,
                'total_tasks': total_tasks,
                'is_complete': completed_tasks >= total_tasks,
                'in_progress_files': in_progress_files[:3]  # Show top 3 files in progress
            }
        
        return None
    
    def mark_sync_complete(self, user_email: str):
        """Mark sync as complete and clean up"""
        key = f"sync:{user_email}"
        tasks_key = f"sync_tasks:{user_email}"
        
        self.redis_client.hset(key, 'status', json.dumps('complete'))
        self.redis_client.expire(key, 60)  # Keep for 1 minute after completion
        self.redis_client.delete(tasks_key)  # Clean up task tracking
    
    def get_sync_status(self, user_email: str) -> Optional[dict]:
        """Get current sync status"""
        key = f"sync:{user_email}"
        data = self.redis_client.hgetall(key)
        
        if data:
            return {k: json.loads(v) if v else None for k, v in data.items()}
        return None
    
    def cancel_sync(self, user_email: str):
        """Cancel and clean up sync tracking"""
        key = f"sync:{user_email}"
        tasks_key = f"sync_tasks:{user_email}"
        self.redis_client.delete(key)
        self.redis_client.delete(tasks_key)

# Global instance
progress_tracker = ProgressTracker()