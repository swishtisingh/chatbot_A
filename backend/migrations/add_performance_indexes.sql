-- ============================================================================
-- Performance Indexes for user_manage.py Optimization
-- ============================================================================
-- Run these indexes to support the optimized queries
-- IMPORTANT: Check MySQL version first - requires MySQL 8.0+

-- Check MySQL version (must be 8.0+)
-- SELECT VERSION();

-- ============================================================================
-- 1. Index for correlated subquery: last message per session
-- ============================================================================
-- Used in: get_paginated_all_chats (lines 37-43)
-- Query: SELECT m.created_utc FROM messages m
--        WHERE m.session_id = s.session_id
--        ORDER BY m.created_utc DESC LIMIT 1

CREATE INDEX IF NOT EXISTS idx_messages_session_created_desc
ON messages(session_id, created_utc DESC);

-- ============================================================================
-- 2. Index for export functions: previous user message lookup
-- ============================================================================
-- Used in: export_all_sessions, export_failed_messages_all,
--          export_failed_messages_for_session, export_failed_sessions
-- Query: SELECT m2.message_text FROM messages m2
--        WHERE m2.session_id = m.session_id
--          AND m2.role = 'user'
--          AND m2.created_utc <= m.created_utc
--        ORDER BY m2.created_utc DESC LIMIT 1

CREATE INDEX IF NOT EXISTS idx_messages_session_role_created_desc
ON messages(session_id, role, created_utc DESC);

-- ============================================================================
-- 3. Index for failed messages filtering
-- ============================================================================
-- Used in: fail_cte, export functions
-- Query: WHERE COALESCE(m.is_failed, 0) <> 0

CREATE INDEX IF NOT EXISTS idx_messages_session_failed_created
ON messages(session_id, is_failed, created_utc DESC);

-- ============================================================================
-- 4. Index for feedback aggregation
-- ============================================================================
-- Used in: fb CTE
-- Query: SELECT f.session_id, SUM(CASE...) FROM feedback f GROUP BY f.session_id

CREATE INDEX IF NOT EXISTS idx_feedback_session_rating
ON feedback(session_id, rating);

-- ============================================================================
-- 5. Composite index for message queries with user_id filter
-- ============================================================================
-- Used when filtering by user_id in exports

CREATE INDEX IF NOT EXISTS idx_messages_user_created_failed
ON messages(user_id, created_utc DESC, is_failed);

-- ============================================================================
-- 6. Session language filter index
-- ============================================================================
-- Functional index for LOWER(COALESCE(s.lang, ''))
-- Note: MySQL 8.0.13+ supports functional indexes

-- For MySQL 8.0.13+:
-- CREATE INDEX IF NOT EXISTS idx_sessions_lang_lower
-- ON sessions((LOWER(COALESCE(lang, ''))));

-- For earlier versions, create regular index:
CREATE INDEX IF NOT EXISTS idx_sessions_lang
ON sessions(lang);

-- ============================================================================
-- Verify indexes were created
-- ============================================================================
-- SHOW INDEX FROM messages WHERE Key_name LIKE 'idx_messages%';
-- SHOW INDEX FROM feedback WHERE Key_name LIKE 'idx_feedback%';
-- SHOW INDEX FROM sessions WHERE Key_name LIKE 'idx_sessions%';

-- ============================================================================
-- ANALYZE tables to update statistics after index creation
-- ============================================================================
ANALYZE TABLE messages;
ANALYZE TABLE feedback;
ANALYZE TABLE sessions;
