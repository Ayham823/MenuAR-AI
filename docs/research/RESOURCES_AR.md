# سجل النماذج والبيانات والموارد

الحالة: مرشحات للمراجعة، وليست موافقات استخدام أو التزامًا بنموذج نهائي.

| المورد | المصدر الأولي | المطلوب قبل الاعتماد |
|---|---|---|
| Pixal3D | https://github.com/TencentARC/Pixal3D | اختيار main/paper وCommit ووزن ومرحلة، وفحص تراخيصها ومتطلبات البيانات والتدريب |
| InstantMesh | https://github.com/TencentARC/InstantMesh | فحص مرحلة التدريب والبيانات المطلوبة وذاكرة Pilot وتراخيص التبعيات والأوزان |
| TripoSR | https://github.com/VAST-AI-Research/TripoSR | مرجع inference محتمل؛ لا نفترض بروتوكول تدريب مكافئ |
| MetaFood3D | https://arxiv.org/abs/2409.01966 | الوصول الفعلي للملفات وإصدارها وحقوقها وCamera/Texture وتوافقها مع DataLoader |
| عرض AR | https://modelviewer.dev/examples/augmentedreality/ | اختبار GLB وQuick Look/Scene Viewer/WebXR وHTTPS وFallback |

تاريخ مراجعة الخطة: 2026-11-20. فُحص سابقًا README الرسمي لـPixal3D
وInstantMesh، لكن لم تنزل أوزان أو تثبت متطلبات أو تفحص تراخيص كل أصل.
يجب حفظ License وCommit وHash عند الاعتماد، وعدم مساواة ترخيص الورقة
بترخيص Dataset أو ترخيص مستودع الكود بترخيص جميع الأوزان والتبعيات.

العتاد المثبت حاليًا: بيئة WSL بذاكرة نحو 7.6 GiB وtorch CPU.
ظهور /dev/dxg لا يكفي لإثبات CUDA أو VRAM. طراز GPU غير محسوم.
مساحة Linux المعلنة افتراضية؛ مساحة قرص Windows الفعلية وقت الفحص نحو
78 GiB فقط، لذا لا نعتمد 887 GiB كمساحة تنزيل حقيقية متاحة.

نملأ قبل أي تشغيل مدفوع: مزود GPU، VRAM، سعر الساعة، ساعات Pilot، سقف
التكلفة، حجم البيانات والأوزان وCheckpoints، وسياسة النسخ الاحتياطي.

أكد المستخدم عدم توفر GPU آخر حاليًا. نكمل دراسة البيانات والكود على CPU
ونراجع مسار التدريب قبل أي التزام بموارد. راجع ADR 0002.
