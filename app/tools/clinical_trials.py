"""
ابزار جست‌وجوی ClinicalTrials.gov API v2 (رایگان، بدون نیاز به کلید).
مستندات: https://clinicaltrials.gov/data-api/api
"""
import httpx

from app.config import settings

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"


async def search_clinical_trials(
    condition: str,
    phase: str | None = None,
    status: str | None = None,
    max_results: int = 5,
) -> list[dict]:
    """
    جست‌وجوی کارآزمایی‌های بالینی بر اساس بیماری/درمان، با فیلتر اختیاری فاز و وضعیت.
    phase مثلاً: "PHASE3" | status مثلاً: "RECRUITING", "COMPLETED"
    """
    max_results = max_results or settings.max_results_default

    params = {
        "query.cond": condition,
        "pageSize": max_results,
        "format": "json",
    }
    filters = []
    if phase:
        filters.append(f"AREA[Phase]{phase}")
    if status:
        filters.append(f"AREA[OverallStatus]{status}")
    if filters:
        params["filter.advanced"] = " AND ".join(filters)

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(BASE_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    trials = []
    for study in data.get("studies", []):
        protocol = study.get("protocolSection", {})
        identification = protocol.get("identificationModule", {})
        status_module = protocol.get("statusModule", {})
        design_module = protocol.get("designModule", {})

        nct_id = identification.get("nctId", "")
        acronym = identification.get("acronym", "")
        official_title = identification.get("officialTitle", "")
        trials.append({
            "nct_id": nct_id,
            "acronym": acronym,  # اسم مستعار کارآزمایی، مثلاً "LIBRETTO-432" — اگه ثبت نشده باشه خالیه
            "title": identification.get("briefTitle", ""),
            "official_title": official_title,
            "status": status_module.get("overallStatus", ""),
            "phase": ", ".join(design_module.get("phases", [])) or "نامشخص",
            "url": f"https://clinicaltrials.gov/study/{nct_id}",
        })

    return trials


# ==== تعریف ابزار برای Tool Calling مدل ====
TOOL_DEFINITION = {
    "name": "search_clinical_trials",
    "description": (
        "جست‌وجو در ClinicalTrials.gov برای یافتن کارآزمایی‌های بالینی مرتبط با یک بیماری یا درمان. "
        "برای سوالات مربوط به کارآزمایی‌های در حال انجام، فاز تحقیق، یا وضعیت مطالعات استفاده کن. "
        "خروجی هر کارآزمایی، در صورت وجود، فیلد 'acronym' (اسم مستعار رایج مثل LIBRETTO-432) رو هم "
        "داره — اگه این مقدار خالی نبود، حتماً همون اسم رو تو پاسخت به‌جای فقط NCT number بیار، "
        "چون پزشکان معمولاً کارآزمایی‌ها رو با همین اسم می‌شناسن."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "condition": {
                "type": "string",
                "description": "نام بیماری یا وضعیت بالینی به انگلیسی (مثلاً 'lung cancer', 'type 2 diabetes')",
            },
            "phase": {
                "type": "string",
                "description": "فیلتر فاز کارآزمایی (اختیاری): PHASE1, PHASE2, PHASE3, PHASE4",
            },
            "status": {
                "type": "string",
                "description": "فیلتر وضعیت (اختیاری): RECRUITING, COMPLETED, ACTIVE_NOT_RECRUITING",
            },
            "max_results": {
                "type": "integer",
                "description": "حداکثر تعداد نتایج (پیش‌فرض ۵)",
                "default": 5,
            },
        },
        "required": ["condition"],
    },
}
