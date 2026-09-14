"""
هسته‌ی اتصال به مدل زبانی + حلقه‌ی Tool Calling.

نکته‌ی مهم: چون از GapGPT استفاده می‌کنیم (یه gateway که فرمت استاندارد
OpenAI Chat Completions رو ارائه می‌ده، حتی برای مدل‌های Claude)، اینجا از
کتابخونه‌ی `openai` استفاده می‌کنیم، نه `anthropic` — فقط base_url رو به
سمت GapGPT اشاره می‌دیم. اگه بعداً خواستی مستقیم از API رسمی Anthropic
استفاده کنی، باید این فایل رو به SDK رسمی anthropic برگردونی.

منطق حلقه: مدل رو با سوال پزشک و تعریف ۳ ابزار صدا می‌زنیم. اگه مدل خواست
ابزاری رو اجرا کنه (tool_calls)، خودمون (نه مدل) واقعاً API رو fetch
می‌کنیم و نتیجه رو به‌عنوان یه پیام با role="tool" برمی‌گردونیم. این حلقه
تا وقتی ادامه داره که مدل دیگه درخواست ابزار نده و پاسخ نهایی متنی بده.
"""
import json

from openai import AsyncOpenAI

from app.config import settings, SYSTEM_PROMPT
from app.tools import pubmed, clinical_trials, openfda

# تعریف خام ابزارها (فرمت ساده‌ی name/description/input_schema)
RAW_TOOLS = [
    pubmed.TOOL_DEFINITION,
    clinical_trials.TOOL_DEFINITION,
    openfda.TOOL_DEFINITION,
]

# نگاشت اسم ابزار به تابع واقعی اجراکننده‌ش
TOOL_EXECUTORS = {
    "search_pubmed": pubmed.search_pubmed,
    "search_clinical_trials": clinical_trials.search_clinical_trials,
    "search_drug_safety": openfda.search_drug_safety,
}

MAX_TOOL_ROUNDS = 5  # جلوگیری از حلقه‌ی بی‌نهایت


def _to_openai_tool(raw: dict) -> dict:
    """تبدیل تعریف ساده‌ی ابزار به ساختاری که OpenAI Chat Completions API انتظار داره."""
    return {
        "type": "function",
        "function": {
            "name": raw["name"],
            "description": raw["description"],
            "parameters": raw["input_schema"],
        },
    }


TOOLS = [_to_openai_tool(t) for t in RAW_TOOLS]


def _get_client() -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
    )


async def ask(question: str) -> dict:
    """
    نقطه‌ی ورود اصلی: سوال پزشک رو می‌گیره، حلقه‌ی tool calling رو اجرا می‌کنه،
    و متن پاسخ نهایی + لیست منابعی که واقعاً استفاده شدن رو برمی‌گردونه.
    """
    client = _get_client()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    collected_sources: list[dict] = []

    for _ in range(MAX_TOOL_ROUNDS):
        response = await client.chat.completions.create(
            model=settings.llm_model,
            messages=messages,
            tools=TOOLS,
            max_tokens=3000,
        )
        message = response.choices[0].message

        # اگه مدل دیگه درخواست ابزار نداد، پاسخ نهایی رو برگردون
        if not message.tool_calls:
            return {"summary": message.content or "", "sources": collected_sources}

        # پیام مدل (شامل درخواست‌های ابزار) رو به تاریخچه اضافه می‌کنیم
        messages.append({
            "role": "assistant",
            "content": message.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in message.tool_calls
            ],
        })

        # هر ابزار درخواست‌شده رو واقعاً اجرا می‌کنیم
        for tc in message.tool_calls:
            tool_name = tc.function.name
            try:
                tool_input = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                tool_input = {}

            executor = TOOL_EXECUTORS.get(tool_name)
            if executor is None:
                output = {"error": f"ابزار ناشناخته: {tool_name}"}
            else:
                try:
                    output = await executor(**tool_input)
                except Exception as exc:  # noqa: BLE001
                    output = {"error": str(exc)}

            collected_sources.extend(_extract_sources(tool_name, output))

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(output, ensure_ascii=False),
            })

    # اگه بعد از MAX_TOOL_ROUNDS هنوز تموم نشده، خروج امن
    return {
        "summary": "متاسفانه پاسخ در تعداد مجاز تلاش‌ها تکمیل نشد. لطفاً سوال را ساده‌تر مطرح کنید.",
        "sources": collected_sources,
    }


def _extract_sources(tool_name: str, output) -> list[dict]:
    """نتیجه‌ی خام هر ابزار رو به فرمت ساده‌ی Source تبدیل می‌کنه."""
    sources = []

    if tool_name == "search_pubmed" and isinstance(output, list):
        for item in output:
            sources.append({
                "type": "pubmed",
                "id": item.get("pmid", ""),
                "title": item.get("title", ""),
                "url": item.get("url", ""),
            })

    elif tool_name == "search_clinical_trials" and isinstance(output, list):
        for item in output:
            acronym = item.get("acronym", "")
            title = item.get("title", "")
            display_title = f"{acronym} — {title}" if acronym else title
            sources.append({
                "type": "clinical_trial",
                "id": item.get("nct_id", ""),
                "title": display_title,
                "url": item.get("url", ""),
                "extra": f"فاز: {item.get('phase')} | وضعیت: {item.get('status')}",
            })

    elif tool_name == "search_drug_safety" and isinstance(output, dict):
        for item in output.get("results", []):
            sources.append({
                "type": "fda",
                "id": item.get("generic_name", ""),
                "title": item.get("brand_name", ""),
                "url": "https://www.fda.gov/",
            })

    return sources
