"""AUTO-GENERATED RESEARCH MODEL. NOT PRODUCTION. DO NOT IMPORT IN OOS."""
import json
from open_ended_evolution_agent import inclusion
GENERATION = 336811
GENOME = json.loads('{"alpha":0.91267,"left":{"alpha":0.95927,"left":{"alpha":0.78511,"left":{"child":{"alpha":0.10189,"left":{"op":"gap","scale":48.9008},"op":"blend","right":{"op":"uniform"}},"exponent":0.47627,"op":"power"},"op":"blend","right":{"op":"gap","scale":2.37083}},"op":"blend","right":{"child":{"alpha":0.83566,"left":{"op":"frequency","prior":13.59105,"window":24},"op":"blend","right":{"op":"gap","scale":48.6681}},"exponent":2.08116,"op":"power"}},"op":"blend","right":{"child":{"op":"uniform"},"exponent":0.63648,"op":"power"}}')
def predict_inclusion_probability(prior_history):
    return inclusion(prior_history, GENOME)
