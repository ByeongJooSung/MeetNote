# MeetNote 발언자 구분 서비스

브라우저에서 보낸 녹음을 받아 **전사 + 발언자 구분** 결과를 돌려주는 로컬 서비스입니다. 데이터는 PC 밖으로 나가지 않습니다.

## 설치
```powershell
# Windows PowerShell (server 폴더에서)
.\install.ps1
python diarize.py            # http://localhost:8765
```
```bash
# macOS / Linux
./install.sh
python diarize.py
```
- ffmpeg 필요: Windows `winget install ffmpeg`, macOS `brew install ffmpeg`, Ubuntu `sudo apt install ffmpeg` (설치 후 터미널 새로 열기)
- PowerShell에서 스크립트 실행이 막히면 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 한 번 실행
- 서비스는 시작할 때 Whisper 모델(small 약 460MB)을 미리 내려받아요. 서버 창에 진행률이 보이고 `[preload] 준비 완료`가 뜨면 바로 분석할 수 있습니다. (`PRELOAD=0`이면 첫 분석 요청 때 받습니다)
MeetNote → 전사 탭 → **발언자 구분** → "음성 분석 서비스" → 실행.

## 모델 선택
| 구성 | 정확도 | 준비 | 자원 |
|---|---|---|---|
| faster-whisper `small` + resemblyzer 군집 (기본) | 보통 | 없음 | CPU 가능 |
| faster-whisper `small` + **pyannote 3.1** | 높음 | HF 토큰 + 모델 약관 동의 | CPU 느림, GPU 권장 |
| faster-whisper `medium`/`large-v3` | 전사 정확도 ↑ | `WHISPER_MODEL=medium` | GPU 권장 |
| faster-whisper `large-v3-turbo` | large-v3에 가까운 정확도, 훨씬 빠름 | `WHISPER_MODEL=large-v3-turbo` | GPU 권장(약 1.6GB) |
| 회의 용어 사전 | 참석자 이름·참고 자료 용어를 힌트로 받아 고유명사 인식 ↑ | 앱의 분석 창에서 체크(기본 켜짐) | 서버가 `vocab`을 받아 `hotwords`로 사용 |
| 휴대폰에서 LM Studio 쓰기 | `/llm/*`가 LM Studio·Ollama를 대신 호출(`LLM_BASE`). `tunnel.ps1`로 https 터널을 만들어 앱의 AI 서버 주소에 `터널주소/llm` | `powershell -ExecutionPolicy Bypass -File server	unnel.ps1` | 인터넷에 열리니 LM Studio API 키 권장 |
| 클로바 스피치 프록시 | 앱의 클라우드 API → 네이버 클로바 스피치를 이 서버가 대신 호출(브라우저 CORS 제한) | 앱에서 Invoke URL·Secret Key 입력, 또는 `CLOVA_SPEECH_URL`/`CLOVA_SPEECH_KEY` | 키는 저장하지 않음 |

pyannote 사용: https://huggingface.co/pyannote/speaker-diarization-3.1 과 `pyannote/segmentation-3.0` 약관 동의 → 토큰 발급 →
```bash
pip install pyannote.audio torch
HF_TOKEN=hf_xxx python diarize.py       # Windows PowerShell: $env:HF_TOKEN="hf_xxx"; python diarize.py
```

## 옵션(환경변수)
`WHISPER_MODEL`(tiny/base/small/medium/large-v3/large-v3-turbo), `DEVICE`(auto/cpu/cuda), `COMPUTE`(int8/float16), `PORT`(8765),
`PARALLEL`(auto/1/동시 구간 수 — 녹음을 구간으로 나눠 동시에 전사, 1이면 끄기), `CPU_THREADS`(구간당 스레드), `NIM_BASE`(NVIDIA API 프록시 대상)

## 전사 엔진 선택: Qwen3-ASR (시험)
기본은 faster-whisper. 앱의 발언자 구분 창(PC 서비스) → **전사 엔진**에서 Qwen3-ASR 0.6B·1.7B를 고르면 그 엔진으로 전사하고,
발언자 구분·구간 나누기·용어 힌트는 Whisper와 같은 방식이라 전사 품질만 비교할 수 있다. 문장 시각은 Qwen3-ForcedAligner로 낱말마다 받아 문장으로 묶는다(120초 구간씩).
```powershell
.\.venv\Scripts\python -m pip install qwen-asr      # 처음 분석 때 모델을 받는다(0.6B+정렬기 약 2.5GB, 1.7B 약 5GB)
.\.venv\Scripts\python ..\tests\server_engines.py   # 같은 녹음으로 Whisper ↔ Qwen3 비교(시간·대본 일치율, 결과 .txt)
```
CPU에서도 돌지만 느리다(실측 Core Ultra 7: 0.6B가 1분 녹음에 약 40초, Whisper small의 약 5배). NVIDIA GPU + CUDA용 torch면 GPU로 돈다.

## 전사 엔진 선택: Cohere Transcribe 2 (시험)
[CohereLabs/cohere-transcribe-2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0)(2B, Apache 2.0, 한국어 포함 14개 언어, 낱말별 시각).
qwen-asr이 transformers 4.57에 묶여 있고 이 모델은 transformers main이 필요해서 **따로 만든 `.venv-cohere`**에 설치한다.
PC 서비스는 그 venv의 파이썬으로 `cohere_asr.py --serve` 워커를 한 번 띄워 두고 60초 구간 wav를 차례로 넘긴다(발언자 구분·구간 나누기는 기존과 같음).
```powershell
.\install-cohere.ps1                                  # .venv-cohere 생성 + torch(GPU 있으면 CUDA) + transformers main + 모델 약 4GB
.\.venv-cohere\Scripts\python cohere_asr.py 녹음.wav ko  # 워커만 따로 시험(16kHz 모노 wav)
.\.venv\Scripts\python ..\tests\server_engines.py whisper,cohere-2b   # 같은 녹음으로 비교
```
설치 뒤 PC 서비스를 다시 켜면 `/health`의 `engines`에 `cohere-2b`가 나오고 앱의 전사 엔진에서 고를 수 있다. 인식 힌트(용어 사전)는 이 모델이 받지 않는다(앱의 전사 뒤 용어 교정은 적용).
다른 파이썬을 쓰려면 환경변수 `COHERE_PYTHON`에 그 python.exe 경로를 준다.

## NVIDIA API (AI 회의록 엔진)
앱의 설정 → AI 엔진 → **NVIDIA API**. NVIDIA API(integrate.api.nvidia.com)는 브라우저 호출(CORS)을 막아 이 서버의 `/nim/*`가 대신 부른다.
앱의 서버 주소는 `http://localhost:8765/nim`(PC 서비스를 연결해 두면 자동). 키(`nvapi-…`)는 Authorization 헤더로 전달만 하고 저장하지 않는다.

## API
- `POST /jobs` (multipart: audio, lang=ko, num_speakers?) → `{job_id}` — 진행률 보고 방식(앱 기본)
- `GET /jobs/{id}` → `{state, pct, stage, message, result?}` · `DELETE /jobs/{id}` 취소
- `POST /extract` (multipart: audio=녹화 mp4 등) → 소리만 모노 AAC m4a(64kbps) — 앱의 구글 미트 녹화 붙이기
- `POST /cut` (multipart: audio, start, end 초) → 그 구간만 m4a — 앱의 "녹음 내려받기 → 1부·2부…"(다시 연 회의)
- `POST /diarize` 동기 방식 → `{segments:[{t0,t1,text,spk}]}` · `GET /health`
