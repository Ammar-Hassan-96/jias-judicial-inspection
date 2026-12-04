# ================= مراجعة المشروع بالذكاء الاصطناعي (ملاحظات قبل الاعتماد) =================
import project_review as _pr

@app.post("/api/project-review")
async def review_project(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="بيانات المراجعة غير صالحة.") from exc
    result = body.get("result")
    if not isinstance(result, dict) or len(json.dumps(result, ensure_ascii=False)) > 3_000_000:
        raise HTTPException(status_code=422, detail="أرسل نتيجة الفحص كاملة (حتى 3 ميجابايت).")
    use_ai = bool(body.get("use_ai", True))
    ai_notes, ai_status = [], {"ran": False, "reason": "لم تُطلب طبقة النموذج"}
    memo_ok = bool((result.get("draft_memo") or "").strip())
    if use_ai and memo_ok:
        try:
            async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(240.0, connect=5.0),
                                         follow_redirects=False) as client:
                raw = await local_ollama_post(client, OLLAMA_CHAT_URL, json={
                    "model": OLLAMA_MODEL, "format": _pr.AI_SCHEMA,
                    "messages": [{"role": "system", "content": _pr.AI_INSTRUCTION},
                                 {"role": "user", "content": _pr.ai_prompt(result)}],
                    "options": {"temperature": 0, "num_ctx": min(NUM_CTX, 8192), "num_predict": 1200}})
            content = (raw.get("message", {}).get("content") or "").strip()
            parsed = json.loads(content) if content else {}
            ai_notes, dropped = _pr.accept_ai_notes(parsed, result)
            ai_status = {"ran": True, "kept": len(ai_notes), "dropped_unverifiable": dropped,
                         "reason": "اقتراحات النموذج المحلي تظهر فقط إذا وُجد اقتباسها حرفيًا في المشروع أو المصدر."}
        except HTTPException as exc:
            ai_status = {"ran": False, "reason": "تعذر تشغيل النموذج المحلي: " + str(exc.detail)}
        except Exception:
            ai_status = {"ran": False, "reason": "النموذج المحلي غير متاح أو لم يُرجع نتيجة صالحة؛ ظهرت فحوص الكود فقط."}
    elif use_ai:
        ai_status = {"ran": False, "reason": "لا يوجد مشروع مذكرة لمراجعته بالنموذج."}
    return _pr.build_report(result, ai_notes, ai_status, drafting_memory_rules())
