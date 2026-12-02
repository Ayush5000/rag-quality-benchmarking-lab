from src.ui.components import render_placeholder

render_placeholder(
    title='Documents', icon='📄', phase=2,
    description='PDF/TXT upload, text extraction, chunking, local embeddings aur ChromaDB indexing.',
    planned_features=[
        'PDF and TXT upload',
        'Text extraction and chunking',
        'Local embeddings (Sentence Transformers)',
        'ChromaDB vector storage',
    ],
)
