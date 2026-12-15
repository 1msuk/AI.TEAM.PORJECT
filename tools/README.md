# tools · 도구

**쉽게 말하면:** 서비스 자체가 아니라, 개발을 도와주는 작은 프로그램들입니다. 필요할 때 한 번씩 실행합니다.

| 파일 | 쉽게 말하면 | 실행 방법 (최상위 폴더에서) | 언제 쓰나요 |
|---|---|---|---|
| `collect_pdfs.py` | **자료 수집기.** 학교 홈페이지 PDF를 내려받고 출처·날짜를 기록 | `python tools/collect_pdfs.py` | Day 5 자료 준비 |
| `evaluate.py` | **채점기.** 시험 문제 20개를 풀게 하고 점수를 냄 | `python tools/evaluate.py --name baseline` | Day 9 기준선, Day 10 개선 실험 |
| `make_sample_pdfs.py` | **가상 자료 생성기.** 테스트용 가상대학교 PDF를 만듦 (LibreOffice 필요) | `python tools/make_sample_pdfs.py` | 가상 자료를 바꿀 때만 |

## 채점기 결과 읽는 법

```
근거 정확도: 81%  지어낸 답변: 0건  평균 응답: 0ms
```

| 숫자 | 뜻 | 목표 |
|---|---|---|
| 근거 정확도 | 답이 있는 문제에서 정답 파일·쪽을 맞힌 비율 | 80% 이상 |
| 지어낸 답변 | 자료에 없는 문제인데 답을 만들어 낸 횟수 | 0건 |
| 평균 응답 | 질문 하나에 걸린 시간 | 5초(5000ms) 이내 |

결과 파일은 `docs/experiments/`에 날짜와 이름으로 저장됩니다. 실험 기록표에 그대로 옮기면 됩니다.

설정을 바꿔 실험할 때는 명령 앞에 설정 값을 붙입니다 (맥 기준. 윈도우는 `.env`를 고친 뒤 실행).

```bash
VERIFY_ANSWERS=1 python tools/evaluate.py --name exp-01-verify
```
