-- Sample records for LedgerDesk across all 7 tables.
-- Demo passwords (salted pbkdf2:sha256):
--   Admin:    AdminPass!2026
--   Agents:   AgentPass!2026
--   Customers: CustomerPass!2026

BEGIN;

TRUNCATE TABLE
    resolutions,
    ticket_details,
    tickets,
    categories,
    agents,
    priorities,
    users
RESTART IDENTITY CASCADE;

INSERT INTO users (full_name, email, password_hash, role) VALUES
    ('Aditya Kumar', 'admin@ledgerdesk.example',
     'pbkdf2:sha256:260000$pxJnryKuyy26GqIz$1079e40e83aca01261542e157441bebcc09509d74fecab32fda405042fba7730', 'admin'),
    ('Priya Sharma', 'priya.sharma@ledgerdesk.example',
     'pbkdf2:sha256:260000$loZVYc10yCbmHWbB$b1824fc3a0e3269ec8daa22c73b85aa090ef626bc7fe5e2c802b1c080fc16607', 'agent'),
    ('Arjun Verma', 'arjun.verma@ledgerdesk.example',
     'pbkdf2:sha256:260000$R5OQ5AOrG5isYziG$acdc9e0d98fc9a8a8a3f0e4fcb221924d0516b124a6216486a7f3d0c0b964288', 'agent'),
    ('Elena Rostova', 'elena.rostova@ledgerdesk.example',
     'pbkdf2:sha256:260000$vDnR1sEML1QWeEwY$53a1aa24d7f7f34df04b1513a54056e585655f4cb3f824e3c2478ac8b422b1cf', 'agent'),
    ('Daniel Okafor', 'daniel.okafor@ledgerdesk.example',
     'pbkdf2:sha256:260000$3gwcTDLQtJ0uToBL$5fc45d0a83a272eb7e2669831100b622684b4c1bbcef3b7c575441c81c67ca5c', 'agent'),
    ('Aarav Mehta', 'aarav.mehta@example.com',
     'pbkdf2:sha256:260000$QZF3RtXL3bHggnQ6$08d84b2ac86bf9a07d98e6181da4b15897c5122f15ebe1bc5acc82ac3b754e10', 'customer'),
    ('Claire Bennett', 'claire.bennett@example.com',
     'pbkdf2:sha256:260000$Kg6Dnkn35NxIrrJL$9062d0279591284d8571d1355f8e68b3f320ac162b0f750b4e99d65117b2b035', 'customer'),
    ('Rohan Kapoor', 'rohan.kapoor@example.com',
     'pbkdf2:sha256:260000$3lKnrNLc9rv8Mn8J$8b04d99f275252460629ec927b665fb853db172351109d5011564cc2c623c804', 'customer'),
    ('Sofia Alvarez', 'sofia.alvarez@example.com',
     'pbkdf2:sha256:260000$MXfiyPY4JVbVpSVm$b1c10d666c0e0761815f3226dccf142890482e5bc12ad3271a9bad99b3c142e6', 'customer'),
    ('Kenji Takahashi', 'kenji.takahashi@example.com',
     'pbkdf2:sha256:260000$Bpsg4XRfeTM7ZBPZ$560b787f666dea0cc0408a316e6915432692173d1d6d7bed80095889f0df72f4', 'customer'),
    ('Nadia Hassan', 'nadia.hassan@example.com',
     'pbkdf2:sha256:260000$WCH9wDfkUgcmiyQI$1f4adfca499cd709dc9d098ec1478050d1543f2425fbe45c18e71b18813667ea', 'customer'),
    ('Lucas Meyer', 'lucas.meyer@example.com',
     'pbkdf2:sha256:260000$utuRdgfpHHl3fl5j$912433dc5a792544dd37872ca2bed45f46126e96fde87dc34192c0afed9e1be4', 'customer');

INSERT INTO priorities (name, severity_rank, sla_response_hours, sla_resolve_hours) VALUES
    ('Low', 1, 24, 72),
    ('Medium', 2, 8, 24),
    ('High', 3, 2, 8),
    ('Urgent', 4, 1, 4);

INSERT INTO agents (user_id, department, max_active_tickets, is_available) VALUES
    (2, 'Billing Operations', 8, TRUE),
    (3, 'Platform Engineering', 6, TRUE),
    (4, 'Account & Security', 8, TRUE),
    (5, 'Technical Support', 5, FALSE);

INSERT INTO categories (name, description, default_priority_id, is_active) VALUES
    ('Billing & Invoices', 'Charges, GST invoices, refunds, and subscription changes.', 2, TRUE),
    ('Account Access', 'Login failures, SSO setup, password resets, and MFA recovery.', 3, TRUE),
    ('Technical Support', 'Configuration guidance, API usage, and integration troubleshooting.', 2, TRUE),
    ('Bug Report', 'Reproducible software defects affecting expected behavior.', 3, TRUE),
    ('Security Incident', 'Suspicious sign-ins, token exposure, or permission anomalies.', 4, TRUE),
    ('Legacy Import', 'Retired v1 CSV migration format kept for historical tickets.', 1, FALSE);

