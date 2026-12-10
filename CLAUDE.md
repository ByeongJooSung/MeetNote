# MeetNote — Claude Code 작업 가이드

녹음과 함께 쓰는 회의록 앱. 상세 문서는 `docs/PROJECT.md`(구조·아키텍처·기능·문제 해결)를 먼저 읽을 것.

## 무엇이 어디에
- `web/index.html` — 앱 본체. HTML+CSS+JS **단일 파일**(프레임워크 없음). 코드는 `/* ---------- 이름 ---------- */` 구분자로 모듈이 나뉜다.
- `web/sw.js` — 서비스 워커. **API 경로(/jobs, /health, /diarize)는 절대 캐시하지 말 것**(과거 버그).
- `web/config.js` — 배포 설정(Google 클라이언트 ID, 로그인 필수).
- `server/diarize.py` — FastAPI 서버: 전사(faster-whisper) + 발언자 구분(pyannote/resemblyzer) + `web/` 정적 서빙.
- `desktop/` — PyInstaller exe 빌드. `android-capacitor/` — APK. `Dockerfile` — 도커.
- `tests/smoke.py` — Playwright 자동 점검(편집기·표·메모 시점·내보내기·저장/불러오기).

## 실행·검증
```powershell
cd web && python serve.py                 # 앱만 http://localhost:8080
cd server && .\install.ps1 ; python diarize.py   # 앱+서버 http://localhost:8765
python -m pip install playwright && python -m playwright install chromium
python tests/smoke.py                     # 수정 후 반드시 실행 (web/ 을 임시 localhost 포트로 띄워 점검)
```
JS 문법은 `node --check`로 확인 가능: `python tests/smoke.py --check-only`.

## 코드 규칙
- 사용자 전역 설정(AI 작성 설정 `draftOpt`, 추가 지시 템플릿 `draftTpls`, 작성자 `authorPref`, 다듬기·AI 엔진·발언자 분석)은 localStorage에 두고 `prefsTouch()`로 계정 DB(Firestore `users/{uid}/settings/prefs`)에 동기화한다. 새 설정을 만들면 `prefsLocal`/`prefsPull`에도 넣을 것. 회의별 정보는 `S`에 둔다(예: 이번 회의의 추가 지시 `S.aiExtra`).
- 버전은 출시 전 `0.x.y`. 사용자에게 보이는 변경을 하면 `APP_VERSION`과 `PATCH_NOTES`(설정 → 버전 정보)를 함께 올린다. 서비스 워커 캐시 이름은 배포 워크플로가 자동으로 바꾼다.
- 상태는 전역 `S` 하나. 파일(.mnote)에 저장될 정보는 반드시 `S`에 둔다. 저장/불러오기(`buildZip`/`openFile`)에 함께 추가한다.
- 편집기 블록은 `data-id`로 추적되며 `trackBlocks(track)`가 시점·편집 기록을 갱신한다(메모 `memoTrack`, 본문 `docTrack`). DOM을 직접 재배치했다면 `trackBlocks(track, {structural:true})`를 호출.
- 외부/파일에서 온 HTML은 `sanitizeHTML`을 거친다. 허용 태그·스타일·클래스·data 속성을 늘릴 때는 `processEl`을 수정.
- AI·분석 관련 실패는 `aiLog(level, msg, data)`에 남기고 사용자에게 **원인 + 해결 방법**을 함께 보여준다(`explainAIError`).
- 내보내기 글꼴은 `EXPORT_FONT`(Noto Sans KR) 하나로 통일한다. 내려받는 파일 이름은 `dlBase()`(회의록 이름_날짜시분초)를 쓴다. 참석자 표기는 `attendeesForExport()`(같은 소속은 직급 최고 1명 + 외 N인)를 거친다.
- 내보내기는 빌더 인터페이스(`B.para`, `B.table`)를 공유한다. 양식은 `TEMPLATES`, 서식 변환은 `hwpxBlock`/`inlineRuns`. HWPX·DOCX·PDF(HTML) 세 빌더에 동시에 반영할 것.
- Claude 아티팩트 안(`inClaude`)에서는 외부 네트워크·마이크·Google 로그인이 막힌다. 해당 기능은 `inClaude`/`framed` 분기로 안내한다.
- UI 문구는 한국어, 존댓말("~해요/~합니다"). 툴팁은 `toolbar tooltips` 섹션의 `T` 맵에 추가.

