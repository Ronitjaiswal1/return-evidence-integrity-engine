"""
Phase 2G red-team test suite.

These tests exercise the adversarial scenarios named in the Phase 2G task
brief that were NOT already covered by the per-phase unit/API test suites
(see tests/unit/, tests/api/, tests/aggregation/, tests/economics/). Where a
scenario reveals a genuine, already-documented limitation (see
RISK_REGISTER.md), the test DOCUMENTS the observed behavior -- it does not
attempt to "fix" the limitation by adding new detection capability, per this
phase's explicit "do not add new major ML capabilities" instruction.
"""
