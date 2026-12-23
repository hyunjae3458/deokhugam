DO $$ BEGIN
 IF current_database() <> 'book_bench' OR EXISTS (SELECT FROM books) THEN
   RAISE EXCEPTION 'Requires empty book_bench';
 END IF;
END $$;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
INSERT INTO books (id,title,author,description,publisher,published_date,isbn,review_count,rating,is_deleted,created_at)
SELECT md5(i::text)::uuid,
 (CASE WHEN i%997=0 THEN 'PostgreSQL 실전' WHEN i%4=0 THEN '데이터 분석' ELSE '소설 이야기' END)||' '||substr(md5(i::text),1,12),
 '작가 '||(i%3000), repeat('도서 소개 ',12),'출판사 '||(i%173),
 date '1990-01-01'+(i*137%12000), (9780000000000::bigint+i)::text,
 i*31%501, (i*19%51)/10.0,i%10=0,timestamptz '2025-01-01 UTC'+i*interval '1 second'
FROM generate_series(1,100000) i;
VACUUM ANALYZE books;
