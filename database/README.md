# database · 데이터베이스

**쉽게 말하면:** 자료, 질문 기록, 피드백을 어떤 표에 어떻게 저장하는지 정해 둔 설계도입니다.

## 지금과 나중

| 단계 | 쓰는 데이터베이스 | 위치 |
|---|---|---|
| 지금 (로컬 개발) | SQLite. 설치가 필요 없는 파일 하나짜리 데이터베이스 | 서버를 켜면 `var/app.db` 파일이 자동으로 생김 (저장소에는 안 올라감) |
| 배포 단계 (Day 4 이후) | Supabase (PostgreSQL) | 이 폴더의 `supabase_schema.sql`을 Supabase SQL Editor에 붙여 넣어 실행 |

두 곳 모두 표 이름과 칸 이름을 똑같이 맞춰 두었습니다. 그래서 옮길 때 코드 수정이 적습니다.

## 표(테이블) 설명

| 표 이름 | 쉽게 말하면 | 주요 칸 |
|---|---|---|
| `documents` | 올라온 PDF 목록 | 파일명, 쪽수, 누가 올렸는지, 학교 자료인지 내 자료인지 |
| `chunks` | PDF를 잘게 나눈 조각 | 어느 문서의 몇 쪽인지, 조각 글 내용 |
| `chat_logs` | 질문 기록 | 질문, 답변, 찾았는지 여부, 근거, 응답 시간, 프롬프트 버전 |
| `feedback` | 답변 평가 | 어느 답변인지, 도움이 됨(1)/아쉬움(-1), 의견 |

```
documents ──1:N──▶ chunks          (문서 하나에 조각 여러 개)
chat_logs ──1:N──▶ feedback        (답변 하나에 평가 기록)
```

## 파일 설명

| 파일 | 내용 |
|---|---|
| `supabase_schema.sql` | Supabase용 표 만들기 명령, 검색 속도를 위한 색인, 보안 규칙(RLS) |

로컬 SQLite 표 정의는 `backend/app/store.py` 맨 위 `SCHEMA` 부분에 있습니다.

## 주의

- `supabase_schema.sql`의 아래쪽(문서 질의응답 확장 부분)은 아직 실제 Supabase에서 실행해 보지 않은 초안입니다. 적용 후 Table Editor로 확인하세요.
- Supabase의 `service_role` 키와 DB 비밀번호는 화면 공유나 저장소에 절대 노출하지 않습니다.
