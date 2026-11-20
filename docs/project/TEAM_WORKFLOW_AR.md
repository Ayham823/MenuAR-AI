# خطة التنفيذ لشخصين مع تقليل الانتظار

هذه الخطة تحل محل توزيع التنفيذ السابق على ثلاثة أشخاص. تبقى A/B/C/ALL
تصنيفات اختصاص في المرجع وIssues، ولا تمثل عدد المنفذين. المسؤولية الجارية
عن العمل هي P1 وP2 وفق execution_role في backlog وفهرس المسؤوليات أدناه.
لم تحدد الأسماء أو الحسابات. المراجع الأصلية تحفظ تاريخ الخطة دون تعديل.

## P1 البيانات والنموذج وFAAR

يمتلك البيانات والتراخيص وManifest وSplits وpreprocessing والكاميرات
والرندرات الأساسية، ثم Model Adapter وinference والتدريب العادي وFAAR
وCheckpoints. يعمل عبر CLI ومجلدات ملفات، فلا يعتمد على Frontend أو API.

مراحله المستقلة:
1. فحص النماذج والحقوق وتجهيز عينة البيانات وعقد الملفات.
2. Manifest وHashes وSplits وتدقيق التسرب وتجهيز الصور والرندرات.
3. DataLoader وDifficulty/Sampler واختباراته ببيانات صغيرة على CPU.
4. اختبار النموذج الحقيقي عندما يتاح مسار حوسبة مثبت، ثم Pilot والتدريب.
5. تسليم النموذج وإعداداته ونتائج inference وأدلة إعادة التشغيل.

## P2 المنصة والتقييم المستقل

يمتلك Backend وDatabase وQueue وWorker وStorage وFrontend وGLB وQR/AR
وCI، إضافة إلى محرك التقييم والمقارنات والإحصاء والتقييم النهائي. يبدأ
بصور ومجسمات fixtures مرخصة وMock Provider واضح؛ لا ينتظر تدريب النموذج.

مراحله المستقلة:
1. عقود API وحالات Job وقاعدة البيانات ومزود Mock.
2. Upload ثم Worker ثم GLB ثم Preview ثم Approval ثم QR Viewer.
3. الصلاحيات وRetry والفشل واختبارات E2E واختبار هاتف مبكر.
4. محرك تقييم مستقل على fixtures ذات نتائج متوقعة، وإخراج CSV وتقارير.
5. تبديل Mock بالمزود الحقيقي ثم تشغيل المقارنات النهائية وفق البروتوكول.

## نقاط الربط الضرورية

اتفاق قصير في البداية على نسخة v0 من العقد، ومراجعة بحثية عند G2/G3.
بعد ذلك يعمل الطرفان بشكل مستقل حتى تسليم مجسم حقيقي صالح للاستبدال بالمحاكاة.
لا تتغير قواعد Test أو حقوق البيانات أو شروط العبور لتسهيل التوازي.

عقد inference:
`generate(input_path, output_dir, config_path) -> result.json`

```json
{
  "schema_version": "0.1",
  "status": "succeeded",
  "model_path": "model.glb",
  "elapsed_seconds": 1.0,
  "provider": "mock",
  "error": null
}
```

الأسماء أعلاه عقد مقترح v0 وليست API منفذة. model_path نسبي إلى output_dir.
يسجل الفشل status=failed وerror مع model_path=null. تميّز المحاكاة بالـprovider
ولا تقدم كدليل inference. يتفق الطرفان على image formats وحدود الحجم
والوحدات والمحاور وGLB والخامات ومهلة التنفيذ قبل كتابة المزودين.

عقد التقييم ملف Manifest يحوي object_id وsplit وcategory وprediction_path
وreference_path وcamera_metadata وmask_path وunits وhashes. يثبت seed
وسياسة الكاميرا والمحاذاة والمقياس وتجميع النتيجة حسب المجسم قبل المقارنة.
ينشئ P2 fixtures لهذا العقد؛ يستبدل P1 الملفات ببيانات حقيقية لاحقًا.

## قواعد تمنع كثرة التبعيات

