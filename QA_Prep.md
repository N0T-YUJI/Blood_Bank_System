# دليل المذاكرة والتحضير للمناقشة الداخلية — LifeLink Blood Bank (#09)

> **تنبيه مهم (ملف داخلي للفريق فقط):**
> هذا الملف **دليل تحضير داخلي للمناقشة** (`Internal Team Study Guide`) — **لا تضعه أو استبعده من ملف الـ zip النهائي** لو الدكتور أو المعيد طلب التسليمات الرسمية فقط (`09_Blood_Bank_Presentation.pptx`، `09_Blood_Bank_Documentation.docx` / `.pdf`، والكود).
>
> **آخر تحقق من الكود والاختبارات:** Branch `polish/docs-slides-prep` (مبني على `main` commit `53eed4a`) — نتيجة `python test_console.py`: **16/16 tests passed (exit code 0)**.

---

## 1. ملخص المشروع في 30 ثانية (Elevator Pitch)

> "إحنا فريق مشروع **#09 — LifeLink Blood Bank**. عملنا تطبيق Desktop بـ **Python 3.10+** و **SQLite3** وواجهة **Tkinter** عشان ينظّم دورة حياة كيس الدم كاملة في مكان واحد: تسجيل المتبرعين وفحص أهليتهم (العمر 18–65، الوزن ≥ 50 كجم، وفترة انتظار 90 يوم)، تسجيل التبرعات وحساب الصلاحية أوتوماتيك (35 يوم)، عرض المخزون مع تنبيه نقص الفصائل أقل من 5 وحدات، وصرف طلبات المستشفيات بـ **Exact Blood-Type Matching** وترتيب **FEFO** داخل **Atomic Transactions** (`BEGIN IMMEDIATE`). المشروع ماشي بـ **3-Tier Architecture** واضحة ومحكومة بـ `CONTRACT.md`، مع حماية مزدوجة في Python وSQLite (Foreign Keys + `CHECK` + 3 `TRIGGER`s)، و6 تقارير **Read-Only** وتصدير **CSV** بصيغة `utf-8-sig`، ومختبر بـ **16/16** اختبار آلي معزول في `test_console.py`."

---

## 2. شرح مبسط لكل ملف في المشروع (مبني على الكود الفعلي)

