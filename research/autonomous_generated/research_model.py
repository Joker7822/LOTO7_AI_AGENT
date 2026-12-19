# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: 32f6e1595f52a5abc316631f82262cb44b9aaf52c022e71bf708de3f78fe6576
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '678fd4e8e34e0e977c38'
SOURCE_STATE_SHA256 = '1bac5c26ef5905924f5aefed48b06bfcf08341a3a342cd399278c93a3a108b6b'
DRAW_HISTORY_SHA256 = '32f6e1595f52a5abc316631f82262cb44b9aaf52c022e71bf708de3f78fe6576'
CONFIG = {"blend":0.25,"prior":100,"window":30}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
