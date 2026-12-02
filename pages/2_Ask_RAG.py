from src.ui.components import render_placeholder

render_placeholder(
    title='Ask RAG', icon='💬', phase=3,
    description='Documents se sawaal poochho aur sources ke saath jawaab pao.',
    planned_features=[
        'Top-K retrieval',
        'LLM-based answering',
        'Source citations',
        'Unanswerable question handling',
        'Response caching',
    ],
)