| الملف | الدور باختصار | أهم العناصر / الـ Functions / الـ Triggers الفعلية |
| :--- | :--- | :--- |
| `CONTRACT.md` | **عقد التكامل بين الـ 5 أعضاء** عشان محدش يكسر شغل التاني: اتجاه الـ imports، أسماء الـ 3 جداول والـ 21 عمود، قيم الـ enums (UPPERCASE)، وأسماء الـ functions وحقول التقارير. | توثيق قواعد العمل والـ API (ملاحظة صغيرة للمناقشة: الكود هو المصدر النهائي لو فيه فرق بسيط زي إن `models.py` كلاسات عادية مش `dataclasses` و`export_report_to_csv` بتكتب `utf-8-sig`). |
| `db/schema.sql` | **تعريف هيكل قاعدة البيانات** (3 جداول × 7 أعمدة = **21 عمود**)، مع كل قيود الأمان داخل SQLite. | الجداول: `donors`, `blood_requests`, `blood_units`.<br>**3 Triggers:** `trg_units_type_matches_donor`، `trg_units_type_matches_donor_update`، `trg_donor_blood_type_locked`.<br>**3 Indexes:** `idx_units_fefo` على `(blood_type, status, expiry_date)`، `idx_units_donor`، `idx_units_request`. |
| `db/seed.sql` | **بيانات ديمو بتواريخ نسبية** (`date('now','localtime',...)`) عشان الديمو دايماً يبان طازج في أي يوم يتفتح فيه. | **15 متبرع** (منهم `Mariam Salah` `A+` بدون تبرع سابق، و`Karim Hosny` `O+` من 120 يوم جاهزين للتبرع، و`Ahmed Hassan` `O+` من 10 أيام عشان اختبار رفض الـ cooldown)، **14 كيس دم** (`8 AVAILABLE` منهم 2 قربوا ينتهوا خلال 7 أيام: `Hana Fathy` `A+` بعد يومين و`Nour Adel` `O+` بعد 5 أيام، `2 ISSUED`، `4 EXPIRED`)، و**3 طلبات** (`PENDING` و`PARTIAL` و`FULFILLED`). |
| `database.py` | **طبقة الوصول للداتابيز (Data Tier)** — كل أوامر الـ SQL والـ CRUD والـ Transactions هنا فقط. بتفعّل `PRAGMA foreign_keys = ON` على كل اتصال. | **16 function:** `get_connection`, `init_db`, `reset_db`, `add_donor`, `get_donor`, `list_donors`, `record_donation`, `list_units`, `mark_expired_units`, `get_available_units_fefo`, `count_available_by_type`, `add_request`, `get_request`, `list_requests`, `allocate_units_atomic`, `find_fulfilled_mismatches`. وكمان helper داخلي `_transaction(conn)` بيستخدم `BEGIN IMMEDIATE` و`rollback()` عند أي خطأ. |
| `models.py` | **كائنات الدومين (Domain Classes)** المشتركة بين الطبقات بدون أي imports خارجية. | **4 كلاسات عادية** (فيها `__init__` و`__repr__`): `ValidationError` (الاستثناء المخصص لقواعد العمل)، `Donor`، `BloodUnit`، `BloodRequest`. |
| `service.py` | **مخ المشروع (Business Logic Layer)** — كل القواعد الطبية/الأكاديمية، الـ auto-expiration، والـ FEFO، وترجمة `sqlite3.IntegrityError` إلى `ValidationError`. | **8 public functions** (كلها بتقبل `db_path=None` اختياري للاختبارات): `register_donor`, `record_donation`, `create_and_fulfill_request`, `list_donors`, `list_units`, `list_requests`, `get_low_stock_alerts`, `expire_outdated_units`.<br>ثوابت: `MIN_DONOR_AGE=18`, `MAX_DONOR_AGE=65`, `MIN_DONOR_WEIGHT_KG=50.0`, `DONATION_COOLDOWN_DAYS=90`, `UNIT_SHELF_LIFE_DAYS=35`. |
| `reports.py` | **التقارير التحليلية وتصدير CSV (Read-Only Layer)** — مستحيل تعمل `INSERT` أو `UPDATE` أو `DELETE`. | **7 public functions:** `report_valid_stock_by_blood_type`, `report_low_stock_alerts`, `report_expiring_soon`, `report_requests_by_status`, `report_hospital_consumption`, `report_unfulfilled_requests`, `export_report_to_csv`.<br>ثوابت: `LOW_STOCK_THRESHOLD=5`, `EXPIRY_WARNING_DAYS=7`. |
| `app.py` | **واجهة سطح المكتب (Tkinter GUI)** بثيم `clam` وألوان طبية موحدة (`#A61C24` و`#1F2937` و`#F6F7F9`). بتستدعي `database.init_db()` مرة واحدة في البداية بس، وكل أزرارها بتكلم `service.py` و`reports.py`. | **5 Tabs:** `Donors` (`DonorTab`)، `Record Donation` (`DonationTab`)، `Stock Board` (`StockTab`)، `Hospital Requests` (`RequestTab`)، `Reports` (`ReportsTab`). وكمان `REPORT_SPECS` (6 تقارير CSV)، `STATUS_FOREGROUND` لتلوين الحالات، ودعم flag `--demo`. |
| `test_console.py` | **مجموعة الاختبارات الآلية** — بتختبر كل القواعد والتقارير والـ CSV في قاعدة بيانات مؤقتة معزولة بـ `tempfile.TemporaryDirectory()`. | **16 اختبار** (`test_1` لحد `test_16`) + `run_all_tests()` + `setup_clean_db()` + `_test_get_connection()`. بتطلع `Result: 16/16 tests passed.` بـ exit code 0. |

---

## 3. ملخص دور كل واحد من الـ 5 في الفريق

