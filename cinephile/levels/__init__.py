"""Registre des niveaux : numéro du niveau -> fonction answer(question)."""
from cinephile.levels import level0, level1

LEVELS = {
    0: level0.answer,
    1: level1.answer,
}

# Niveaux capables d'agir sur la liste « à voir » (évalués sur les tâches)
TASK_LEVELS = set()
