# Cohere Transcribe 2 (2B) 전사 엔진 설치 — server 폴더에서  .\install-cohere.ps1
# qwen-asr이 transformers 4.57에 묶여 있어 Cohere(transformers 최신 main 필요)는 따로 .venv-cohere에 설치한다.
# PC 서비스(diarize.py)는 이 venv의 파이썬으로 cohere_asr.py 워커를 띄워 전사만 맡긴다(발언자 구분·구간 나누기는 기존과 같음).
# 옵션: -NoModel  모델(약 4GB)을 지금 받지 않고 처음 분석할 때 받기
param([switch]$NoModel)
$ErrorActionPreference = "Continue"   # 네이티브 명령의 경고(표준오류)로 멈추지 않게. 단계마다 종료 코드를 본다
Set-Location $PSScriptRoot
$py = $null
foreach ($v in @("3.12", "3.11")) {   # Cohere Transcribe 2는 Python 3.11 이상
  if (Get-Command py -ErrorAction SilentlyContinue) { try { & py -$v --version *> $null } catch {}; if ($LASTEXITCODE -eq 0) { $py = "py -$v"; break } }
}
if (-not $py) { Write-Host "Python 3.11 또는 3.12가 필요해요. python.org에서 설치한 뒤 다시 실행하세요." -ForegroundColor Red; exit 1 }
Write-Host "사용할 파이썬: $py"
if (-not (Test-Path .venv-cohere)) { Invoke-Expression "$py -m venv .venv-cohere" }
$vpy = ".\.venv-cohere\Scripts\python.exe"
& $vpy -m pip install --upgrade pip
# torch: NVIDIA GPU가 있으면 CUDA 버전, 없으면 CPU 버전
$gpu = $false; try { nvidia-smi -L 2>$null | Out-Null; $gpu = ($LASTEXITCODE -eq 0) } catch {}
if ($gpu) { & $vpy -m pip install torch --index-url https://download.pytorch.org/whl/cu128 } else { & $vpy -m pip install torch --index-url https://download.pytorch.org/whl/cpu }
if ($LASTEXITCODE -ne 0) { Write-Host "torch 설치에 실패했어요." -ForegroundColor Red; exit 1 }
# transformers는 모델 카드대로 main 브랜치(다음 정식 판에 들어갈 Cohere ASR v2 코드). git이 없어도 되게 zip으로 받는다
& $vpy -m pip install "transformers[torch,audio] @ https://github.com/huggingface/transformers/archive/refs/heads/main.zip" soundfile accelerate sentencepiece
if ($LASTEXITCODE -ne 0) { Write-Host "transformers 설치에 실패했어요." -ForegroundColor Red; exit 1 }
if (-not $NoModel) {
  Write-Host "모델(CohereLabs/cohere-transcribe-2.0, 약 4GB)을 내려받는 중…" -ForegroundColor Cyan
  & $vpy -c "from huggingface_hub import snapshot_download; snapshot_download('CohereLabs/cohere-transcribe-2.0')"
}
& $vpy cohere_asr.py --check
if ($LASTEXITCODE -eq 0) { Write-Host "설치 완료. PC 서비스를 다시 켜면 앱의 전사 엔진에서 'Cohere Transcribe 2 (2B)'를 고를 수 있어요." -ForegroundColor Green }
else { Write-Host "설치는 끝났지만 점검에 실패했어요. 위 오류를 확인하세요." -ForegroundColor Yellow; exit 1 }