| العضو | الدور والملفات | السلايدات اللي يشرحها | أهم 3 أسئلة متوقعة ليه |
| :--- | :--- | :--- | :--- |
| **Mohamed Alaa** | Team Lead — `service.py`, `CONTRACT.md` | Slides **1, 2, 3, 4, 10** (+ السرد في Slide **9**) | 1) ليه FEFO مش FIFO؟<br>2) ليه Exact Matching ومش `O-`؟<br>3) إزاي بتمنع `PARTIAL`/`PENDING` ترفع error؟ |
| **Mohamed Arabi Farag** | Database Layer — `database.py`, `db/schema.sql`, `db/seed.sql` | Slide **5** (الـ ERD الكامل) | 1) ليه `request_id` nullable؟<br>2) إيه فايدة الـ 3 `TRIGGER`s والـ `BEGIN IMMEDIATE`؟<br>3) ليه SQLite مش PostgreSQL/MySQL؟ |
| **Mohamed Farid** | Desktop GUI — `app.py` | Slide **6** (+ قيادة الديمو في Slide **9**) | 1) هل الواجهة بتكتب SQL مباشرة؟<br>2) إيه الفرق بين `python app.py` و`--demo`؟<br>3) فين فحص الـ past `request_date` وتنبيهات الـ low stock في الواجهة؟ |
| **Mohamed Abdelnaby** | Reports & CSV — `reports.py` | Slide **7** | 1) إيه الفرق بين الـ 4 جداول الحية والـ 6 CSV exports؟<br>2) إزاي `report_valid_stock_by_blood_type` بيحسب المنتهي بدون `UPDATE`؟<br>3) ليه `utf-8-sig` وإيه اللي بيحصل لما التقرير يطلع فاضي؟ |
| **Mohamed Mahmoud** | Models, Tests, Diagrams & Docs — `models.py`, `test_console.py`, `diagrams/`, `README.md` | Slide **8** | 1) إزاي `test_console.py` بيضمن عدم تعديل `blood_bank.db`؟<br>2) ليه اختبرتوا يوم 89 مقابل 90؟<br>3) إيه الفرق بين `Test 5` و`Test 15`؟ |

---

## 4. أصعب 20 سؤال متوقع من المعيد/الدكتور + الإجابات الجاهزة

### س1: إيه الفرق بين FEFO و FIFO؟ وإزاي SQLite بيطبّق الترتيب؟
- **الجواب:** **FIFO** (First-In, First-Out) بيصرف الأقدم في *تاريخ الدخول*، أما **FEFO** (First-Expired, First-Out) بيصرف الأقدم في *تاريخ انتهاء الصلاحية* — وده الأهم في بنك الدم عشان الأكياس صلاحيتها محدودة (**35 يوم**) فما تضيعش.
- **في الكود:** دالة `database.get_available_units_fefo()` بتنفذ:
  `WHERE status = 'AVAILABLE' AND expiry_date > ? AND blood_type IN (...) ORDER BY expiry_date ASC, unit_id ASC`
  و`unit_id ASC` هو الـ tie-breaker لو كيسين لهم نفس `expiry_date`. وعندنا فهرس `idx_units_fefo (blood_type, status, expiry_date)` لتسريع الاستعلام.

### س2: سؤال بنك الدم الكلاسيكي — ليه مستخدمتوش المتبرع العام (`O-`) واعتمدتوا على Exact Blood-Type Matching؟
- **الجواب:** في الواقع الطبي الموضوع أعقد من مجرد قاعدة `O-` (في عوامل تانية زي cross-match واختبار الأجسام المضادة ومكونات الدم زي plasma/platelets عكس RBCs). عشان ده مشروع أكاديمي بدون engine طبي أو موافقة طبيب، **وثّقنا صراحةً** في `CONTRACT.md` والـ Documentation إننا شغالين بـ **Exact String Matching** للـ 8 فصائل فقط. والمعمارية جاهزة للترقية لأن `get_available_units_fefo(conn, compatible_types, ...)` و`allocate_units_atomic(..., compatible_types=...)` أصلاً مصممين يقبلوا قائمة `compatible_types` لو حبينا نضيف جدول توافق طبي مستقبلاً! *(إجابة هتبهر الدكتور!)*

