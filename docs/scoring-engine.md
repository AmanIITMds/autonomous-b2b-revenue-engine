# Scoring Engine & ML Pipeline

## Heuristic Lead Score (0–100)
Default weights: `icp_fit: 30`, `buying_intent: 30`, `company_growth: 15`, `technology: 15`, `engagement: 10`.
- **80–100:** High Priority
- **60–79:** Medium Priority
- **40–59:** Low Priority
- **0–39:** Disqualified / Nurture

Every `LeadScore` stores a JSON `breakdown` detailing exact points earned per factor.

## Optional ML Conversion Propensity (`scikit-learn`)
- Splits labeled `won`/`lost` data into 75% train / 25% stratified test.
- Compares a **LogisticRegression** baseline against **GradientBoostingClassifier**.
- Reports **ROC-AUC, Precision, Recall, F1, and Brier Score**.
- Real training requires at least 30 labeled records and four outcomes in each class. Synthetic fallback is limited to demo mode through the API. Stored artifacts contain numeric trees in JSON.
- The random split is exploratory. Current engagement and company attributes may include information from after a conversion. Use point-in-time features and an out-of-time holdout before relying on these predictions. Scores are uncalibrated.
