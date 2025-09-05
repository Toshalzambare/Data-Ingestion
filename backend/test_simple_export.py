from fastapi import FastAPI, Response
from fastapi.responses import StreamingResponse
import io

app = FastAPI()

@app.get("/test-export")
def test_export():
    """Simple test endpoint for export."""
    content = "# Test Export\n\nThis is a test markdown file.\n\n## Section 1\n\nSome content here."
    
    # Method 1: Using StreamingResponse with BytesIO
    return StreamingResponse(
        io.BytesIO(content.encode('utf-8')),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=test.md"}
    )

@app.get("/test-export2")
def test_export2():
    """Alternative test using Response."""
    content = "# Test Export\n\nThis is a test markdown file.\n\n## Section 1\n\nSome content here."
    
    return Response(
        content=content.encode('utf-8'),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=test.md"}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)