### س3: ليه عمود `request_id` في جدول `blood_units` بيقبل `NULL`؟
- **الجواب:** لأن كيس الدم لما يتسجل (`AVAILABLE`) أو تنتهي صلاحيته (`EXPIRED`) ما بيكونش مرتبط بأي طلب مستشفى لسه. الربط بيحصل فقط لحظة صرفه (`ISSUED`). وعشان نضمن إن مفيش كيس `ISSUED` بدون طلب أو كيس `AVAILABLE` مربوط بطلب، عاملين **CHECK constraint ثنائي الاتجاه** في `db/schema.sql`:
  `(status = 'ISSUED' AND request_id IS NOT NULL) OR (status IN ('AVAILABLE','EXPIRED') AND request_id IS NULL)`.

### س4: ليه بتتحققوا من البيانات في Python (`service.py`) وكمان في SQLite (`CHECK`/`TRIGGER`)؟ مش ده تكرار؟
- **الجواب:** ده مبدأ أمني معروف اسمه **Defense-in-Depth**. طبقة `service.py` بترجع رسائل مفهومة (`ValidationError`) للمستخدم في الواجهة وبتطبق قواعد مش ينفع تتكتب كـ `CHECK` بسيط (زي الـ 90 يوم cooldown مقارنة بـ `collection_date` أو منع `bool` و`NaN`). أما قيود SQLite فهي **خط الدفاع الأخير** — حتى لو حد فتح `blood_bank.db` بأداة خارجية وحاول يكتب SQL غلط، الداتابيز نفسها بترفضه.

### س5: إزاي بتضمنوا إن صرف طلب مستشفى لو حصل فيه خطأ في النص ما يسيبش الداتابيز بايظة (مثلاً يصرف كيس وما يحدثش `units_fulfilled`)؟
- **الجواب:** كل عملية صرف داخل `database.allocate_units_atomic()` شغالة جوه `_transaction(conn)` اللي بتبدأ بـ **`BEGIN IMMEDIATE`** (بتاخد write lock من الأول). لو أي `UPDATE` رجّع `rowcount == 0` أو لو عدد الوحدات المصروفة زاد عن `units_needed` أو حصل أي Exception، بنعمل **`conn.rollback()`** فكل التغييرات ترجع كأن مفيش حاجة حصلت. يا العملية كلها تنجح مع بعض (`COMMIT`) يا كلها تتلغي!

### س6: إيه الفرق بين `FULFILLED` و`PARTIAL` و`PENDING`؟ وليه لما المخزون يكون صفر ما بترفعوش `ValidationError`؟
- **الجواب:** لأن نقص المخزون **حالة تشغيلية طبيعية** مش خطأ إدخال من المستخدم! فالطلب الصحيح بيتسجل الأول `PENDING` بـ `units_fulfilled = 0`:
  - لو المتاح يساوي المطلوب ← `FULFILLED`.
  - لو المتاح أقل من المطلوب وأكبر من صفر ← بيصرف الموجود ويبقى `PARTIAL`.
  - لو المتاح صفر ← بيفضل `PENDING` ومش بيفقد طلب المستشفى.
  (خطأ `ValidationError` بيطلع فقط على مدخلات غلط زي `units_needed <= 0` أو فصيلة غلط أو اسم مستشفى فاضي أو تاريخ غير اليوم).

### س7: إزاي بتتعاملوا مع الأكياس المنتهية الصلاحية؟ هل بتتعدل في الداتابيز ولا بتتحسب فقط؟
- **الجواب:** عندنا سلوكين متكاملين ومقصودين:
  1. **في طبقة التشغيل (`service.py`):** قبل صرف الطلبات أو عرض `list_units` أو `get_low_stock_alerts` أو استدعاء `expire_outdated_units()`، بننفذ `database.mark_expired_units()` اللي بتعمل `UPDATE blood_units SET status='EXPIRED' WHERE status='AVAILABLE' AND expiry_date <= ?`.
  2. **في طبقة التقارير (`reports.py`):** التقارير **Read-Only 100%**! يعني `report_valid_stock_by_blood_type()` بتحسب الأكياس المنتهية اللي لسه متخزنة كـ `AVAILABLE` بـ `CASE WHEN status = 'EXPIRED' OR (status = 'AVAILABLE' AND expiry_date <= ?)` **بدون أي `UPDATE`** في الداتابيز، وده مثبت في `Test 15`.

