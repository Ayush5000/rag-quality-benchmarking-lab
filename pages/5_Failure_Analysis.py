from src.ui.components import render_placeholder

render_placeholder(
    title='Failure Analysis', icon='🔍', phase=6,
    description='Samjho ki test cases kyun fail hue.',
    planned_features=[
        'Retrieval failures',
        'Unsupported / incorrect answers',
        'Missing or wrong citations',
        'Question vs expected vs generated vs sources view',
        'Plain-language failure explanations',
    ],
)
