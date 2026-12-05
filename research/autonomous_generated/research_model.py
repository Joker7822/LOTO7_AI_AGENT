# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: b123fdd73c3b555048f0c6ee34c69fb481da9aefc710e4d4f7507048a28c7b90
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '8c2c99788ce6422b655d'
SOURCE_STATE_SHA256 = '8403cb19c31795c7bac574c1ad47f97c3e765aca560c2d51e4e30ebabc9c7ce3'
DRAW_HISTORY_SHA256 = 'b123fdd73c3b555048f0c6ee34c69fb481da9aefc710e4d4f7507048a28c7b90'
CONFIG = {"blend":0.25,"prior":100,"window":30}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
