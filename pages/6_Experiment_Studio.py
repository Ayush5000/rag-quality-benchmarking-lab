from src.ui.components import render_placeholder

render_placeholder(
    title='Experiment Studio', icon='⚗️', phase=7,
    description='Alag-alag RAG configurations ko same dataset par compare karo.',
    planned_features=[
        'Chunk size comparison',
        'Top-K comparison',
        'Prompt comparison',
        'Side-by-side results',
    ],
)