- يملك P1 مجلدات ai/data وai/preprocessing وai/models وai/train وai/faar
  وأدوات إعداد الرندرات. يملك P2 ai/evaluation وbackend وfrontend وinfra
  وأدوات المنصة وCI. يتفقان مبكرًا على شكل الملفات المشتركة.
- لا يغيّر طرف العقد دون إصدار وتحديث fixture واختبار توافق ومراجعة الآخر.
- لا ينتظر P1 لوحة تحكم لتشغيل تجربة، ولا ينتظر P2 نموذجًا لبناء المنصة.
- مراجعة الزميل تكون عند مخرجات المرحلة، ويمكن مواصلة العمل اللاحق على الفرع.
  النتائج المقفلة والنشر والدمج تبقى مشروطة بالمراجعة المطلوبة.
- لكل مهمة قائد واحد بحسب P1/P2، والآخر مراجع. مهام ALL موزعة بقيادة واحدة
  لتفادي ضياع المسؤولية، مع بقاء القرار المطلوب مشتركًا.
- GitHub Issues هو سجل الحالة؛ CSV لقطة توزيع وتقديرات. لا توجد إسنادات
  شخصية حتى تتوفر الحسابات. راجع مهمتي تنسيق P1 وP2 المرتبطتين من Issue #1.

## الأسبوع الأول

P1: فحص الحقوق والوصول، Dataset manifest صغير، Splits وتدقيق الهوية،
ثم preprocessing واختبارات DataLoader على CPU.
P2: Mock Provider وJob states وعقد API، ثم مسار Upload إلى Preview بملف GLB
تجريبي، ويبدأ اختبارات الفشل والتقييم fixtures.
جلسة مشتركة أولية لتثبيت العقد؛ عرض مستقل في نهاية الأسبوع لكل مسار.

## الموارد والمدة

لا يوجد GPU آخر حسب آخر رد للمستخدم. أعمال البيانات والخوارزمية التجريبية
والمنصة وfixtures قابلة للتقدم على CPU؛ جدوى النموذج الحقيقي غير مثبتة.
عائق الحوسبة خاص بمراحل النموذج، ولا يوقف بناء المنصة أو أدوات التقييم.

يبقى تقدير الجهد 749 ساعة لأن تغيير عدد المنفذين لا يخفض حجم العمل تلقائيًا.
مع شخصين و19 أسبوعًا واحتياطي قدرة 20% يحتاج النطاق الكامل إلى نحو 25 ساعة
أسبوعيًا لكل شخص. إذا المتاح 16 ساعة أسبوعيًا للشخص، فالنطاق الكامل يحتاج
نحو 30 أسبوعًا؛ يعاد تقدير موعد مارس 2027 أو تقليل النطاق مع المشرف.
أولوية التنفيذ للبحث الأساسي والـDemo الأدنى، ثم P1 كأولوية مصدرية عند توفر
القدرة؛ execution_role=P1 يعني الشخص الأول ولا يساوي priority:P1.

## توزيع الساعات

| المنفذ | المهام | الساعات |
|---|---:|---:|
| P1 | 62 | 375 |
| P2 | 63 | 374 |

## فهرس المسؤولية لكل المهام

