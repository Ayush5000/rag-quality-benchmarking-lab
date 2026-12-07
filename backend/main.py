
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.services.document_processor import extract_text
from app.services.chunking import split_into_chunks

app = FastAPI(
    title="RAG Quality & Benchmarking Lab",
    description="An AI evaluation and benchmarking platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {
        "message": "RAG Quality & Benchmarking Lab API is running!",
        "status": "success"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/documents/extract")
async def upload_document(file: UploadFile = File(...)):

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is missing."
        )

    content = await file.read()

    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail="File size must be under 10 MB."
        )

    try:
        extracted_text = extract_text(content, file.filename)
        
        chunks = split_into_chunks(
            extracted_text,
            chunk_size=100,
            overlap=15
        )
        

        return {
            "filename": file.filename,
            "status": "success",
            "characters_extracted": len(extracted_text),
            "extracted_text": extracted_text,
            "total_chunks": len(chunks),
            "chunks": chunks
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    finally:
        await file.close()
