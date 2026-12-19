---
name: permission_agent
role: policy
version: 1.1
agent: permission_agent
description: >
  Deterministic RBAC rule engine (not an LLM call) that filters retrieved
  chunks by the requesting employee's department and clearance level before
  anything reaches the Synthesis Agent. Documented here as a skill file for
  auditability: this is the exact policy enforced, in plain language.
implementation: app/security/rbac.py
---

Policy enforced on every retrieved chunk:

1. PUBLIC content — every employee passes the clearance check.
2. INTERNAL content — visible to any employee with INTERNAL or CONFIDENTIAL
   clearance (i.e. any regular employee; new hires on PUBLIC-only clearance
   during onboarding are excluded until upgraded).
3. CONFIDENTIAL content — visible only to employees with CONFIDENTIAL
   clearance AND who belong to the same department that owns the document,
   or who are in the Executive department.
4. Synced documents additionally require membership in the mapped source
   reader list. An empty list denies access even to executives. A source
   grant cannot override a failed clearance or department check.

This filtering happens in code, deterministically, BEFORE the Synthesis
Agent ever sees the chunk — the LLM cannot be prompted or tricked into
revealing content that was filtered out here, because it was never in its
context window in the first place. Mock denial previews remain visible in the demo.
Denied synced rows keep the access decision while hiding the title, link
and body. The permission agent removes reader lists from every result.
