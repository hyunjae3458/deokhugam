-- Existing PostgreSQL databases only. Run outside a transaction.
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_books_live_reviews
    ON books (review_count DESC, created_at DESC, id DESC)
    WHERE is_deleted = FALSE;
