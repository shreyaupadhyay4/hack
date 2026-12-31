"""Runs the trained model in plain Python, so scikit-learn isn't needed."""
import json, math, re
from collections import Counter

class LiteModel:
    def __init__(self, path="model.json"):
        m = json.load(open(path, encoding="utf-8"))
        self.weights = m["weights"]  # ngram -> [idf, coefficient]
        self.bias = m["bias"]

    def _score(self, text):
        grams = Counter()
        for word in re.sub(r"\s\s+", " ", text.lower()).split():
            word = f" {word} "
            for n in (3, 4, 5):
                grams[word[:n]] += 1
                i = 0
                while i + n < len(word):
                    i += 1
                    grams[word[i:i + n]] += 1
                if i == 0:
                    break
        dot = norm = 0.0
        for g, count in grams.items():
            if g in self.weights:
                idf, coef = self.weights[g]
                value = count * idf
                dot += value * coef
                norm += value * value
        z = self.bias + (dot / math.sqrt(norm) if norm else 0.0)
        return 1 / (1 + math.exp(-z))

    def predict_proba(self, texts):
        return [[1 - p, p] for p in map(self._score, texts)]