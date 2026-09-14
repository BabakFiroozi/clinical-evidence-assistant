# دستیار شواهد بالینی (Clinical Evidence Assistant) — نسخه اولیه

بک‌اند FastAPI که سوال بالینی پزشک رو می‌گیره، با Tool Calling مدل Claude به سه
منبع رسمی رایگان وصل می‌شه (PubMed، ClinicalTrials.gov، openFDA)، و یه خلاصه‌ی
مستند با ارجاع به منابع واقعی برمی‌گردونه.

## نصب

```bash
python -m venv venv
source venv/bin/activate  # یا venv\Scripts\activate در ویندوز
pip install -r requirements.txt
cp .env.example .env
# .env رو باز کن و ANTHROPIC_API_KEY رو پر کن
# اگه از یه gateway/پروکسی استفاده می‌کنی (مثل GapGPT)، ANTHROPIC_BASE_URL رو هم ست کن
```

## اجرا

```bash
uvicorn app.main:app --reload
```

سرور روی `http://localhost:8000` بالا میاد. مستندات تعاملی: `http://localhost:8000/docs`

## تست سریع

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "آخرین کارآزمایی‌های فاز ۳ روی ایمونوتراپی سرطان ریه چیست؟"}'
```

## ساختار

- `app/tools/pubmed.py` — جست‌وجوی مقالات علمی (NCBI E-utilities)
- `app/tools/clinical_trials.py` — جست‌وجوی کارآزمایی‌های بالینی (ClinicalTrials.gov API v2)
- `app/tools/openfda.py` — اطلاعات ایمنی دارو (openFDA)
- `app/llm/client.py` — حلقه‌ی Tool Calling؛ اینجا مدل تصمیم می‌گیره کدوم ابزار لازمه
- `app/config.py` — تنظیمات + System Prompt (گاردریل اصلی: فقط شواهد، نه تشخیص/تجویز)
- `app/main.py` — endpoint اصلی `/ask`

## فرانت‌اند

یه صفحه‌ی ساده‌ی HTML/CSS/JS خالص (بدون فریم‌ورک) تو `frontend/index.html` هست —
فرم سوال + نمایش خلاصه + کارت‌های منبع (هرکدوم با یه نوار رنگی برای نوع منبع:
PubMed / ClinicalTrials / FDA). کافیه بک‌اند رو با `uvicorn` بالا بیاری، بعد
فایل `frontend/index.html` رو مستقیم تو مرورگر باز کنی (یا با یه static server
ساده مثل `python -m http.server` تو پوشه‌ی frontend سرو کنی).

اگه بک‌اند رو روی آدرس دیگه‌ای غیر از `localhost:8000` اجرا می‌کنی، مقدار
`API_BASE` رو بالای تگ `<script>` در `index.html` عوض کن.

## نکات مهم پیش از استفاده واقعی

1. **این یک محصول پزشکی نهایی نیست** — یک اسکلت فنی MVP برای تست مفهوم (proof of concept) است.
2. سه تا ابزار فعلی همگی رایگان و بدون کلید کار می‌کنن، ولی openFDA و PubMed برای حجم بالا rate-limit دارن.
3. System prompt در `config.py` گاردریل اصلیه — قبل از هر تست واقعی با پزشک، حتماً با چند سناریوی حساس (مثل سوالات تشخیصی مستقیم) تستش کن تا مطمئن بشی مدل درست امتناع می‌کنه.
4. برای استقرار واقعی: باید HTTPS، احراز هویت پزشک، rate limiting در سطح API خودت، و لاگ‌گیری برای پاسخگویی اضافه بشه.
