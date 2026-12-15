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
