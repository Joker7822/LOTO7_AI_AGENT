# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: b123fdd73c3b555048f0c6ee34c69fb481da9aefc710e4d4f7507048a28c7b90
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '8c2c99788ce6422b655d'
SOURCE_STATE_SHA256 = 'f8376d24f0c1d4589c077477842dad83b12a4ab5ddeed55b0f793dc4a3d2a3fe'
DRAW_HISTORY_SHA256 = 'b123fdd73c3b555048f0c6ee34c69fb481da9aefc710e4d4f7507048a28c7b90'
CONFIG = {"blend":0.25,"prior":100,"window":30}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
