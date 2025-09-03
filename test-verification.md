# Focus Citations Verification Checklist

## ✅ Implementation Completed:

### 1. **Grouping by File Name** ✓
- Citations are grouped by `file_name` 
- Each file appears only once in the list
- Multiple excerpts from same file are collected under one entry

### 2. **Collapsible Excerpts List** ✓
- Click file header or arrow button to expand/collapse
- Excerpts hidden by default (collapsed state)
- Smooth expand/collapse animation

### 3. **No Content Display Initially** ✓
- File header shows only:
  - File icon
  - File name
  - Excerpt count (e.g., "(3 excerpts)")
- Full content NOT shown until expanded

### 4. **Excerpt Display When Expanded** ✓
- Shows citation number [id]
- Shows truncated text (100 chars max)
- Each excerpt is clickable

### 5. **Interactive Features** ✓
- **Individual Excerpt Click**: Opens preview with that specific excerpt
- **View File Button (eye icon)**: Opens full file with all excerpts
- **Export Function**: Updated to work with grouped structure

### 6. **Visual Design** ✓
- File groups in cards with borders
- Dark theme consistent
- Hover effects on all interactive elements
- Clear visual hierarchy

### 7. **Most Recent First** ✓
- New citations added with timestamps
- Citations prepended to list (newest first)

## Code Structure:
```javascript
// Data structure after grouping:
{
  "document.txt": {
    file_name: "document.txt",
    file_id: "abc123",
    excerpts: [
      { id: 3, chunk_content: "latest excerpt...", timestamp: 1234567890 },
      { id: 2, chunk_content: "previous excerpt...", timestamp: 1234567880 },
      { id: 1, chunk_content: "first excerpt...", timestamp: 1234567870 }
    ]
  },
  "report.pdf": {
    file_name: "report.pdf",
    file_id: "def456",
    excerpts: [
      { id: 4, chunk_content: "excerpt from report...", timestamp: 1234567895 }
    ]
  }
}
```

## Testing Steps:
1. Start focus mode with multiple files
2. Ask questions that use different files
3. Ask multiple questions about the same file
4. Verify file grouping (no duplicates)
5. Test expand/collapse functionality
6. Click individual excerpts for preview
7. Click view file button for full file view
8. Test export functionality

The implementation is complete and properly structured as requested!