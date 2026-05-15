"""Start the Data Service. Run: python run_data.py"""
import shared._path_setup  # must be first — fixes all import paths on Windows
import uvicorn

if __name__ == "__main__":
    print("Starting Data Service on http://localhost:8000")
    print("Swagger UI -> http://localhost:8000/docs")
    uvicorn.run("data_service.main:app", host="0.0.0.0", port=8000, reload=True)
