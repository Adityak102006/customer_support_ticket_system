-- Verification script for LedgerDesk PostgreSQL schema and seed data.
-- Run with: psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/verify.sql

-- 1. Confirm exactly 7 tables and exactly 5 columns per table.
SELECT table_name, COUNT(*) AS column_count
FROM information_schema.columns
WHERE table_schema = 'public'
GROUP BY table_name
ORDER BY table_name;

-- 2. Confirm row counts in all 7 tables.
SELECT 'users' AS table_name, COUNT(*) AS row_count FROM users
UNION ALL SELECT 'agents', COUNT(*) FROM agents
UNION ALL SELECT 'priorities', COUNT(*) FROM priorities
UNION ALL SELECT 'categories', COUNT(*) FROM categories
UNION ALL SELECT 'tickets', COUNT(*) FROM tickets
UNION ALL SELECT 'ticket_details', COUNT(*) FROM ticket_details
UNION ALL SELECT 'resolutions', COUNT(*) FROM resolutions
ORDER BY table_name;

-- 3. Inspect active foreign key constraints and ON DELETE rules.
SELECT
    tc.table_name AS child_table,
    kcu.column_name AS fk_column,
    ccu.table_name AS parent_table,
    ccu.column_name AS parent_column,
    rc.delete_rule AS on_delete
FROM information_schema.table_constraints AS tc
JOIN information_schema.key_column_usage AS kcu
    ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema
JOIN information_schema.referential_constraints AS rc
    ON tc.constraint_name = rc.constraint_name AND tc.table_schema = rc.constraint_schema
JOIN information_schema.constraint_column_usage AS ccu
    ON rc.unique_constraint_name = ccu.constraint_name AND rc.unique_constraint_schema = ccu.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY' AND tc.table_schema = 'public'
ORDER BY tc.table_name, kcu.column_name;

-- 4. Confirm zero orphaned foreign-key rows and 1:1 coverage for ticket_details.
SELECT
    (SELECT COUNT(*) FROM tickets t LEFT JOIN ticket_details td ON t.ticket_id = td.ticket_id WHERE td.ticket_id IS NULL) AS tickets_missing_details,
    (SELECT COUNT(*) FROM tickets t LEFT JOIN users u ON t.customer_id = u.user_id WHERE u.user_id IS NULL) AS orphan_ticket_customers,
    (SELECT COUNT(*) FROM resolutions r LEFT JOIN tickets t ON r.ticket_id = t.ticket_id WHERE t.ticket_id IS NULL) AS orphan_resolutions;

-- 5. Negative integrity tests: invalid foreign keys, CHECK constraints, and RESTRICT deletes.
DO $$
BEGIN
    BEGIN
        INSERT INTO tickets (customer_id, agent_id, status) VALUES (99999, NULL, 'open');
        RAISE EXCEPTION 'Expected FK failure for nonexistent customer_id';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'PASS: Rejected ticket with invalid customer_id (99999).';
    END;

    BEGIN
        INSERT INTO ticket_details (ticket_id, category_id, priority_id, subject, description)
        VALUES (99999, 1, 1, 'Orphan test', 'Should fail FK check.');
        RAISE EXCEPTION 'Expected FK failure for nonexistent ticket_id';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'PASS: Rejected ticket_details with invalid ticket_id (99999).';
    END;

    BEGIN
        INSERT INTO tickets (customer_id, agent_id, status) VALUES (6, 99999, 'open');
        RAISE EXCEPTION 'Expected FK failure for nonexistent agent_id';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'PASS: Rejected ticket with invalid agent_id (99999).';
    END;

    BEGIN
        INSERT INTO priorities (name, severity_rank, sla_response_hours, sla_resolve_hours)
        VALUES ('Invalid', 5, 24, 4);
        RAISE EXCEPTION 'Expected CHECK failure when sla_resolve_hours < sla_response_hours';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'PASS: Rejected priority with resolve SLA shorter than response SLA.';
    END;

    BEGIN
        DELETE FROM users WHERE user_id = 6;
        RAISE EXCEPTION 'Expected RESTRICT failure deleting customer with existing tickets';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'PASS: Blocked deleting customer user_id=6 via ON DELETE RESTRICT.';
    END;
END $$;

-- 6. Multi-table JOIN returning full ticket roster with optional agent and resolution.
SELECT
    t.ticket_id,
    td.subject,
    cu.full_name AS customer,
    COALESCE(au.full_name, 'Unassigned') AS assigned_agent,
    c.name AS category,
    p.name AS priority,
    t.status,
    CASE WHEN r.resolution_id IS NOT NULL THEN 'Yes' ELSE 'No' END AS has_resolution
FROM tickets t
JOIN ticket_details td ON td.ticket_id = t.ticket_id
JOIN users cu ON cu.user_id = t.customer_id
JOIN categories c ON c.category_id = td.category_id
JOIN priorities p ON p.priority_id = td.priority_id
LEFT JOIN agents a ON a.agent_id = t.agent_id
LEFT JOIN users au ON au.user_id = a.user_id
LEFT JOIN resolutions r ON r.ticket_id = t.ticket_id
ORDER BY p.severity_rank DESC, t.created_at ASC;

-- 7. Rolled-back transaction demonstrating CREATE, INSERT, UPDATE, and DELETE.
BEGIN;
    CREATE TEMP TABLE sla_audit_preview (
        audit_id SERIAL PRIMARY KEY,
        ticket_id INTEGER NOT NULL,
        note VARCHAR(120) NOT NULL
    );

    INSERT INTO sla_audit_preview (ticket_id, note)
    VALUES (1, 'Escalated pending security confirmation');

    UPDATE tickets
    SET agent_id = 3, status = 'in_progress'
    WHERE ticket_id = 1
    RETURNING ticket_id, agent_id, status;

    DELETE FROM sla_audit_preview
    WHERE ticket_id = 1
    RETURNING audit_id, ticket_id;
ROLLBACK;
