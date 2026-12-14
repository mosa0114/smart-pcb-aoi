# نشر واستخدام منصة Smart PCB AOI عبر GitHub Pages

هذا الدليل يشرح بالتفصيل كيفية نشر الموقع على **GitHub Pages** مجاناً خلال دقائق، وكيفية استخدام جميع صفحاته (مع خيارين: الوضع المباشر في المتصفح بدون سيرفر، أو ربطه بخادم FastAPI/OpenCV محلي أو سحابي).

---

## 1. خطوات النشر على GitHub Pages (مرة واحدة فقط)

### الخطوة 1: إنشاء مستودع جديد على GitHub
1. افتح [github.com/new](https://github.com/new).
2. اختر اسماً للمستودع (مثلاً: `smart-pcb-aoi`)، واجعله **Public** (مطلوب لـ GitHub Pages المجاني).
3. اضغط **Create repository** (بدون إضافة README لأن المشروع جاهز محلياً).

### الخطوة 2: رفع المشروع من جهازك (PowerShell)
```powershell
cd c:\Users\rfgrt\Downloads\Smart_PCB_AOI_Platform_complete\Smart_PCB_AOI_Platform

git add .
git commit -m "Deploy Smart PCB AOI v3.0 multi-page platform with GitHub Pages"
git remote add origin https://github.com/<USERNAME>/<REPO>.git
git push -u origin main
```

> **ملاحظة حول حجم مجلد `data/DeepPCB-master`:** إذا أردت رفع المشروع بسرعة بدون الـ 1500 صورة الكاملة للبيانات، يمكنك إضافة `data/DeepPCB-master/` إلى `.gitignore` (مع الإبقاء على `data/case44000012/` و`data/ablation/` و`aoi-dashboard/public/`، لأنها تكفي تماماً لعمل GitHub Pages وكل العروض!).

### الخطوة 3: تفعيل GitHub Pages
1. داخل مستودعك على GitHub، افتح **Settings → Pages**.
2. تحت **Build and deployment → Source** اختر **`GitHub Actions`** (وليس Deploy from a branch).
3. افتح تبويب **Actions** — سيعمل الـ workflow [`Deploy Smart PCB AOI to GitHub Pages`](../.github/workflows/pages.yml) تلقائياً، وخلال ~60 ثانية سيظهر رابط موقعك المباشر:
   ```text
   https://<USERNAME>.github.io/<REPO>/
   ```

---

## 2. صفحات الموقع وشرحها

| الصفحة | الرابط | الوظيفة |
|---|---|---|
| **الرئيسية (Overview)** | `/` | نظرة عامة على المنصة ومؤشرات الأداء وبطاقات الدخول السريع |
| **التطبيق الفعلي (Live Inspection)** | `/inspect/` | حقلان لرفع الصورة الأصلية (KiCad/Reference) وصورة النتيجة (Result) مع معاينة فورية، مقارنة بدون تخزين في قاعدة البيانات، وتنزيل CSV |
| **دراسة الحالة والمثالين والخطوات** | `/case-study/` | مثال DeepPCB 44000012 (10 مراحل + Figure 9) + مثال لوحة KiCad الصفراء (6 فئات عيوب) + نتائج الـ 500 صورة |
| **شرح المنصة والمنهجية** | `/method/` | شرح المراحل الـ 10، المحاذاة المنظورية (SIFT/Homography + 4-Corner Quad)، الفئات الست، وتكامل CNC/GRBL |

---

## 3. كيف يعمل التطبيق الفعلي (`/inspect/`) على GitHub Pages؟

لأن GitHub Pages يستضيف ملفات ثابتة (HTML/JS/CSS) فقط ولا يشغّل بايثون على خوادمه، صمّمنا صفحة `/inspect/` لتعمل **بوضعين ذكيين تلقائياً**:

1. **الوضع التلقائي في المتصفح (Browser Preview — يعمل فوراً بدون أي سيرفر):**
   - بمجرد فتح رابط GitHub Pages ورفع الصورتين (أو الضغط على `Load KiCad Demo` / `Load DeepPCB Demo`)، يعمل محرك HTML5 Canvas داخل متصفحك مباشرةً بدون إرسال الصور لأي سيرفر وبدون قاعدة بيانات، ويعرض الفرق الاتجاهي ومربعات العيوب وCSV!
2. **الوضع الكامل مع محرك Python OpenCV (SIFT/Homography + 6 فئات طوبولوجية):**
   - **خيار أ (محلياً مع صفحة GitHub Pages):** شغّل السيرفر على جهازك (`uvicorn api.main:app --host 127.0.0.1 --port 8000`)، ثم في شريط **`Connect API`** أعلى صفحة `/inspect/` اكتب `http://127.0.0.1:8000` واضغط `Connect API` (CORS مفعّل تلقائياً!).
   - **خيار ب (سحابي مجاني عبر Docker):** انشر الـ [`Dockerfile`](../Dockerfile) المرفق على **Render** أو **Hugging Face Spaces** أو **Railway**، ثم أضف رابط السيرفر كمتغير باسم `AOI_API_URL` في `GitHub Repo → Settings → Secrets and variables → Actions → Variables` ليرتبط موقع GitHub Pages به تلقائياً لجميع المستخدمين!
