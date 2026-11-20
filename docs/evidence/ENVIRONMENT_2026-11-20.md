# تقرير البيئة الفعلية

تاريخ الرصد: 20 نوفمبر 2026، بتوقيت المستخدم Asia/Jerusalem.

## المشروع الحالي

المجلد: `/home/win11/MenuAR-AI` داخل Ubuntu على WSL2.
Remote: `https://github.com/Ayham823/MenuAR-AI.git`.
الفرع عند الفحص: main مرتبط بـorigin/main، دون تغييرات محلية.
Commit الأساس: `43e57e2`، برسالة `chore: initialize MenuAR AI project`.

الملفات المتتبعة الأولية: README و.gitignore وCPU smoke test واختباره، مع
شرح مجاور لكل منهما. لم نجد AGENTS.md في المسارات الأصلية المفحوصة أو
المشروع. لا نستنتج من ذلك وجود اعتماد أكاديمي أو اكتمال مرحلة تدريب.

## البرامج والموارد

| العنصر | النتيجة المرصودة |
|---|---|
| Python داخل .venv | 3.12.3 |
| pip | 26.3 |
| PyTorch | 2.15.0+cpu |
| torch.cuda.is_available() | False |
| torch.version.cuda | None |
| pytest | 9.2.0 |
| Node داخل Ubuntu | v18.19.1 |
| npm داخل Ubuntu | 9.2.0 |
| Git على Windows | 2.50.0.windows.1 |
| GPU التي كشفها Windows CIM | Intel Iris Xe Graphics |
| CPU | Intel Core i7-1255U |
| RAM المرئية لـWSL | نحو 7.6 GiB، وSwap نحو 2 GiB |
| مساحة قرص C الحرة وقت الرصد | 83,564,335,104 بايت، نحو 77.8 GiB |
| مساحة Linux الافتراضية المعلنة | نحو 887 GiB حرة؛ لا تعادل مساحة القرص المضيف |
| Docker CLI على Windows | 29.6.1 |
| Docker daemon | تعذر الاتصال بمحرك Docker Desktop وقت الرصد |

يوجد /dev/dxg في WSL، لكن لم يظهر nvidia-smi. لم تظهر بطاقة NVIDIA في
تعداد GPU عبر Windows. البيئة الحالية صالحة لأعمال التأسيس والاختبارات
على CPU؛ جدوى تدريب النموذج المرشح على هذا الجهاز غير مثبتة. اختيار
عتاد آخر أو مسار مختلف قرار مفتوح، ولا توجد موارد مدفوعة جرى تفعيلها.

تحتاج بيئة Frontend لاحقًا إلى اختيار نسخة Node مطابقة لإصدار Next.js
المعتمد؛ لم يبدأ إنشاء التطبيق ولم نعتمد توافق Node الحالي معه.

## الاختبار الموجود قبل التعديل

```text
.venv/bin/python -m pytest -q
1 passed
```

اختبار scalar autograd: Gradient=6.0 والوزن بعد التحديث نحو 2.4.
هذا ليس اختبار Image-to-3D أو Optimizer/Checkpoint/Resume لنموذج حقيقي.

اللقطة الدقيقة لحزم Python موجودة في python-freeze-2026-11-20.txt بعد
جمعها من البيئة. نتائج ملفات التأسيس الجديدة تسجل في FOUNDATION_VALIDATION
بشكل مستقل. لم ننفذ inference، ولم ننزل Dataset أو أوزانًا، ولم نشغّل GPU.