## 설계 결정(요약)
- 타임라인 시각은 녹음 시작 기준 초. 메모·본문 문단마다 최초 입력 시점 `t`와 편집 이력 `hist`를 보관해 "따라 쓰기" 재생을 만든다.
- AI 초안의 시각은 문단 **끝**(표는 행의 마지막 칸)에만 칩으로 표시(본문 중간에는 넣지 않음). 작성 옵션에서 끌 수 있다.
- AI 초안은 마크다운으로 받아 `mdToHtml`(미리보기) → `mdToDocNodes`(편집기 블록·표)로 바꿔 넣는다. 본문에 마크다운 기호가 그대로 들어가면 안 된다. 지시문(`buildPrompt`)은 전역 AI 작성 설정(설정 → AI 작성: 분량·문체·발언자·표 정리·항목·공통 지시) + 회의별 추가 지시(작성 화면의 작성 옵션) 순.
- 프로젝트(`projects`, `S.meta.project`)는 localStorage + Firestore `projects` 동기화. 프로젝트 참고 문서는 요약(`SUM_PROMPT`)→통합(`MERGE_PROMPT`) 구조이며 회의 참고 자료(S.refs)가 우선(`projRule`).
- 참고 자료(`S.refs`)는 변환된 글만 보관하고 원본 파일·Blob을 저장하지 않는다. AI에는 참고용으로만 보낸다(`refsRule`/`refsBlock`): 회의록 내용은 전사·메모에서, 자료에 없는 논의도 빠뜨리지 않게, 자료로 확인한 곳은 `(자료: 이름)` 표시. 새 파일 형식은 `extractRef`에 추가.
- 전사 목록은 `renderTranscript`가 그린다(검색 필터·수정 중에는 다시 그리지 않음 `segEdit`). 전사 행의 시각 버튼은 `data-segplay`(문단만 재생)이고 전역 `[data-seek]` 처리와 겹치지 않게 할 것.
- 녹음이 없는 회의는 전사 파일(.txt, 클로바노트 음성 기록·AI 요약)을 가져올 수 있다(`parseTranscriptText`/`importTranscriptFile`, 상태 `S.trImport`). 시간 기록이 없는 파일은 `segTimed()`가 false → 전사 시각을 화면·프롬프트·내보내기에 쓰지 말 것. 가져온 회의는 녹음·녹음 파일 붙이기를 막는다. 반대로 녹음이 있는 회의에서는 "전사 파일 가져오기" 버튼을 숨기지 않고 비활성 + 이유 툴팁으로 둔다(`syncButtons`, 숨기면 기능이 없어진 줄 앎). 바꾸면 `python tests/tr_import_btn.py`.
- 발언자 구분은 브라우저 내장(transformers.js, 경량)·PC 서비스(정확)·클라우드 API(클로바 스피치는 PC 서비스 프록시 `/cloud/clova` 경유, OpenAI·AssemblyAI·Deepgram은 브라우저 직접) 세 경로. 새 클라우드 서비스는 `CLOUD_PROV`+`CLOUD_RUN`에 추가하고 결과는 `{segments:[{t0,t1,text,spk}]}`로 돌려준다. API 키는 `cloudKeys()`에만 두고 prefs 동기화·로그에 넣지 말 것.
- 브라우저 내장 분석의 모델 등급은 `WHISPER_TIERS`/`resolveTier`. 발언자 구간은 워커의 `findTurns`: 기본 `window`(`segmentWindows` 10초 창·5초 이동 → `unifyWindows` 혼자 말한 소리로 WeSpeaker 임베딩 + centroid 군집 + 창 안 제약 재배정), 예전 방식 `long`(10분 창 + `unifySpeakers`)은 비교용(`diar.algo`). 발언자 수를 모르면 참석자 수+1이 상한(`speakerCap`). 단어 배정 `assignWords`(짧은 끼임 정리).
- 분할·군집을 바꾸면 `node tests/diar_algo.js`(모델 없이 가짜 분할·임베딩으로 알고리즘 점검) → `python tests/eval_stt.py tests/eval_data --compare`(실제 녹음 + 정답 전사로 CER·cpCER·화자정확 비교, 녹음·결과는 커밋하지 않음) → `python tests/diar_two_voices.py`(두 목소리 TTS, Windows) 순으로 확인할 것.
- 음성 인식에는 `meetingVocab()`(용어 사전의 바른 표기 → 참석자·참고 자료 용어)을 힌트로 보낸다. 용어 사전(`vocabText`, `meetnote.vocab`, prefs 동기화)의 교정은 `cleanSegText`에서 적용되므로 새 전사 경로도 `cleanSegText`/`cleanSegments`를 거치게 할 것(가져오기는 `applyVocab`). 바꾸면 `python tests/vocab_fix.py`. 새 회의에 녹음 파일만 붙이면 분석 여부를 먼저 묻는다.
- 서버 작업은 한 번에 하나(`RUN_LOCK`), 취소는 문장 경계에서 반영, 진행률은 `progress(pct, stage, msg)`. 작업 하나 안에서는 녹음을 구간으로 나눠 동시에 전사한다(`plan_chunks`·`PARALLEL`). 화자 군집은 반드시 녹음 전체로 한 번(`cluster_turns`) — 구간별로 군집하면 구간마다 번호가 달라진다. 바꾸면 `server\.venv\Scripts\python tests/server_parallel.py`로 확인.
- 프로젝트 목록은 브라우저에 **계정별로** 보관한다(`projLoad`/`storeProjects`, 키 `meetnote.projects.<sub>`). `localStorage.setItem(PROJ_KEY…)`를 직접 쓰지 말 것. 계정 DB 권한은 저장소의 `firestore.rules`가 단일 원본(콘솔에 붙여 넣어 게시) — 관리자는 `isAdmin()`(규칙)과 `config.js adminEmails`(화면) 두 곳. 바꾸면 `python tests/accounts_admin.py`.
- Google Meet 가져오기: Gemini 회의록은 `parseGemini`(마크다운·Docs API 글 공통, "회의 일정:" 머리줄로 회의 구분) → `geminiResult` → `applyTranscriptImport`(클로바노트와 공용). 문서 링크는 `gdocRead`(Docs API `includeTabsContent`, 꺼져 있으면 Drive 내보내기), 권한이 없으면 `driveGrant`(Drive 권한 또는 Picker). Gemini 스크립트(`S.trImport.src === 'gemini'`)만 녹화를 함께 붙일 수 있다(`trLock`). 녹화 mp4는 `attachRecording` → PC 서비스 `/extract`로 소리만. 바꾸면 `python tests/gemini_import.py`.
- 본문·메모 표: 셀 블록(`cb`, F5/F2·Shift/Ctrl/Alt+방향키, `cbResize`)은 편집기 keydown 캡처 단계에서 먼저 처리한다. 칸 안 그림은 `insertCellImages`(글자처럼), 내보내기는 `inlineRuns`의 `{img}` 런 → 빌더 `runsXml(runs, maxW)`(칸 너비에 맞춤). 그림은 data: 그림만(`IMG_SRC_OK`). 바꾸면 `python tests/table_cells.py`, 회의록 머리·주제·참석자 표·공동활용 플랫폼 양식은 `python tests/minutes_coop.py`.
- 녹음 나누기: `S.parts`([{n,t0,t1}], meeting.json에 저장)는 시각 표시일 뿐 녹음은 하나로 이어진다(시간축 공통). 부별 파일은 녹음한 화면의 `partAudio`(1부=전체 녹음 앞 조각, 2부부터 두 번째 MediaRecorder)에만 있고 .mnote에는 넣지 않는다 — 없으면 `partFile`이 PC 서비스 `/cut` 또는 16kHz WAV로 자른다. 바꾸면 `python tests/rec_parts.py`.
- PC 서비스 전사 엔진: `diar.asr`(whisper | qwen3-0.6b | qwen3-1.7b | cohere-2b) → `/jobs`의 `engine`. 서버 `run_pipeline(engine=…)`은 전사만 갈라지고(Qwen3: `load_qwen`·`qwen_segments`) 발언자 구분은 공통. 결과의 `engine`은 `S.trEngine`(transcript.json에 저장). Cohere Transcribe 2는 transformers 버전 충돌로 `server/.venv-cohere`(`install-cohere.ps1`)의 `cohere_asr.py --serve` 워커(`CohereWorker`, 한 줄 JSON)로 돌리고 낱말 시각을 `qwen_segments`로 묶는다. 바꾸면 `tests/server_engines.py`, `tests/engine_ui.py`(PC 서비스 켜고).
- NVIDIA API 엔진(`ai.provider === 'nvidia'`)은 OpenAI 호환이라 `callOpenAI`를 그대로 쓰되, 브라우저 CORS가 막혀 PC 서비스 `/nim` 프록시를 거친다(`nimBase`). 키는 `llmToken`(보안 토큰 칸)에 두고 prefs 동기화·로그에 넣지 말 것.
- exe에서는 OpenMP 충돌 방지 환경변수(`KMP_DUPLICATE_LIB_OK` 등)를 서버가 스스로 설정한다.

## 자주 하는 작업
- 회의록 양식 추가: `TEMPLATES`에 항목 추가(`fields`, `sections`, `render`). `docs/PROJECT.md` 5.3 참고.
- AI 엔진 추가: `PROVIDER_DEF` + `callOpenAI` 호환. 
- 배포: `git push`(Pages 자동), `desktop\build-exe.ps1`(exe).

## 하지 말 것
- `web/index.html`을 여러 파일로 쪼개지 말 것(단일 파일 배포·아티팩트 호환이 요구사항).
- `server/.venv`, `server/ffmpeg*`, `desktop/dist`를 커밋하지 말 것(.gitignore 참고).
- 빌드 산출물·모델 파일을 저장소에 올리지 말 것.
