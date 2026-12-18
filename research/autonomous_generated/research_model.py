# GENERATED RESEARCH MODEL — NOT AN AUTHORIZED PRODUCTION CHAMPION
# autonomous-research-source-rewrite-v1; input draw sha256: 32f6e1595f52a5abc316631f82262cb44b9aaf52c022e71bf708de3f78fe6576
from __future__ import annotations
from autonomous_evolution_lab import prior_probabilities
CANDIDATE_ID = '678fd4e8e34e0e977c38'
SOURCE_STATE_SHA256 = 'bd2ed05b34fd87bd057fd91d04904ba93264d1241dc3cd680eaba00e8c321890'
DRAW_HISTORY_SHA256 = '32f6e1595f52a5abc316631f82262cb44b9aaf52c022e71bf708de3f78fe6576'
CONFIG = {"blend":0.25,"prior":100,"window":30}
def probability_vector(prior_history):
    # Uses history strictly BEFORE the target draw.
    return prior_probabilities(prior_history, CONFIG)
