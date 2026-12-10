#!/usr/bin/env python3
"""Cohere Transcribe 2 (2B) 전사 워커. PC 서비스(diarize.py)가 따로 만든 .venv-cohere의 파이썬으로 띄운다
(qwen-asr이 transformers 4.57에 묶여 있어 transformers main이 필요한 Cohere와 한 venv에 둘 수 없다).

  python cohere_asr.py --serve          표준입력 한 줄 JSON {"id", "wav", "lang", "mode"} → 표준출력 한 줄 JSON
                                        {"id", "text", "words": [[t0, t1, 낱말], …]} 또는 {"id", "error"}. 처음 한 줄은 {"ready", "device"}
  python cohere_asr.py --check          설치 점검(패키지·Cohere ASR 코드가 있는지만, 모델은 불러오지 않음)
  python cohere_asr.py 녹음.wav [ko]     한 파일 시험 전사(16kHz 모노 wav)

wav는 16kHz 모노(diarize.py가 구간마다 잘라 넘김). 35초가 넘으면 모델이 조용한 곳에서 나눠 전사하고 다시 잇는다.
낱말 시각은 return_alignment_logits + align_word_timestamps(10ms 단위). 용어 사전(프롬프트)은 이 모델이 받지 않는다.
로그·모델 다운로드 진행률은 표준오류(서버 창)로 나간다.
"""
import json, os, sys, time

MODEL_ID = os.environ.get("COHERE_MODEL", "CohereLabs/cohere-transcribe-2.0")
LANGS = {"ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"}

def log(*a):
    print("[cohere]", *a, file=sys.stderr, flush=True)

def check():
    import importlib.util
    missing = [m for m in ("torch", "transformers", "soundfile") if importlib.util.find_spec(m) is None]
    if missing: log("패키지 없음:", ", ".join(missing)); return 1
    import transformers
    from transformers import AutoProcessor
    if not any(importlib.util.find_spec(f"transformers.models.{m}") for m in ("cohere_asr_v2", "cohere_asr")):
        log(f"transformers {transformers.__version__}에 Cohere ASR 코드가 없어요. install-cohere.ps1을 다시 실행해 main 브랜치로 올리세요."); return 1
    log(f"OK · transformers {transformers.__version__} · 모델 {MODEL_ID}")
    return 0

def load():
    import torch
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
    cuda = torch.cuda.is_available()
    if not cuda: torch.set_num_threads(max(4, (os.cpu_count() or 8) // 2))
    t0 = time.time()
    processor = AutoProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForSpeechSeq2Seq.from_pretrained(MODEL_ID, dtype=torch.bfloat16 if cuda else torch.float32, device_map="cuda:0" if cuda else "cpu")
    model.eval()
    dev = "cuda" if cuda else "cpu"
    log(f"{MODEL_ID} on {dev} ({time.time() - t0:.0f}s)")
    return processor, model, dev

def transcribe(processor, model, wav_path, lang=None, mode=None):
    import torch, soundfile as sf
    audio, sr = sf.read(wav_path, dtype="float32")
    if audio.ndim > 1: audio = audio.mean(axis=1)
    if sr != 16000: raise ValueError(f"16kHz wav가 필요해요(받은 것: {sr}Hz)")
    lang = lang if lang in LANGS else None   # None = 언어 자동 감지
    kw = {"language": lang}
    if mode in ("verbatim", "clean"): kw["transcript_mode"] = mode
    inputs = processor.apply_transcription_request(audio, **kw).to(model.device, dtype=model.dtype)
    idx = inputs.get("audio_chunk_index")
    with torch.inference_mode():
        outputs = model.generate(**inputs, return_alignment_logits=True)
    seqs = getattr(outputs, "sequences", outputs)
    text = processor.decode(seqs, skip_special_tokens=True, **({"audio_chunk_index": idx} if idx is not None else {}))[0]
    words = []
    try:
        ts = processor.align_word_timestamps([text], outputs.alignment_logits, inputs["attention_mask"], language=lang, **({"audio_chunk_index": idx} if idx is not None else {}))
        words = [[round(float(c["timestamp"][0]), 2), round(float(c["timestamp"][1]), 2), str(c["text"])] for c in ts[0]["chunks"] if str(c["text"]).strip()]
    except Exception as e:
        log("낱말 시각을 받지 못했어요(글만 씀):", repr(e))
    return {"text": str(text).strip(), "words": words}

def serve():
    out = sys.stdout
    sys.stdout = sys.stderr   # 라이브러리가 찍는 글이 응답 줄과 섞이지 않게
    reply = lambda o: (out.write(json.dumps(o, ensure_ascii=False) + "\n"), out.flush())
    try:
        processor, model, dev = load()
    except Exception as e:
        reply({"ready": False, "error": f"모델을 불러오지 못했어요: {e!r}"}); return 1
    reply({"ready": True, "device": dev, "model": MODEL_ID})
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        if req.get("cmd") == "quit": break
        try:
            t0 = time.time()
            r = transcribe(processor, model, req["wav"], req.get("lang"), req.get("mode"))
            reply({"id": req.get("id"), **r, "seconds": round(time.time() - t0, 2)})
        except Exception as e:
            log("전사 실패:", repr(e)); reply({"id": req.get("id"), "error": repr(e)})
    return 0

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--check"]: sys.exit(check())
    if a[:1] == ["--serve"]: sys.exit(serve())
    if a:
        p, m, _ = load(); t = time.time()
        r = transcribe(p, m, a[0], a[1] if len(a) > 1 else None)
        print(json.dumps({**r, "seconds": round(time.time() - t, 2)}, ensure_ascii=False, indent=1)); sys.exit(0)
    print(__doc__)
