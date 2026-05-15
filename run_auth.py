"""Start the Auth Service. Run: python run_auth.py"""
import shared._path_setup  # must be first — fixes all import paths on Windows
import uvicorn

if __name__ == "__main__":
    print("Starting Auth Service on http://localhost:8001")
    print("Swagger UI -> http://localhost:8001/docs")
    uvicorn.run("auth_service.main:app", host="0.0.0.0", port=8001, reload=True)
