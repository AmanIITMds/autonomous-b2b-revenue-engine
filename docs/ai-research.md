# AI Research & Evidence Validation

1. **Source Acquisition:** Permitted public pages (`/`, `/about`, `/careers`, `/news`, `/press`, `/blog`) are fetched while respecting `robots.txt` and never touching restricted platforms (`linkedin.com`, etc.). Demo `.example` companies read from the stored demo corpus.
2. **Structured Extraction:** `google-genai` (`gemini-2.5-flash`) outputs a Pydantic-validated `ResearchOutput` JSON structure.
3. **Anti-Hallucination Gate:** `_validate_against_docs()` verifies that every signal's `evidence_url` matches a stored `SourceDocument` and that `evidence_excerpt` appears verbatim in that document. Unverified claims are rejected and logged in `account_research.rejected_claims`.