### س8: إيه لازمة الـ 3-Tier Architecture و`CONTRACT.md`؟ وهل في أي فروقات صغيرة بين `CONTRACT.md` والكود؟
- **الجواب:** الـ 3-Tier Architecture بتفصل الواجهة (`app.py`) عن القواعد (`service.py`) والتقارير (`reports.py`) والداتابيز (`database.py`) فكل واحد من الـ 5 اشتغل على ملفه بدون تعارض. `CONTRACT.md` ثبّت الـ schema والـ API والـ enums.
  *(بصراحة لو اتسألنا عن الفروقات البسيطة):* الكود هو المرجع النهائي؛ في 3 تفاصيل محدثة في الكود: `models.py` فيها كلاسات عادية مش `dataclasses`، و`export_report_to_csv` بتكتب `utf-8-sig` بدل `utf-8` بس عشان Excel، وكل دالة في `service.py` بتاخد `db_path=None` اختياري عشان الاختبارات وبتمنع `request_date` في الماضي أو المستقبل.

### س9: ليه بتمنعوا `request_date` في الماضي؟ وبيتحقق فين؟
- **الجواب:** لأن طلب مستشفى بتاريخ قديم ممكن يضرب منطق الصلاحية (`expiry_date > req_date_iso`) أو يخرب تقارير الاستهلاك التاريخية. الحماية مزدوجة:
  - في `app.py` (`RequestTab.on_create`) بنمنع التاريخ في الماضي مباشرة قبل استدعاء الـ service.
  - وفي `service.py` (`create_and_fulfill_request`) بنمنع الماضي **والمستقبل** (لازم يساوي `date.today()` بالضبط)، ومختبر بـ `Test 13`.
  - أما `record_donation()` في `service.py` فبتمنع التاريخ في المستقبل فقط (مسموح تسجل تبرع بتاريخ سابق بشرط ما يخالفش الـ 90 يوم cooldown).

### س10: ليه فترة الانتظار 90 يوم مش معمولة كـ `CHECK` constraint في SQLite؟
- **الجواب:** لأن `CHECK` constraint في SQLite بيشتغل على **صف واحد فقط**، أما الـ 90 يوم cooldown فتحتاج مقارنة `collection_date` بتاع التبرع الجديد مع `donors.last_donation_date` (صف في جدول تاني أو تاريخ ديناميكي). عشان كده مكانها الصحيح في `service.py` (`_validate_cooldown`)، وبنختبر الحدين بالضبط في `Test 8`: **89 يوم مرفوض** و**90 يوم مسموح**.

### س11: إزاي بتحسبوا صلاحية الـ 35 يوم؟
- **الجواب:** في `service.record_donation()` بالكود: `(col_date + timedelta(days=UNIT_SHELF_LIFE_DAYS)).isoformat()` حيث `UNIT_SHELF_LIFE_DAYS = 35`. وكمان في `db/schema.sql` عندنا `CHECK (expiry_date > collection_date)` عشان نضمن إنه مستحيل تاريخ الصلاحية يكون قبل أو يساوي تاريخ الجمع.

### س12: ليه رفضتوا `bool` في التحقق من الأرقام (`age`, `weight`, `threshold`, `days`)؟
- **الجواب:** لأن في Python نوع **`bool` هو subclass من `int`**! يعني `isinstance(True, int)` بترجع `True` و`True == 1`! فلو مستخدم أو اختبار بعت `True` بدل رقم كان هيمشي عادي لو ما شيكناش `isinstance(value, bool)` الأول. وكمان بنرفض `NaN` و`inf` في الوزن عبر `math.isfinite()`. (`Test 16` بيتحقق من رفض `threshold=True` و`-1` و`1.5`).

