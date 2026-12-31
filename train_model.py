import pandas as pd
import joblib
from sklearn.pipeline import make_pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

# Load seed data
seed_scam = pd.read_csv('data/seed_scam.csv')
seed_safe = pd.read_csv('data/seed_safe.csv')

# Add label column
seed_scam['label'] = 1
seed_safe['label'] = 0

# Combine datasets
data = pd.concat([seed_scam, seed_safe], ignore_index=True)

# Define pipeline
model = make_pipeline(
    TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5)),
    LogisticRegression(class_weight='balanced', max_iter=2000)
)

# Train
model.fit(data['message'], data['label'])

# Save model
joblib.dump(model, 'model.joblib')
print('Model saved to model.joblib')