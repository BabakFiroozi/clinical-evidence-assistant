from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.llm.client import ask
from app.models.schemas import AskRequest, AskResponse, Source
from app.tools import pubmed, clinical_trials, openfda

app = FastAPI(title="Clinical Evidence Assistant", version="0.1.0")

# برای توسعه محلی؛ در پروداکشن این رو محدود کن به دامنه‌ی فرانت‌اندت
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
async def ask_endpoint(request: AskRequest):
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="سوال نمی‌تواند خالی باشد.")

    try:
        result = await ask(request.question)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"خطا در پردازش: {exc}") from exc

    sources = [Source(**s) for s in result["sources"]]
    return AskResponse(summary=result["summary"], sources=sources)


# ==== Endpointهای تست ابزارها (بدون نیاز به کلید LLM) ====
# اینا مستقیم به PubMed/ClinicalTrials/FDA وصل می‌شن، بدون رد شدن از مدل زبانی.
# فقط برای تست اتصال و درستی کد ابزارها؛ در پروداکشن لازم نیست.

@app.get("/tools/pubmed")
async def test_pubmed(query: str, max_results: int = 5):
    try:
        return await pubmed.search_pubmed(query, max_results)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"خطا در اتصال به PubMed: {exc}") from exc


@app.get("/tools/clinical-trials")
async def test_clinical_trials(condition: str, phase: str | None = None, status: str | None = None, max_results: int = 5):
    try:
        return await clinical_trials.search_clinical_trials(condition, phase, status, max_results)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"خطا در اتصال به ClinicalTrials.gov: {exc}") from exc


@app.get("/tools/drug-safety")
async def test_drug_safety(drug_name: str):
    try:
        return await openfda.search_drug_safety(drug_name)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"خطا در اتصال به openFDA: {exc}") from exc


# ==== سرو کردن فرانت‌اند از همین سرور ====
# باید آخرین چیزی باشه که mount می‌شه، چون به‌عنوان یه catch-all عمل می‌کنه —
# هر مسیری که با endpointهای بالا مچ نشه، از پوشه‌ی frontend سرو می‌شه.
# این‌جوری با یه آدرس (مثلاً https://your-app.onrender.com) هم بک‌اند و هم
# فرانت‌اند در دسترسن، بدون نیاز به دو سرور یا دو دامنه‌ی جدا.
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
