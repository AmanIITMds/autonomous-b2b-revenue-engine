# AI Research & Evidence Validation

1. In production attach permitted source text with a public HTTPS reference using Prospect Intelligence. The application stores the submitted text without fetching the URL. The sandbox uses a synthetic corpus.
2. **Structured Extraction:** `google-genai` (`gemini-2.5-flash`) outputs a Pydantic-validated `ResearchOutput` JSON structure.
3. **Anti-Hallucination Gate:** `_validate_against_docs()` verifies that every signal's `evidence_url` matches a stored `SourceDocument` and that `evidence_excerpt` appears verbatim in that document. Unverified claims are rejected and logged in `account_research.rejected_claims`.
