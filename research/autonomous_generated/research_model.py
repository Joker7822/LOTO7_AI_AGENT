# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: e0bfa1d441d4cdb9b167469ace9688cdd5f93cce434af38e7abe2f704b84152a
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '7d86d74c2c92f05c4471'
SOURCE_STATE_SHA256 = 'b3b49eed0054c97cfe060c1f15be01e168d004cf5d4b5c6ac12d459efc839522'
DRAW_HISTORY_SHA256 = 'e0bfa1d441d4cdb9b167469ace9688cdd5f93cce434af38e7abe2f704b84152a'
CONFIG = {"blend":0.6,"prior":360,"window":105}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