| المهمة | قائد التنفيذ | الاختصاص الأصلي |
|---|---|---|
| [G0-01](https://github.com/Ayham823/MenuAR-AI/issues/2) | P1 | ALL |
| [G0-02](https://github.com/Ayham823/MenuAR-AI/issues/3) | P1 | ALL |
| [G0-03](https://github.com/Ayham823/MenuAR-AI/issues/4) | P1 | A |
| [G0-04](https://github.com/Ayham823/MenuAR-AI/issues/5) | P2 | C |
| [G0-05](https://github.com/Ayham823/MenuAR-AI/issues/6) | P2 | C |
| [G0-06](https://github.com/Ayham823/MenuAR-AI/issues/7) | P2 | C |
| [G0-07](https://github.com/Ayham823/MenuAR-AI/issues/8) | P2 | C |
| [G0-08](https://github.com/Ayham823/MenuAR-AI/issues/9) | P1 | ALL |
| [G0-09](https://github.com/Ayham823/MenuAR-AI/issues/10) | P1 | ALL |
| [G0-10](https://github.com/Ayham823/MenuAR-AI/issues/11) | P1 | ALL |
| [G0-11](https://github.com/Ayham823/MenuAR-AI/issues/12) | P2 | C |
| [G0-12](https://github.com/Ayham823/MenuAR-AI/issues/13) | P1 | B |
| [G0-13](https://github.com/Ayham823/MenuAR-AI/issues/14) | P1 | A |
| [G0-14](https://github.com/Ayham823/MenuAR-AI/issues/15) | P1 | A |
| [G0-15](https://github.com/Ayham823/MenuAR-AI/issues/16) | P2 | C |
| [G0-16](https://github.com/Ayham823/MenuAR-AI/issues/17) | P2 | C |
| [G0-17](https://github.com/Ayham823/MenuAR-AI/issues/18) | P1 | ALL |
| [G0-18](https://github.com/Ayham823/MenuAR-AI/issues/19) | P2 | ALL |
| [G1-01](https://github.com/Ayham823/MenuAR-AI/issues/20) | P1 | B |
| [G1-02](https://github.com/Ayham823/MenuAR-AI/issues/21) | P1 | B |
| [G1-03](https://github.com/Ayham823/MenuAR-AI/issues/22) | P1 | A |
| [G1-04](https://github.com/Ayham823/MenuAR-AI/issues/23) | P1 | A |
| [G1-05](https://github.com/Ayham823/MenuAR-AI/issues/24) | P1 | A |
| [G1-06](https://github.com/Ayham823/MenuAR-AI/issues/25) | P1 | B |
| [G1-07](https://github.com/Ayham823/MenuAR-AI/issues/26) | P1 | A |
| [G1-08](https://github.com/Ayham823/MenuAR-AI/issues/27) | P1 | A |
| [G1-09](https://github.com/Ayham823/MenuAR-AI/issues/28) | P1 | A |
| [G1-10](https://github.com/Ayham823/MenuAR-AI/issues/29) | P1 | A |
| [G1-11](https://github.com/Ayham823/MenuAR-AI/issues/30) | P1 | A |
| [G1-12](https://github.com/Ayham823/MenuAR-AI/issues/31) | P2 | C |
| [G1-13](https://github.com/Ayham823/MenuAR-AI/issues/32) | P1 | ALL |
| [G1-14](https://github.com/Ayham823/MenuAR-AI/issues/33) | P2 | ALL |
| [G1-15](https://github.com/Ayham823/MenuAR-AI/issues/34) | P1 | ALL |
| [G2-01](https://github.com/Ayham823/MenuAR-AI/issues/35) | P2 | ALL |
| [G2-02](https://github.com/Ayham823/MenuAR-AI/issues/36) | P1 | A |
| [G2-03](https://github.com/Ayham823/MenuAR-AI/issues/37) | P1 | B |
| [G2-04](https://github.com/Ayham823/MenuAR-AI/issues/38) | P1 | B |
| [G2-05](https://github.com/Ayham823/MenuAR-AI/issues/39) | P1 | B |
| [G2-06](https://github.com/Ayham823/MenuAR-AI/issues/40) | P1 | B |
| [G2-07](https://github.com/Ayham823/MenuAR-AI/issues/41) | P1 | A |
| [G2-08](https://github.com/Ayham823/MenuAR-AI/issues/42) | P1 | B |
| [G2-09](https://github.com/Ayham823/MenuAR-AI/issues/43) | P2 | B |
| [G2-10](https://github.com/Ayham823/MenuAR-AI/issues/44) | P2 | B |
| [G2-11](https://github.com/Ayham823/MenuAR-AI/issues/45) | P1 | ALL |
| [G2-12](https://github.com/Ayham823/MenuAR-AI/issues/46) | P2 | B |
| [G2-13](https://github.com/Ayham823/MenuAR-AI/issues/47) | P2 | C |
| [G2-14](https://github.com/Ayham823/MenuAR-AI/issues/48) | P2 | C |
| [G2-15](https://github.com/Ayham823/MenuAR-AI/issues/49) | P1 | A |
| [G2-16](https://github.com/Ayham823/MenuAR-AI/issues/50) | P2 | ALL |
| [G3-01](https://github.com/Ayham823/MenuAR-AI/issues/51) | P1 | B |
| [G3-02](https://github.com/Ayham823/MenuAR-AI/issues/52) | P1 | A |
| [G3-03](https://github.com/Ayham823/MenuAR-AI/issues/53) | P1 | B |
| [G3-04](https://github.com/Ayham823/MenuAR-AI/issues/54) | P1 | A |
| [G3-05](https://github.com/Ayham823/MenuAR-AI/issues/55) | P1 | A |
| [G3-06](https://github.com/Ayham823/MenuAR-AI/issues/56) | P1 | B |
| [G3-07](https://github.com/Ayham823/MenuAR-AI/issues/57) | P1 | A |
| [G3-08](https://github.com/Ayham823/MenuAR-AI/issues/58) | P1 | A |
| [G3-09](https://github.com/Ayham823/MenuAR-AI/issues/59) | P2 | B |
| [G3-10](https://github.com/Ayham823/MenuAR-AI/issues/60) | P1 | A |
| [G3-11](https://github.com/Ayham823/MenuAR-AI/issues/61) | P1 | ALL |
| [G3-12](https://github.com/Ayham823/MenuAR-AI/issues/62) | P2 | C |
| [G3-13](https://github.com/Ayham823/MenuAR-AI/issues/63) | P1 | A |
| [G3-14](https://github.com/Ayham823/MenuAR-AI/issues/64) | P2 | B |
| [G3-15](https://github.com/Ayham823/MenuAR-AI/issues/65) | P2 | ALL |
| [G3-16](https://github.com/Ayham823/MenuAR-AI/issues/66) | P1 | ALL |
| [G4-01](https://github.com/Ayham823/MenuAR-AI/issues/67) | P2 | C |
| [G4-02](https://github.com/Ayham823/MenuAR-AI/issues/68) | P2 | C |
| [G4-03](https://github.com/Ayham823/MenuAR-AI/issues/69) | P2 | C |
| [G4-04](https://github.com/Ayham823/MenuAR-AI/issues/70) | P2 | C |
| [G4-05](https://github.com/Ayham823/MenuAR-AI/issues/71) | P2 | C |
| [G4-06](https://github.com/Ayham823/MenuAR-AI/issues/72) | P2 | C |
| [G4-07](https://github.com/Ayham823/MenuAR-AI/issues/73) | P1 | B |
| [G4-08](https://github.com/Ayham823/MenuAR-AI/issues/74) | P2 | C |
| [G4-09](https://github.com/Ayham823/MenuAR-AI/issues/75) | P2 | C |
| [G4-10](https://github.com/Ayham823/MenuAR-AI/issues/76) | P2 | C |
| [G4-11](https://github.com/Ayham823/MenuAR-AI/issues/77) | P2 | C |
| [G4-12](https://github.com/Ayham823/MenuAR-AI/issues/78) | P2 | C |
| [G4-13](https://github.com/Ayham823/MenuAR-AI/issues/79) | P2 | C |
| [G4-14](https://github.com/Ayham823/MenuAR-AI/issues/80) | P1 | A |
| [G4-15](https://github.com/Ayham823/MenuAR-AI/issues/81) | P1 | A |
| [G4-16](https://github.com/Ayham823/MenuAR-AI/issues/82) | P1 | A |
| [G4-17](https://github.com/Ayham823/MenuAR-AI/issues/83) | P1 | B |
| [G4-18](https://github.com/Ayham823/MenuAR-AI/issues/84) | P2 | B |
| [G4-19](https://github.com/Ayham823/MenuAR-AI/issues/85) | P1 | A |
| [G4-20](https://github.com/Ayham823/MenuAR-AI/issues/86) | P2 | C |
| [G4-21](https://github.com/Ayham823/MenuAR-AI/issues/87) | P2 | B |
| [G4-22](https://github.com/Ayham823/MenuAR-AI/issues/88) | P2 | C |
| [G4-23](https://github.com/Ayham823/MenuAR-AI/issues/89) | P2 | C |
| [G4-24](https://github.com/Ayham823/MenuAR-AI/issues/90) | P2 | ALL |
| [G5-01](https://github.com/Ayham823/MenuAR-AI/issues/91) | P1 | ALL |
| [G5-02](https://github.com/Ayham823/MenuAR-AI/issues/92) | P2 | B |
| [G5-03](https://github.com/Ayham823/MenuAR-AI/issues/93) | P2 | B |
| [G5-04](https://github.com/Ayham823/MenuAR-AI/issues/94) | P2 | B |
| [G5-05](https://github.com/Ayham823/MenuAR-AI/issues/95) | P2 | B |
| [G5-06](https://github.com/Ayham823/MenuAR-AI/issues/96) | P2 | B |
| [G5-07](https://github.com/Ayham823/MenuAR-AI/issues/97) | P2 | B |
| [G5-08](https://github.com/Ayham823/MenuAR-AI/issues/98) | P1 | A |
| [G5-09](https://github.com/Ayham823/MenuAR-AI/issues/99) | P2 | B |
| [G5-10](https://github.com/Ayham823/MenuAR-AI/issues/100) | P2 | B |
| [G5-11](https://github.com/Ayham823/MenuAR-AI/issues/101) | P2 | B |
| [G5-12](https://github.com/Ayham823/MenuAR-AI/issues/102) | P2 | C |
| [G5-13](https://github.com/Ayham823/MenuAR-AI/issues/103) | P2 | C |
| [G5-14](https://github.com/Ayham823/MenuAR-AI/issues/104) | P1 | A |
| [G5-15](https://github.com/Ayham823/MenuAR-AI/issues/105) | P1 | ALL |
| [G5-16](https://github.com/Ayham823/MenuAR-AI/issues/106) | P2 | ALL |
| [G5-17](https://github.com/Ayham823/MenuAR-AI/issues/107) | P1 | ALL |
| [G5-18](https://github.com/Ayham823/MenuAR-AI/issues/108) | P2 | ALL |
| [G6-01](https://github.com/Ayham823/MenuAR-AI/issues/109) | P2 | C |
| [G6-02](https://github.com/Ayham823/MenuAR-AI/issues/110) | P1 | A |
| [G6-03](https://github.com/Ayham823/MenuAR-AI/issues/111) | P1 | B |
| [G6-04](https://github.com/Ayham823/MenuAR-AI/issues/112) | P2 | B |
| [G6-05](https://github.com/Ayham823/MenuAR-AI/issues/113) | P1 | ALL |
| [G6-06](https://github.com/Ayham823/MenuAR-AI/issues/114) | P2 | ALL |
| [G6-07](https://github.com/Ayham823/MenuAR-AI/issues/115) | P2 | B |
| [G6-08](https://github.com/Ayham823/MenuAR-AI/issues/116) | P2 | ALL |
| [G6-09](https://github.com/Ayham823/MenuAR-AI/issues/117) | P2 | C |
| [G6-10](https://github.com/Ayham823/MenuAR-AI/issues/118) | P2 | C |
| [G6-11](https://github.com/Ayham823/MenuAR-AI/issues/119) | P1 | A |
| [G6-12](https://github.com/Ayham823/MenuAR-AI/issues/120) | P1 | ALL |
| [G6-13](https://github.com/Ayham823/MenuAR-AI/issues/121) | P2 | C |
| [G6-14](https://github.com/Ayham823/MenuAR-AI/issues/122) | P2 | C |
| [G6-15](https://github.com/Ayham823/MenuAR-AI/issues/123) | P1 | ALL |
| [G6-16](https://github.com/Ayham823/MenuAR-AI/issues/124) | P2 | ALL |
| [G6-17](https://github.com/Ayham823/MenuAR-AI/issues/125) | P2 | ALL |
| [G6-18](https://github.com/Ayham823/MenuAR-AI/issues/126) | P1 | ALL |

قائمتا التنفيذ: [P1 — 62 مهمة و375 ساعة](https://github.com/Ayham823/MenuAR-AI/issues/128)، [P2 — 63 مهمة و374 ساعة](https://github.com/Ayham823/MenuAR-AI/issues/129).

تحديث التنفيذ: طلب المستخدم تنفيذ عمل المسارين معًا حاليًا حتى يخبرنا
ببدء الزميل. يبقى الفصل بين P1 وP2 للتسليم لاحقًا، ولا ينتظر التنفيذ
توفر شخص آخر للأعمال المستقلة. تبقى المراجعة المستقلة شرطًا لإغلاق المهام.
