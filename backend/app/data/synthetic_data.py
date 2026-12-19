"""
Synthetic enterprise knowledge base used to power this demo end-to-end
without requiring a real Notion/SharePoint/Slack connection.

Each document carries RBAC metadata (department + sensitivity) so the
Permission Agent has real data to filter — this is the core "secure,
permission-aware search" value proposition, not just a retrieval demo.
"""
from __future__ import annotations

from app.models.schemas import Sensitivity

DOCUMENTS: list[dict] = [
    # --- Engineering / Wiki ---
    {
        "id": "wiki-001", "source": "wiki", "title": "Production Deployment Runbook",
        "department": "Engineering", "sensitivity": Sensitivity.INTERNAL,
        "author": "platform-team", "updated_at": "2026-05-12",
        "url": "https://wiki.internal/eng/deploy-runbook",
        "content": (
            "All production deployments go through the CI/CD pipeline on GitHub Actions. "
            "Merges to main auto-deploy to staging; production deploys require a manual "
            "approval from an on-call engineer and must happen inside the 9am-4pm deploy "
            "window on weekdays. Rollbacks are done via `kubectl rollout undo` and should "
            "be completed within 10 minutes of detecting an incident. Every deploy posts "
            "a summary to #eng-deploys on Slack."
        ),
    },
    {
        "id": "wiki-002", "source": "wiki", "title": "On-call Rotation and Escalation Policy",
        "department": "Engineering", "sensitivity": Sensitivity.INTERNAL,
        "author": "sre-team", "updated_at": "2026-04-02",
        "url": "https://wiki.internal/eng/oncall-policy",
        "content": (
            "On-call rotates weekly across the SRE team, Monday 10am to the following "
            "Monday 10am. Primary on-call must acknowledge PagerDuty alerts within 5 "
            "minutes; if unacknowledged, it escalates to secondary on-call after 10 "
            "minutes and to the engineering manager after 20 minutes. Severity 1 "
            "incidents require a written postmortem within 3 business days."
        ),
    },
    {
        "id": "wiki-003", "source": "wiki", "title": "API Rate Limiting Standards",
        "department": "Engineering", "sensitivity": Sensitivity.PUBLIC,
        "author": "platform-team", "updated_at": "2026-03-18",
        "url": "https://wiki.internal/eng/rate-limits",
        "content": (
            "All public-facing APIs must implement token-bucket rate limiting: 100 "
            "requests/minute for free tier, 1000/minute for paid tier. Rate limit "
            "headers (X-RateLimit-Remaining, X-RateLimit-Reset) are required on every "
            "response. Internal service-to-service calls are exempt but must use mTLS."
        ),
    },
    {
        "id": "wiki-004", "source": "wiki", "title": "Database Migration Checklist",
        "department": "Engineering", "sensitivity": Sensitivity.INTERNAL,
        "author": "platform-team", "updated_at": "2026-06-01",
        "url": "https://wiki.internal/eng/db-migrations",
        "content": (
            "Every schema migration needs a backward-compatible rollout: add new columns "
            "as nullable first, backfill in a background job, then add constraints in a "
            "follow-up migration. Never run migrations directly against production; use "
            "the migration-runner service which takes an automatic snapshot first."
        ),
    },
    {
        "id": "wiki-005", "source": "wiki", "title": "Infrastructure Secrets Management",
        "department": "Engineering", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "security-team", "updated_at": "2026-02-14",
        "url": "https://wiki.internal/eng/secrets-mgmt",
        "content": (
            "All production secrets are stored in HashiCorp Vault, never in environment "
            "files or source control. Access requires a signed request through the "
            "internal access-request tool and is logged for audit. Root Vault tokens "
            "are held by exactly two people and rotated quarterly."
        ),
    },

    # --- HR / Notion ---
    {
        "id": "notion-001", "source": "notion", "title": "Paid Time Off (PTO) Policy",
        "department": "HR", "sensitivity": Sensitivity.PUBLIC,
        "author": "hr-team", "updated_at": "2026-01-10",
        "url": "https://notion.internal/hr/pto-policy",
        "content": (
            "Full-time employees accrue 20 days of PTO per year, front-loaded at the "
            "start of employment for the first year and accrued monthly thereafter. "
            "Up to 5 unused days can roll over into the next year. PTO requests should "
            "be submitted through Workday at least 2 weeks in advance where possible."
        ),
    },
    {
        "id": "notion-002", "source": "notion", "title": "New Hire Onboarding Checklist",
        "department": "HR", "sensitivity": Sensitivity.PUBLIC,
        "author": "hr-team", "updated_at": "2026-05-20",
        "url": "https://notion.internal/hr/onboarding-checklist",
        "content": (
            "Day 1: laptop setup, badge photo, benefits enrollment in Workday. Week 1: "
            "meet your onboarding buddy, complete security awareness training, get added "
            "to team Slack channels. 30/60/90: manager check-ins are scheduled "
            "automatically at each milestone. IT equipment requests go through the "
            "#it-helpdesk Slack channel."
        ),
    },
    {
        "id": "notion-003", "source": "notion", "title": "Performance Review Cycle",
        "department": "HR", "sensitivity": Sensitivity.INTERNAL,
        "author": "hr-team", "updated_at": "2026-06-15",
        "url": "https://notion.internal/hr/performance-reviews",
        "content": (
            "Performance reviews run twice yearly, in June and December. Employees "
            "complete a self-assessment, managers write an evaluation, and peer "
            "feedback is collected via 360 review from 3-5 nominated colleagues. "
            "Ratings feed into the compensation review that follows within 4 weeks."
        ),
    },
    {
        "id": "notion-004", "source": "notion", "title": "Compensation Bands and Equity Grants",
        "department": "HR", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "hr-leadership", "updated_at": "2026-03-01",
        "url": "https://notion.internal/hr/comp-bands",
        "content": (
            "Compensation bands are set by level and location tier, reviewed annually "
            "against market data from Radford surveys. Equity grants for new hires are "
            "approved by the compensation committee and vest over 4 years with a 1-year "
            "cliff. This document is restricted to HR leadership and People Partners."
        ),
    },
    {
        "id": "notion-005", "source": "notion", "title": "Remote Work and Hybrid Policy",
        "department": "HR", "sensitivity": Sensitivity.PUBLIC,
        "author": "hr-team", "updated_at": "2026-04-22",
        "url": "https://notion.internal/hr/remote-work-policy",
        "content": (
            "Employees on hybrid teams are expected in the office Tuesday-Thursday. "
            "Fully remote roles are approved case-by-case by the department VP. Home "
            "office stipend is $500/year, reimbursed through Expensify with receipts."
        ),
    },

    # --- Sales / Slack ---
    {
        "id": "slack-001", "source": "slack", "title": "#sales-enablement: Objection Handling Cheatsheet",
        "department": "Sales", "sensitivity": Sensitivity.INTERNAL,
        "author": "sales-ops", "updated_at": "2026-05-30",
        "url": "https://company.slack.com/archives/sales-enablement/p1",
        "content": (
            "Pinned message: when a prospect says 'too expensive', pivot to ROI framing "
            "— ask what the cost of the current manual process is per month. For "
            "'we're happy with our current vendor', ask about their renewal date and "
            "offer a side-by-side bake-off before that date. Full playbook linked in "
            "the channel bookmarks."
        ),
    },
    {
        "id": "slack-002", "source": "slack", "title": "#sales-deals: Q2 Pipeline Review Notes",
        "department": "Sales", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "vp-sales", "updated_at": "2026-06-10",
        "url": "https://company.slack.com/archives/sales-deals/p2",
        "content": (
            "Q2 pipeline stands at $4.2M, tracking 85% to quota. Top at-risk deal is "
            "Acme Corp ($380K, stuck in legal review for 3 weeks) — VP Sales is "
            "personally engaging their procurement lead this week. Discounting above "
            "15% now requires VP approval per the updated deal desk policy."
        ),
    },
    {
        "id": "slack-003", "source": "slack", "title": "#sales-tools: CRM Field Update Reminder",
        "department": "Sales", "sensitivity": Sensitivity.INTERNAL,
        "author": "sales-ops", "updated_at": "2026-06-20",
        "url": "https://company.slack.com/archives/sales-tools/p3",
        "content": (
            "Reminder: update the 'Next Step' and 'Close Date' fields in Salesforce "
            "after every customer call — pipeline reporting to the board pulls directly "
            "from these fields every Friday at 5pm. Stale opportunities (no update in "
            "21 days) get auto-flagged to the deal's manager."
        ),
    },
    {
        "id": "slack-004", "source": "slack", "title": "#sales-enablement: New Pricing Page Live",
        "department": "Sales", "sensitivity": Sensitivity.PUBLIC,
        "author": "product-marketing", "updated_at": "2026-06-25",
        "url": "https://company.slack.com/archives/sales-enablement/p4",
        "content": (
            "New pricing page is live: Starter $49/mo (up to 5 seats), Growth $199/mo "
            "(up to 25 seats, includes SSO), Enterprise custom pricing (unlimited seats, "
            "dedicated CSM, custom SLAs). Existing customers are grandfathered on old "
            "pricing until their next renewal."
        ),
    },

    # --- Finance / SharePoint PDF ---
    {
        "id": "pdf-001", "source": "sharepoint_pdf", "title": "Expense Reimbursement Policy.pdf",
        "department": "Finance", "sensitivity": Sensitivity.PUBLIC,
        "author": "finance-team", "updated_at": "2026-02-01",
        "url": "https://sharepoint.internal/finance/expense-policy.pdf",
        "content": (
            "Business expenses under $75 do not require a receipt; anything above does. "
            "Travel must be booked through the corporate Concur account where possible. "
            "Meals while traveling are capped at $75/day. Reimbursement requests "
            "submitted more than 90 days after the expense date will not be honored."
        ),
    },
    {
        "id": "pdf-002", "source": "sharepoint_pdf", "title": "Vendor Payment Terms Standard.pdf",
        "department": "Finance", "sensitivity": Sensitivity.INTERNAL,
        "author": "procurement-team", "updated_at": "2026-03-15",
        "url": "https://sharepoint.internal/finance/vendor-terms.pdf",
        "content": (
            "Standard vendor payment terms are Net 30 from invoice receipt. Vendors "
            "requesting Net 15 or faster require VP Finance sign-off. All new vendor "
            "contracts above $50K annual spend require a legal review and a security "
            "questionnaire before the first payment is issued."
        ),
    },
    {
        "id": "pdf-003", "source": "sharepoint_pdf", "title": "Q1 Board Financial Summary.pdf",
        "department": "Finance", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "cfo-office", "updated_at": "2026-04-05",
        "url": "https://sharepoint.internal/finance/q1-board-summary.pdf",
        "content": (
            "Q1 revenue was $12.4M, up 18% YoY, against a plan of $11.9M. Gross margin "
            "held at 74%. Cash runway is 22 months at current burn. This document is "
            "restricted to the board, executive team, and Finance leadership only."
        ),
    },
    {
        "id": "pdf-004", "source": "sharepoint_pdf", "title": "Purchase Order Approval Thresholds.pdf",
        "department": "Finance", "sensitivity": Sensitivity.INTERNAL,
        "author": "finance-team", "updated_at": "2026-01-25",
        "url": "https://sharepoint.internal/finance/po-thresholds.pdf",
        "content": (
            "Purchase orders under $5,000 need manager approval only. $5,000-$25,000 "
            "requires department VP approval. Above $25,000 requires CFO approval and "
            "a competing quote from at least one alternate vendor."
        ),
    },

    # --- IT / Security / Wiki ---
    {
        "id": "wiki-006", "source": "wiki", "title": "VPN and Remote Access Setup",
        "department": "IT", "sensitivity": Sensitivity.PUBLIC,
        "author": "it-helpdesk", "updated_at": "2026-05-05",
        "url": "https://wiki.internal/it/vpn-setup",
        "content": (
            "Install the GlobalProtect client from the software portal and connect "
            "using your SSO credentials plus a Duo push for MFA. VPN is required for "
            "access to internal tools when off the corporate network. Split tunneling "
            "is disabled by policy — all traffic routes through the corporate gateway."
        ),
    },
    {
        "id": "wiki-007", "source": "wiki", "title": "Incident Response Plan Summary",
        "department": "IT", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "security-team", "updated_at": "2026-03-28",
        "url": "https://wiki.internal/it/incident-response",
        "content": (
            "Suspected security incidents must be reported immediately to "
            "security@company.internal and #security-incidents. The security team "
            "triages within 15 minutes for P1s. Do not attempt to investigate or "
            "remediate a suspected breach yourself — preserve evidence and escalate."
        ),
    },
    {
        "id": "notion-006", "source": "notion", "title": "Password and MFA Requirements",
        "department": "IT", "sensitivity": Sensitivity.PUBLIC,
        "author": "security-team", "updated_at": "2026-02-20",
        "url": "https://notion.internal/it/password-policy",
        "content": (
            "Minimum 14-character passwords, enforced via SSO provider. MFA (Duo) is "
            "mandatory for all corporate accounts including email, VPN, and internal "
            "tools. Password managers (1Password, company-provided) are required for "
            "any service credentials that can't use SSO."
        ),
    },

    # --- Product / Wiki ---
    {
        "id": "wiki-008", "source": "wiki", "title": "Feature Flag Rollout Process",
        "department": "Product", "sensitivity": Sensitivity.INTERNAL,
        "author": "product-team", "updated_at": "2026-06-08",
        "url": "https://wiki.internal/product/feature-flags",
        "content": (
            "New features ship behind a LaunchDarkly flag, starting at 1% of traffic "
            "for 48 hours, then 10%, 50%, 100% assuming error rates and key metrics "
            "stay within guardrails. Any flag at 100% for over 30 days should be "
            "cleaned up and the flag removed from code."
        ),
    },
    {
        "id": "notion-007", "source": "notion", "title": "Customer Feedback Triage Process",
        "department": "Product", "sensitivity": Sensitivity.INTERNAL,
        "author": "product-team", "updated_at": "2026-05-18",
        "url": "https://notion.internal/product/feedback-triage",
        "content": (
            "Customer feedback from support tickets, sales calls, and NPS surveys "
            "flows into the #product-feedback Slack channel and a weekly triage "
            "review. Feedback is tagged by theme and severity; anything affecting "
            "more than 5% of active accounts gets escalated to the roadmap review."
        ),
    },
    {
        "id": "slack-005", "source": "slack", "title": "#product-launches: Upcoming Roadmap Preview",
        "department": "Product", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "vp-product", "updated_at": "2026-06-27",
        "url": "https://company.slack.com/archives/product-launches/p5",
        "content": (
            "Next quarter's roadmap priorities: SSO for Growth tier (targeting August), "
            "bulk export API (targeting September), and the new analytics dashboard "
            "(targeting October, pending design review). Do not share externally before "
            "the public roadmap update — this is embargoed until the board meeting."
        ),
    },

    # --- Legal / SharePoint PDF ---
    {
        "id": "pdf-005", "source": "sharepoint_pdf", "title": "Data Processing Agreement Template.pdf",
        "department": "Legal", "sensitivity": Sensitivity.CONFIDENTIAL,
        "author": "legal-team", "updated_at": "2026-01-30",
        "url": "https://sharepoint.internal/legal/dpa-template.pdf",
        "content": (
            "The standard DPA template covers GDPR and CCPA obligations, sub-processor "
            "disclosure requirements, and a 72-hour breach notification clause. Any "
            "deviation from the template requires legal counsel review before signature "
            "— sales cannot redline this document independently."
        ),
    },
    {
        "id": "notion-008", "source": "notion", "title": "Trademark and Brand Usage Guidelines",
        "department": "Legal", "sensitivity": Sensitivity.PUBLIC,
        "author": "legal-team", "updated_at": "2026-04-12",
        "url": "https://notion.internal/legal/brand-guidelines",
        "content": (
            "The company logo must always include the registered trademark symbol on "
            "first use in external materials. Co-marketing with partners requires "
            "legal approval of any joint press release or case study before publication."
        ),
    },
]


def get_synthetic_users() -> list[dict]:
    return [
        {
            "user_id": "u-eng-ic", "display_name": "Ser Duncan the Tall", "department": "Engineering",
            "role": "Senior Software Engineer", "clearance": Sensitivity.INTERNAL,
        },
        {
            "user_id": "u-hr-lead", "display_name": "Tyrion Lannister", "department": "HR",
            "role": "VP People", "clearance": Sensitivity.CONFIDENTIAL,
        },
        {
            "user_id": "u-sales-rep", "display_name": "Ned Stark", "department": "Sales",
            "role": "Account Executive", "clearance": Sensitivity.INTERNAL,
        },
        {
            "user_id": "u-new-hire", "display_name": "Oscar Tully", "department": "Marketing",
            "role": "New Hire", "clearance": Sensitivity.PUBLIC,
        },
        {
            "user_id": "u-exec", "display_name": "Daenerys Targaryen", "department": "Executive",
            "role": "CFO", "clearance": Sensitivity.CONFIDENTIAL,
        },
    ]


def find_synthetic_user(user_id: str) -> dict | None:
    return next((user for user in get_synthetic_users() if user["user_id"] == user_id), None)
