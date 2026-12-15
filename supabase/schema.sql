-- 학습용 로그 테이블 (Day 4에서 팀 주제에 맞게 확정)
create table if not exists chat_logs (
  id              bigint generated always as identity primary key,
  created_at      timestamptz not null default now(),
  user_input      text not null check (char_length(user_input) <= 2000),
  ai_output       text,
  latency_ms      integer check (latency_ms >= 0),
  prompt_version  text not null
);

create table if not exists feedback (
  id          bigint generated always as identity primary key,
  log_id      bigint not null references chat_logs(id) on delete cascade,
  rating      smallint not null check (rating in (1, -1)),
  comment     text,
  created_at  timestamptz not null default now()
);

-- 조회 성능: 최신순 조회, 버전별 비교, 로그별 피드백
create index if not exists idx_chat_logs_created_at on chat_logs (created_at desc);
create index if not exists idx_chat_logs_prompt_version on chat_logs (prompt_version);
create index if not exists idx_feedback_log_id on feedback (log_id);

-- RLS: 정책이 없으면 anon 키로는 읽기·쓰기 불가
alter table chat_logs enable row level security;
alter table feedback  enable row level security;
-- 쓰기는 서버 함수(service_role)에서만 수행. anon에게 정책을 열지 않는다.

-- =====================================================================
-- 문서 질의응답 확장 (Day 4 이후 Supabase로 옮길 때 적용)
-- 로컬 MVP(src/app/store.py)와 같은 테이블·열 이름을 쓴다.
-- 주의: 이 부분은 아직 Supabase에서 실행 검증 전이다. 적용 후 Table Editor로 확인할 것.
-- =====================================================================
create extension if not exists vector;

create table if not exists documents (
  id          uuid primary key default gen_random_uuid(),
  owner_id    uuid,                                   -- 학교 자료는 null
  scope       text not null check (scope in ('school', 'user')),
  filename    text not null,
  pages       integer not null check (pages > 0),
  sha256      text not null,
  created_at  timestamptz not null default now(),
  unique (owner_id, sha256)
);
create index if not exists idx_documents_owner on documents (owner_id);

create table if not exists chunks (
  id           bigint generated always as identity primary key,
  document_id  uuid not null references documents(id) on delete cascade,
  page         integer not null,
  chunk_index  integer not null,
  content      text not null,
  embedding    vector(1536)                           -- 임베딩 모델 차원에 맞게 변경
);
create index if not exists idx_chunks_document on chunks (document_id);
create index if not exists idx_chunks_embedding on chunks using hnsw (embedding vector_cosine_ops);

-- 로그·피드백을 사용자와 연결 (익명 로그인 auth.uid())
alter table chat_logs add column if not exists owner_id uuid;
alter table chat_logs add column if not exists scope text;
alter table chat_logs add column if not exists found boolean;
alter table chat_logs add column if not exists sources_json jsonb default '[]'::jsonb;
alter table chat_logs add column if not exists generator text;
alter table chat_logs add column if not exists verified boolean;
alter table chat_logs add column if not exists error text;
alter table feedback add column if not exists owner_id uuid;

-- RLS: 학교 자료는 로그인한 누구나 읽기, 내 자료는 나만 읽기·삭제
alter table documents enable row level security;
alter table chunks    enable row level security;

create policy "documents_read_school_or_own" on documents for select to authenticated
  using (scope = 'school' or owner_id = auth.uid());
create policy "documents_delete_own" on documents for delete to authenticated
  using (scope = 'user' and owner_id = auth.uid());
create policy "chunks_read_visible_documents" on chunks for select to authenticated
  using (exists (select 1 from documents d where d.id = chunks.document_id
                 and (d.scope = 'school' or d.owner_id = auth.uid())));
-- 문서·조각 추가는 서버 함수(service_role)에서 PDF 검증 후에만 한다.

-- 질문과 가까운 조각 찾기 (RLS가 적용되도록 security invoker)
create or replace function match_chunks(query_embedding vector(1536), match_count int default 3,
                                        allowed_scope text default 'all')
returns table (chunk_id bigint, document_id uuid, filename text, page int, content text, similarity float)
language sql stable security invoker as $$
  select c.id, c.document_id, d.filename, c.page, c.content, 1 - (c.embedding <=> query_embedding)
  from chunks c join documents d on d.id = c.document_id
  where allowed_scope = 'all'
     or (allowed_scope = 'school' and d.scope = 'school')
     or (allowed_scope = 'mine' and d.scope = 'user' and d.owner_id = auth.uid())
  order by c.embedding <=> query_embedding
  limit match_count;
$$;