### س13: إيه فايدة الـ 3 `TRIGGER`s بالظبط في `db/schema.sql`؟
- **الجواب:**
  1. `trg_units_type_matches_donor`: يمنع `INSERT` كيس دم فصيلته تختلف عن فصيلة المتبرع.
  2. `trg_units_type_matches_donor_update`: يمنع `UPDATE` يغيّر `donor_id` أو `blood_type` بتاع كيس بحيث يخالف المتبرع.
  3. `trg_donor_blood_type_locked`: يقفل تغيير فصيلة المتبرع نفسه لو كان عنده أي أكياس دم متسجلة بالفعل (عشان التاريخ الطبي ما ينفصلش عن الواقع).

### س14: إيه الفرق بين التقارير اللي ظاهرة على الشاشة في تاب `Reports` وتقارير الـ CSV؟
- **الجواب:** في `reports.py` عندنا **6 تقارير**.
  - **4 تقارير بتتعرض Live على الشاشة + بتتصدّر CSV:** `Inventory by Blood Type`, `Hospital Requests by Status`, `Expiring Soon Units`, `Hospital Consumption by Request`.
  - **2 تقارير CSV-Only في تاب `Reports`:** `Unfulfilled Hospital Requests` و`Low Stock Alerts` (مع العلم إن تنبيهات النقص ظاهرة لايف كنص وألوان في تاب `Stock Board`).
  - وملاحظة إضافية: `reports.report_expiring_soon()` بتقبل `days >= 0`، بينما واجهة `ReportsTab` بتطلب `days >= 1`.

### س15: ليه التصدير بيكتب `utf-8-sig`؟ وإيه اللي بيحصل لو التقرير فاضي (0 صفوف)؟
- **الجواب:** `utf-8-sig` بتضيف **UTF-8 BOM** في أول الملف عشان Microsoft Excel يتعرف على الترميز ويفتحه مظبوط بدون مشاكل حروف. ولو التقرير فاضي:
  - لو **بعتنا `fieldnames`** (وده اللي `app.py` بتعمله من `REPORT_SPECS`): بيطلع ملف CSV فيه صف الـ **Header فقط** ويرجع `0` (ومختبر في `Test 12`).
  - لو **ما بعتناش `fieldnames`** والصفوف فاضية: بيرفع `ValueError` بدل ما يعمل ملف فاضي تماماً.
  - وكمان `os.makedirs(..., exist_ok=True)` بيعمل المجلدات الأب لو مش موجودة.

### س16: إزاي `test_console.py` بيختبر النظام كامل بدون ما يبوظ `blood_bank.db` بتاع البرنامج؟
- **الجواب:** في `run_all_tests()` بنفتح `tempfile.TemporaryDirectory()` ونحط فيه ملف مؤقت `test_blood_bank.db`، وبعدين بنبدّل `database.DB_PATH` و`database.get_connection` مؤقتاً عشان يشاوروا عليه (monkey-patching). وكل test بيبدأ بـ `setup_clean_db()` اللي بتمسح وتعيد بناء الـ schema فاضي، عشان مفيش test يأثر على التاني.

### س17: إزاي نظام تنبيه النقص (`Low-Stock Alert`) بيشتغل؟
- **الجواب:** الحد الافتراضي `5` وحدات صالحة (`AVAILABLE` و`expiry_date > today`). شغال في 3 أماكن:
  1. `Stock Board`: الأرقام باللون الأحمر لو `< 5` والأخضر لو `>= 5` مع بانر يسرد كل الفصائل الناقصة.
  2. `Hospital Requests`: بعد تنفيذ أي طلب، لو فصيلته بقت أقل من 5 بتظهر رسالة تحذير حتى لو الطلب `FULFILLED`.
  3. `Reports` CSV: تقرير `Low Stock Alerts` بيصدّر `blood_type, available_units, threshold`.

