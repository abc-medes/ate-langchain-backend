import os
import uvicorn
from fastapi import FastAPI, Request
from ai_backend.routers import chat
from ai_backend.routers import vector
from ai_backend.routers import body_state_socket

app = FastAPI(title="AI Backend API")

@app.middleware("http")
async def add_charset_middleware(request: Request, call_next):
    response = await call_next(request)
    
    # Add charset=utf-8 to text responses if not already present
    if "text/" in response.headers.get("content-type", ""):
        if "charset=utf-8" not in response.headers.get("content-type", ""):
            current_type = response.headers.get("content-type", "")
            response.headers["content-type"] = f"{current_type}; charset=utf-8"
    
    return response


# Register routers
app.include_router(chat.router, prefix="/api")
app.include_router(body_state_socket.router, prefix="")
app.include_router(vector.router, prefix="/api/vector")


@app.get("/")
def health_check():
    return {"status": "ok", "message": "AI Backend is running"}


def start():
    """Entry point for Poetry script to launch the Uvicorn server."""
    # Use environment variable for port (Railway provides this)
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("ai_backend.main:app", host="0.0.0.0", port=port, reload=False)

# For production deployment
if __name__ == "__main__":
    start()
