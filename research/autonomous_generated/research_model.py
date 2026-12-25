# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: e0bfa1d441d4cdb9b167469ace9688cdd5f93cce434af38e7abe2f704b84152a
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '7d86d74c2c92f05c4471'
SOURCE_STATE_SHA256 = '193259777af543bd437d1d89a151bf3f6c2140a8e1cda01a8c7a63b5b8a3278a'
DRAW_HISTORY_SHA256 = 'e0bfa1d441d4cdb9b167469ace9688cdd5f93cce434af38e7abe2f704b84152a'
CONFIG = {"blend":0.6,"prior":360,"window":105}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