### س18: إيه الفرق بين `python app.py` و`python app.py --demo`؟ وليه `seed.sql` بيستخدم تواريخ نسبية؟
- **الجواب:**
  - `python app.py`: بيعمل `init_db(with_seed=False)` — ينشئ الجداول فاضية لو مش موجودة، بدون أي بيانات وهمية.
  - `python app.py --demo`: بيعمل `init_db(with_seed=True)` — يحط بيانات `db/seed.sql` **فقط لو جدول `donors` فاضي** (يعني آمن لو شغلته مرتين مش هيكرر البيانات).
  - التواريخ نسبية بـ `date('now','localtime','-33 days')` عشان كل ما تفتح الديمو يفضل في أكياس سارية وأكياس قربت تنتهي وأكياس منتهية بالفعل.

### س19: ليه `report_hospital_consumption` بيعدّ أكياس `blood_units` بـ `LEFT JOIN` بدل ما يعتمد على عمود `blood_requests.units_fulfilled` وخلاص؟
- **الجواب:** لأن مصدر الحقيقة الفعلي للأكياس المصروفة هو الصفوف المرتبطة بـ `request_id` وحالتها `ISSUED` في `blood_units`! بالاعتماد على `LEFT JOIN` و`COUNT(u.unit_id)` بنضمن دقة الاستهلاك الحقيقي حتى مع الطلبات اللي صرفت `0` وحدة (`PENDING`). وكمان في `database.py` عندنا دالة تدقيق `find_fulfilled_mismatches()` بتكشف لو في أي عدم تطابق بين `units_fulfilled` وعدد الأكياس المصروفة فعلياً.

### س20: ليه اخترتوا SQLite مش PostgreSQL أو MySQL؟ وإيه عيوب النظام وتطويراته المستقبلية؟
- **الجواب:** SQLite مثالي لتطبيق Desktop محلي أكاديمي: بدون سيرفر خارجي، مدمج جوه Python stdlib (zero pip dependencies)، سريع جداً، ويدعم Transactions وForeign Keys وCHECK وTriggers كاملة.
- **القيود والتطويرات المستقبلية (بكل أمانة):**
  - مفيش تسجيل دخول أو صلاحيات (RBAC) ولا Audit Log ← نضيف جدول مستخدمين وصلاحيات وسجل تدقيق.
  - ملف SQLite محلي لمستخدم واحد ← الترقية لـ PostgreSQL مع تعدد الفروع.
  - Exact matching فقط ← إضافة مصفوفة توافق طبية معتمدة مع موافقة طبيب.
  - مفيش زر إعادة صرف تلقائي للطلبات الـ `PENDING`/`PARTIAL` أو تعديل/أرشفة المتبرعين أو Barcode/QR أو إشعارات Email/SMS ← كلها تطويرات جاهزة لأن الطبقات مفصولة بشكل نظيف.

---

## 5. سيناريو الديمو العملي خطوة بخطوة (`python app.py --demo`)

> **نصيحة قبل المناقشة بـ 5 دقايق:** لو عايز تبدأ الديمو ببيانات نظيفة تماماً شغّل `python database.py reset` الأول، وبعدها شغّل `python app.py --demo`. (وخلي بالك `reset` بتمسح أي بيانات عملتها قبل كده وتعيد تحميل الـ seed الأصلي).

### الجزء أ: المسار الناجح — Happy Path (~2 دقيقة)
1. **تشغيل التطبيق:** `python app.py --demo` ← وضّح للجنة وجود **15 متبرع** و**14 وحدة** و**3 طلبات** من `db/seed.sql` (وتقدر توضح إن `--demo` بتعمل seed فقط لو الجدول فاضي).
2. **تاب `Donors`:** سجّل متبرع جديد مؤهل:
   - Name: `Mostafa Demo` · Age: `26` · Weight: `72` · Blood Type: `O+` · Phone: `01099998888` (سيب Last Donation فاضي).
   - اضغط **Register Donor** ← تظهر رسالة `Donor registered` ويظهر في الجدول (وجرّب البحث والفلتر بسرعة).
