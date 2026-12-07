
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.services.retrieval import retrieve_chunks
document_store = {}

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
        for chunk in chunks:
            chunk["filename"] = file.filename

        document_store[file.filename] = chunks
        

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


    
@app.get("/documents")
def list_documents():
    return {
        "total_documents": len(document_store),
        "documents": [
            {
                "filename": filename,
                "total_chunks": len(chunks)
            }
            for filename, chunks in document_store.items()
        ]
    }


@app.post("/retrieve")
def retrieve_document_chunks(
    query: str,
    filename: str = None,
    top_k: int = 3
):
    if not query.strip():
        raise HTTPException(
            status_code=400,
            detail="Query cannot be empty."
        )

    if top_k < 1 or top_k > 10:
        raise HTTPException(
            status_code=400,
            detail="top_k must be between 1 and 10."
        )

    if filename:
        if filename not in document_store:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )
        chunks = document_store[filename]
    else:
        chunks = [
            chunk
            for document_chunks in document_store.values()
            for chunk in document_chunks
        ]

    results = retrieve_chunks(
        query=query,
        chunks=chunks,
        top_k=top_k
    )

    return {
        "query": query,
        "total_results": len(results),
        "results": results
    }