-- Relative timestamps keep SLA states realistic regardless of when seed.sql is executed.
INSERT INTO tickets (customer_id, agent_id, status, created_at) VALUES
    (6, NULL, 'open',        CURRENT_TIMESTAMP - INTERVAL '3 hours 10 minutes'),
    (7, NULL, 'open',        CURRENT_TIMESTAMP - INTERVAL '5 hours'),
    (8, NULL, 'open',        CURRENT_TIMESTAMP - INTERVAL '10 hours'),
    (9, 1,    'open',        CURRENT_TIMESTAMP - INTERVAL '14 hours'),
    (10, 3,   'open',        CURRENT_TIMESTAMP - INTERVAL '6 hours 20 minutes'),
    (6, 1,    'in_progress', CURRENT_TIMESTAMP - INTERVAL '4 hours 35 minutes'),
    (7, 2,    'in_progress', CURRENT_TIMESTAMP - INTERVAL '6 hours 45 minutes'),
    (8, 2,    'in_progress', CURRENT_TIMESTAMP - INTERVAL '11 hours'),
    (11, 3,   'in_progress', CURRENT_TIMESTAMP - INTERVAL '1 hour 15 minutes'),
    (6, 1,    'resolved',    CURRENT_TIMESTAMP - INTERVAL '48 hours'),
    (9, 2,    'resolved',    CURRENT_TIMESTAMP - INTERVAL '36 hours'),
    (10, 3,   'resolved',    CURRENT_TIMESTAMP - INTERVAL '52 hours'),
    (7, 4,    'closed',      CURRENT_TIMESTAMP - INTERVAL '96 hours'),
    (11, 2,   'closed',      CURRENT_TIMESTAMP - INTERVAL '120 hours');

INSERT INTO ticket_details (ticket_id, category_id, priority_id, subject, description) VALUES
    (1, 5, 4, 'Unrecognized API key created from new IP address',
     'Our audit log shows a read/write API token created 3 hours ago from an unfamiliar Frankfurt address. We revoked the key manually and need confirmation that no workspace exports ran during that window.'),
    (2, 1, 2, 'Duplicate charge on November annual seat add-on',
     'Invoice #INV-4821 and #INV-4822 both billed our corporate Visa for three additional seats within ten minutes. Please void the duplicate invoice and issue a credit memo.'),
    (3, 4, 3, 'CSV export drops UTF-8 diacritics on accented customer names',
     'Downloading the monthly activity CSV turns accented characters such as Alvarez and Muller into garbled bytes when opened in Excel. It looks like the UTF-8 BOM header was removed in the last release.'),
    (4, 3, 1, 'Guidance on mapping custom SAML group claims',
     'We are moving our regional directors to an updated identity provider group naming scheme. Could you share the expected attribute format for read-only reviewers before next Friday?'),
    (5, 2, 3, 'SSO redirect loop after rotating Okta signing certificate',
     'After uploading the renewed X.509 certificate to our workspace settings, team members get redirected back to the login prompt with error code SAML_SIG_MISMATCH.'),
    (6, 1, 4, 'Checkout blocked during annual enterprise renewal',
     'Escalated from standard billing: our renewal payment failed with gateway code 3DS_TIMEOUT and the banner says our workspace will drop to read-only mode tonight.'),
    (7, 4, 3, 'Webhook retry queue stalls on HTTP 429 responses',
     'When our receiver returns 429 with Retry-After: 30, outbound webhook deliveries pause indefinitely instead of resuming after the backoff window.'),
    (8, 3, 3, 'Elevated p95 latency on /v2/reports/summary endpoint',
     'Summary report requests covering more than 90 days jumped from 600ms to roughly 9 seconds starting yesterday afternoon. Request IDs attached from our staging monitor.'),
    (9, 2, 2, 'Add backup authenticator for departing workspace owner',
     'Our primary admin is transitioning to another division next week and wants to register a hardware security key plus promote a second owner before handing off access.'),
    (10, 1, 2, 'Update company tax ID on October VAT invoice',
     'Our finance office updated the registered tax identifier last month. Please regenerate invoice #INV-4610 with the revised billing footer for quarterly filing.'),
    (11, 4, 3, 'Bulk tag filter resets when moving to page two of results',
     'Selecting two or more tags and clicking Next resets the query string back to the unfiltered list, making pagination unusable during weekly triage.'),
    (12, 2, 3, 'MFA recovery for locked finance contractor account',
     'The contractor replaced a damaged phone without transferring authenticator codes. Manager approval email has been verified under ticket policy.'),
    (13, 6, 1, 'Verify row counts from legacy v1 archive migration',
     'Before closing our historical import project, we need a quick confirmation that all 1,420 closed records from 2024 carried over with intact timestamps.'),
    (14, 3, 2, 'Clarify rate limits for nightly warehouse sync job',
     'Our analytics pipeline polls incremental updates at 02:00 UTC. Please confirm whether burst limits apply per workspace token or per IP address.');

INSERT INTO resolutions (ticket_id, agent_id, summary, resolved_at) VALUES
    (10, 1, 'Updated the billing profile tax identifier and re-issued PDF invoice #INV-4610 to the registered finance email address.',
     CURRENT_TIMESTAMP - INTERVAL '36 hours'),
    (11, 2, 'Deployed patch preserving repeated tag query parameters across pagination links and verified multi-tag navigation in production.',
     CURRENT_TIMESTAMP - INTERVAL '25 hours'),
    (12, 3, 'Completed identity verification with the account owner, cleared the old TOTP secret, and confirmed successful re-enrollment.',
     CURRENT_TIMESTAMP - INTERVAL '48 hours'),
    (13, 4, 'Cross-checked archive checksums: all 1,420 legacy records imported with original UTC timestamps and zero orphaned references.',
     CURRENT_TIMESTAMP - INTERVAL '60 hours'),
    (14, 2, 'Confirmed rate limits apply per workspace token (300 requests/minute, burst 60). Shared incremental cursor headers for safer nightly syncs.',
     CURRENT_TIMESTAMP - INTERVAL '108 hours');

COMMIT;
