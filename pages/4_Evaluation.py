from src.ui.components import render_placeholder

render_placeholder(
    title='Evaluation Engine', icon='🧪', phase=5,
    description='Dataset ko RAG app par automatically chalao aur metrics measure karo.',
    planned_features=[
        'Precision@K, Recall@K, MRR',
        'Answer correctness',
        'Context relevance',
        'Faithfulness / groundedness',
        'Citation accuracy',
        'Pass / fail tracking',
        'Measured vs AI-judge estimates (alag-alag)',
    ],
)
