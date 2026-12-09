# Scoring Engine & ML Pipeline

## Heuristic Lead Score (0–100)
Default weights: `icp_fit: 30`, `buying_intent: 30`, `company_growth: 15`, `technology: 15`, `engagement: 10`.
- **80–100:** High Priority
- **60–79:** Medium Priority
- **40–59:** Low Priority
- **0–39:** Disqualified / Nurture

Every `LeadScore` stores a JSON `breakdown` detailing exact points earned per factor.

## Optional ML Conversion Propensity (`scikit-learn`)
- Splits labeled `won`/`lost` data into 75% train / 25% stratified test (prevents data leakage).
- Compares a **LogisticRegression** baseline against **GradientBoostingClassifier**.
- Reports **ROC-AUC, Precision, Recall, F1, and Brier Score**.
- When fewer than 30 real historical outcomes exist, training uses an explicitly labelled **SIMULATED** dataset and marks `is_calibrated=False` so simulated propensity is never misrepresented as a calibrated conversion probability.