3. **تاب `Record Donation`:**
   - اختار `Mostafa Demo` (أو متبرع الـ seed المؤهل `Mariam Salah` `A+` أو `Karim Hosny` `O+` المتبرع من 120 يوم).
   - سيب التاريخ على اليوم واضغط **Record Donation** ← **ورّيهم تاريخ الانتهاء المحسوب أوتوماتيك = اليوم + 35 يوم**.
4. **تاب `Stock Board`:**
   - ورّيهم العدادات الـ 8 بالألوان (لاحظ تنبيه النقص باللون الأحمر لأن كل الفصائل `< 5` وحدات في الـ seed — و`O+` زادت من `3` إلى `4` بعد تبرع Mostafa!).
   - جرّب فلتر Status = `EXPIRED` أو `AVAILABLE` (هتلاحظ عمود `Request ID` قيمته `-` يعني `NULL` لكل الأكياس الغير مصروفة!).
5. **تاب `Hospital Requests`:**
   - Hospital Name: `Benha Hospital` · Blood Type: `O+` · Units Needed: `2` · Request Date: اليوم.
   - اضغط **Process Request** ← يطلع **`FULFILLED: 2 of 2 units issued`** (ومعه تحذير **Low stock** لأن الباقي من `O+` أقل من 5!).
   - ارجع لتاب `Stock Board` وفلتر `ISSUED` + `O+`: ورّيهم إن الـ **FEFO** اختار الأكياس الأقدم في `expiry_date` الأول (`Nour Adel` اللي كانت تنتهي بعد **+5 أيام** و`Khaled Samir` بعد **+15 يوم**) وساب الأكياس الأحدث (`+25` و`+35` يوم) كـ `AVAILABLE`!
6. **تاب `Reports`:**
   - ورّيهم الـ 4 جداول الحية (لاحظ `Expiring-Soon Units` بتعرض الوحدات اللي قربت تنتهي خلال 7 أيام — تقدر تغيّر الرقم مثلاً لـ `30` واضغط `Apply`).
   - من قائمة `Report to Export` اختار `Hospital Consumption by Request` واضغط **Export CSV** واحفظه في Desktop/مكان مؤقت — وورّيهم إن فيه `Unfulfilled Hospital Requests` و`Low Stock Alerts` كخيارات CSV إضافية.

### الجزء ب: 3 اختبارات رفض حية — Validation Blocks (~1 دقيقة)
1. **متبرع غير مؤهل (Age/Weight):** في تاب `Donors` جرّب Age = `16` (أو Weight = `45`) ← يترفض فوراً برسالة `Rejected` (`Donor age must be between 18 and 65.` / `at least 50.0 kg`).
2. **مخالفة الـ 90 يوم cooldown:** في تاب `Record Donation` اختار **`Ahmed Hassan` (`O+`)** (متبرع من 10 أيام فقط في `db/seed.sql`) واضغط **Record Donation** ← يترفض فوراً برسالة توضح إن عدّى 10 أيام فقط ولازم يستنى 90 يوم!
3. **تاريخ طلب مستشفى في الماضي:** في تاب `Hospital Requests` غيّر `Request Date` لتاريخ إمبارح واضغط **Process Request** ← يترفض برسالة `Request date cannot be in the past` (ونفس الكلام لو تاريخ مستقبل بيرفضه `service.py`).
4. *(اختياري — لو الدكتور سأل عن نقص المخزون):* اعمل طلب فصيلة **`AB-`** (كمية `2`) — لأن مخزونها `0` في الـ seed، هتتسجل بنجاح كـ **`PENDING`** (`0 of 2 units issued`) بدون ما البرنامج يقع!

### الجزء ج: الاختبارات الآلية في التيرمنال (10 ثواني)
```bash
python test_console.py
```
النتيجة المتوقعة: **`Result: 16/16 tests passed.`** (وبدون أي تغيير على `blood_bank.db`!).

---

بالتوفيق في المناقشة يا شباب — **ركزوا على الهدوء، الوضوح، وربط كل إجابة بالكود الفعلي!**
