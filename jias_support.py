"""Small support helpers split out of main.py: Arabic reason texts and a Python 3.10 compatible timeout."""
import asyncio

_REASON_AR = {
    "connection": "محرك الذكاء المحلي (Ollama) غير مشغّل. شغّله ثم أعد المحاولة",
    "timeout": "استغرق التحليل وقتًا أطول من المسموح",
    "busy": "المحرك المحلي مشغول بمهمة أخرى",
    "context_budget": "النص أطول من قدرة النموذج الحالي",
    "incomplete_or_invalid_response": "رد النموذج غير مكتمل أو غير صالح",
    "transport_or_shape": "رد غير متوقع من المحرك المحلي",
}
_STAGE_AR = {"facts": "استخراج الوقائع", "evidence": "تصنيف الأدلة", "synthesis": "الصياغة", "issues": "المسائل", "draft": "المسودة"}


class _AsyncTimeoutCompat:
    """asyncio.timeout() exists only on Python 3.11+. This keeps Python 3.10 (common on Linux) working."""
    def __init__(self, seconds):
        self.seconds = seconds; self._task = None; self._handle = None; self._fired = False
    async def __aenter__(self):
        self._task = asyncio.current_task()
        self._handle = asyncio.get_running_loop().call_later(self.seconds, self._fire)
        return self
    def _fire(self):
        self._fired = True
        if self._task: self._task.cancel()
    async def __aexit__(self, exc_type, exc, tb):
        if self._handle: self._handle.cancel()
        if self._fired and exc_type is asyncio.CancelledError:
            raise asyncio.TimeoutError()
        return False

def _async_timeout(seconds):
    return asyncio.timeout(seconds) if hasattr(asyncio, "timeout") else _AsyncTimeoutCompat(seconds)

