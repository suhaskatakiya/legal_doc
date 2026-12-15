
from fastapi import FastAPI

app = FastAPI(
    title="AI Legal Document Analyzer",
    description="AI-powered legal document analysis system",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "Welcome to AI Legal Document Analyzer!",
        "status": "success"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "AI Legal Document Analyzer"
    }
