# DEEDY Part 2 — Architecture and evaluation notes

25 ธันวาคม 2026 · เอกสารทำงานประกอบร่าง GECCO 2027

## ข้อเสนอและความเหมาะสมกับ GECCO

**คำถามหลัก** เมื่อใช้งบ LLM เท่ากัน กฎที่เรียนรู้ว่าจะเรียก LLM ให้ agent กลุ่มไหนและเมื่อไหร่ ช่วยให้พฤติกรรมรายกลุ่มและรูปแบบปฏิสัมพันธ์บน timeline ใกล้ร่องรอยจริงในวันทดสอบหรือไม่ ใช้คอมเมนต์และ reply ภาษาอังกฤษจาก Twitter/X และ Facebook แยกรายงานตามแพลตฟอร์ม

| เกณฑ์ | การประเมินร่าง |
| --- | --- |
| Track | **Complex Systems (CS) เหมาะที่สุด** เมื่อผลหลักแสดงว่าการวิวัฒน์กฎตัดสินใจระดับ agent เปลี่ยนรูปแบบที่เกิดจากปฏิสัมพันธ์ทั้งระบบอย่างไร EML เป็นทางเลือกเมื่อโฟกัสไปที่วิธีเรียนรู้ router มากกว่า dynamics ของ timeline [CS scope](https://gecco-2027.sigevo.org/Track?itemId=51) · [EML scope](https://gecco-2027.sigevo.org/Track?itemId=53) |
| Novelty | จุดใหม่ที่ทดสอบคือเลือกใช้ LLM เป็นรายจังหวะใน **closed-loop rollout** และ optimize จาก trajectory ที่ action ก่อนหน้ามีผลต่อสิ่งที่คนถัดไปเห็น HiSim มี fixed-tier hybrid และ TriSim มี learned budget allocation สำหรับ user–item ranking อยู่แล้ว งานนี้ต้องชี้ให้เห็นว่าความต่างเรื่องวงจรป้อนกลับส่งผลต่อการวัดจริง [HiSim](https://aclanthology.org/2024.findings-acl.285/) · [TriSim v3](https://arxiv.org/html/2510.16366v3#S3) |
| Evolutionary contribution | หลักฐานที่ต้องมีคือ GA พบ policy ที่ดีขึ้นด้วยจำนวน rollouts เท่ากัน หรือถึงคุณภาพที่กำหนดด้วยการค้นหาน้อยกว่า random และ local search แล้วตรวจแยกว่ากฎที่ค้นได้ยังใช้ได้บน event ใหม่ หาก GA เสมอกับ random search ข้ออ้างคงอยู่ที่ routing policy [GECCO review criteria](https://gecco-2027.sigevo.org/Call-for-Papers) |
| ความพร้อม | Architecture และ protocol อยู่ในขั้นร่าง ผลหลักยังขึ้นกับข้อมูลจริงที่มีเวลา actor key และ parent edges ครบ กับจำนวนเหตุการณ์อิสระที่พอวัดผล หน่วยทดสอบคือเหตุการณ์ คอมเมนต์จำนวนมากจากเหตุการณ์เดียวเพิ่มข้อมูลในเหตุการณ์แต่ไม่ได้เพิ่มจำนวนหน่วยเปรียบเทียบ |
| รูปแบบส่ง | ใช้ ACM SigConf 2 คอลัมน์ กระดาษ US Letter แบบ anonymous และ review สำหรับ Full Paper จำกัดเนื้อหา 8 หน้าไม่นับ references และ abstract 200 คำ ส่วน poster-only จำกัด 4 หน้ารวม references กำหนดส่ง abstract ของ full paper 18 ม.ค. 2027 และ full paper หรือ poster 25 ม.ค. 2027 ตามวันที่ประกาศ [Submission instructions](https://gecco-2027.sigevo.org/Paper%2BSubmission%2BInstructions) · [Important dates](https://gecco-2027.sigevo.org/Important-Dates) |
| การส่งจริง | ใช้ร่างนี้เป็นเอกสารทำงาน ผู้เขียนต้องเขียนเนื้อหาสำหรับส่งด้วยตนเองและตรวจคำอ้างกับต้นฉบับ โดยเฉพาะ Related Work ผู้จัดระบุข้อจำกัดเรื่อง wholesale AI-generated text และให้เปิดเผยชื่อเครื่องมือและลักษณะการใช้ AI ใน Acknowledgments ใช้ artifact ที่รักษา double-blind และเตรียม executable code กับคำสั่ง reproduce ตามช่องทางของผู้จัด [Guidance for Authors](https://gecco-2027.sigevo.org/Conference%2BIntegrity%2Band%2BReproducibility:%2BGuidance%2Bfor%2BAuthors) |

อ้างอิง direction ล่าสุดบน branch v2 และข้อสรุปจาก consult เรื่องการคุมงบและการแบ่งวันทดสอบ [Direction](https://github.com/Celesca/DEEDY/blob/v2/docs/part2_gecco2027/direction.md) · [Consult](https://github.com/Celesca/DEEDY/blob/v2/docs/part2_gecco2027/consult/part2_consulting.md)

## Architecture ใหม่

สไลด์ Hybrid OASIS เดิมเสนอ Time Engine, RecSys, shared SQLite, กลุ่ม LLM core กับ public surrogate, entropy gate, online distillation, semantic habituation และ Pareto evaluator ผมเก็บขอบเขตของ time engine, feed, shared state และ trace log ไว้ เปลี่ยนการจัดสรรเป็น router รายจังหวะที่ทุก cohort เรียกได้ภายใต้โควตาเดียวกัน ใช้ entropy gate และ fixed cohort priority เป็น baseline การทดลองหลักตรึงโมเดล กฎ ABM และวิธีเลือกฟีดไว้เพื่อระบุผลของ routing ส่วน distillation, habituation และการ optimize แบบ Pareto ขึ้นกับคำถามและผลของรอบถัดไป [Hybrid OASIS Architecture เดิม โดยเฉพาะหน้า 3–8](https://github.com/Celesca/DEEDY/blob/v2/docs/part2_gecco2027/GECCO-Hybrid-OASIS-Architecture-TH.pdf)

### วงจรระหว่างจำลอง

```mermaid
flowchart TD
    S["Event seed and activation clock"] --> V["Visible timeline at time t"]
    V --> G["Router and remaining quota"]
    G -->|"Use rule"| A["Stochastic action"]
    G -->|"Spend one call"| L["LLM action"]
    A --> X["Validate action and parent"]
    L --> X
    X --> T["Append state and log"]
    T -->|"Next opportunity"| V
```

| ส่วน | หน้าที่และข้อกำหนด |
| --- | --- |
| Event adapter | เก็บ launch หรือ source post ที่มีสิทธิ์ใช้เป็น seed พร้อม timestamp และ event ID เชื่อมโพสต์เกี่ยวกับเหตุการณ์เดียวกันข้ามแพลตฟอร์มสำหรับทำ split จำลอง Twitter/X กับ Facebook ทีละ trace โดยใช้แกนเดียวกัน |
| Timeline และ feed | จัดเก็บข้อความตามเวลาเหตุการณ์พร้อม stable tie-break มี parent index สำหรับดูต้นไม้ reply แสดง seed, ข้อความล่าสุดที่เข้าถึงได้ และ recent replies ที่มุ่งมาหา agent แต่ละตัว กฎ feed เป็นสมมติฐานที่ประกาศไว้และใช้เหมือนกันทุก policy |
| Activation และ persona | ตาราง agent-opportunities ถูกสร้างก่อน rollout จากอัตรากิจกรรมในชุดพัฒนา กำหนด cohort จาก lookback ก่อน event เช่น low, high, หรือไม่พบประวัติในช่วงเก็บข้อมูล สร้างช่องสำหรับผู้เข้าร่วมใหม่จาก prior ที่เรียนบนชุดพัฒนา |
| Budgeted router | อ่าน cohort, อายุ thread, reply ที่มองเห็น, เวลาตั้งแต่ agent ลงมือ และ entropy ของ ABM ส่งแต่ละ slot ไปยัง ABM หรือ LLM คุมโควตาให้ครบ K calls จาก N slots ด้วย pacing และเงื่อนไขจำนวน slot ที่เหลือ |
| Action contract | **Pass**, **Comment(seed_id, text)**, **Reply(parent_id, text)** ทั้งสอง policy เลือก action และ parent ได้เอง ABM ใช้ template อังกฤษที่มาจาก development เท่านั้น LLM เลือก action, parent และเขียนข้อความในคำขอเดียว ตรวจ visibility ของ target แล้ว apply ด้วย state transition เดียวกัน |
| Trace และ replay | บันทึกเวลา cohort บริบทที่มองเห็น route ค่าใช้ inference action parent และเหตุผลที่ fallback ไว้ใน event store ข้อความใหม่เข้าฟีดได้หลัง commit ค่า pass อยู่ใน action log สำหรับ debug |
| Offline search | GA ใช้ rollout เต็มบน development events เพื่อตี fitness จาก cohort loss และ system loss เลือก policy ด้วย selection split แล้ว freeze ก่อน holdout |

ตัวอย่าง เวลา 10:01 agent A เรียก LLM และถามรายละเอียดใต้โพสต์เปิดเหตุการณ์ เวลา 10:04 agent B เห็นคำถามใหม่และตอบด้วยกฎ ABM คำตอบของ B จะเป็นบริบทของ agent ถัดไป กลไกที่ทดสอบจึงรวมเส้นทางที่ LLM call หนึ่งครั้งเปลี่ยนโอกาสและผลของ action ในอนาคต

## งานก่อนหน้าวัดอะไร

| งาน | วิธีวัด | สิ่งที่นำมาใช้ |
| --- | --- | --- |
| Stonedahl, Anderson & Rand ที่ GECCO Companion 2011 | ใช้ห้า loss สำหรับ calibrate ABM การอ่านข่าวออนไลน์ แล้ววัดทั้ง train และ test การเลือก fitness ส่งผลต่อค่าพารามิเตอร์ที่พบและคุณภาพตาม metric อื่น | เปรียบเทียบ GA ใน objective เดียวกันและทดสอบต่อบนเหตุการณ์ใหม่ พร้อมรายงานแต่ละ metric จริง [Paper](https://doi.org/10.1145/2001858.2001988) |
| Charlton et al. บน Twitter | Calibrate ด้วย simulated moments ของปริมาณโพสต์รายบุคคล ความผันผวนรายวัน และ sentiment รวมของชุมชน | ใช้หลายพฤติกรรมที่วัดจาก trace และตรวจ count ควบคู่กับ distribution [Paper](https://doi.org/10.1098/rsos.160162) |
| OASIS บน X | วัด scale, depth และ max breadth ของการแพร่ข้อมูลตามเวลา แล้วเทียบเส้นกับข้อมูลจริงด้วย normalized RMSE | วัด topology และเวลาแยกกันตามสิ่งที่เก็บได้จริง งานเราใช้ reply subtrees และ reply timing [OASIS §3.2–3.3](https://arxiv.org/html/2411.11581#S3.SS2) |
| HiSim | ระดับ micro ใช้ผล alignment ของ stance, content และ action เช่น F1 และ MAE ระดับ macro วัด attitude bias, diversity error, DTW และ Pearson correlation ของ time series | วัด micro กับ macro แยกกันและคง event clock เดียวกัน สำหรับวัน T+1 การเลื่อน peak ไปหลายชั่วโมงเป็น error ที่ควรวัดตรง ๆ [HiSim §4.2 และ §5](https://arxiv.org/html/2402.16333#S5) |
| Robles et al. | เปรียบเทียบ metaheuristics หลายตัวสำหรับ calibrate แบบจำลอง word-of-mouth หลาย problem instances จากเป้าประวัติศาสตร์ | ให้ทุก optimizer ค้นใน genome space และโจทย์ calibration เดียวกัน แยกผลบน development ออกจาก generalization [Paper](https://doi.org/10.18564/jasss.4606) |
| Hansen et al. / COCO | วัด anytime performance ด้วยคุณภาพตาม budget และจำนวน objective evaluations เพื่อถึง target | ใช้ best-so-far ต่อจำนวน evaluations กับ actual inference spend และให้ target เป็นค่าที่กำหนดจาก pilot ล่วงหน้า [IEEE TEVC](https://doi.org/10.1109/TEVC.2022.3210897) |

## Evaluation ที่ใส่ในร่าง

| คำถาม | การเปรียบเทียบและตัววัด | เกณฑ์อ่านผล |
| --- | --- | --- |
| Routing รักษาพฤติกรรมของกลุ่มหรือไม่ | ภายใต้ K calls เท่ากัน เทียบ GA router กับ uniform, fixed cohort priority และ entropy วัด author-weighted Jensen–Shannon divergence (JSD) ของ **comment/reply × reaction label** ภายในแต่ละ cohort แล้วเฉลี่ยเท่ากันระหว่าง cohort ที่เข้าเกณฑ์ | JSD ลดลง พร้อมดู rare-label error และจำนวนผู้ใช้แต่ละกลุ่ม Label แบบ support, opposition, question, other เป็นจุดเริ่มต้นและต้องตรวจ agreement จาก human coding |
| Routing รักษารูปปฏิสัมพันธ์ของระบบหรือไม่ | วัด JSD ของ distribution ร่วม **reply-subtree size × depth** และ Wasserstein-1 ของการกระจายเวลาเกิด reply ใน 24 ชั่วโมง โดยหารด้วย 23 ชั่วโมงให้ช่วงอยู่ใน 0–1 | รายงานทั้งสองค่าก่อนเฉลี่ย และเช็ก absolute comment/reply counts กับ log-count error การ match รูปทรงด้วยการผลิตคอมเมนต์น้อยมากถือเป็น regression |
| GA ช่วยที่ขั้นค้นหาหรือไม่ | เทียบ GA, random search และ coordinate local search บน genome space, seed panel, จำนวน candidate evaluations และจำนวน rollouts ต่อ candidate เท่ากัน วาด **best-so-far fitness vs. evaluations** และรายงานต้นทุน token/calls จริง | แสดง median และ spread หลาย search seeds ตรวจ incumbent บน selection panel แยกจาก inner search แล้วเทียบ policy ที่ freeze บน test events ด้วย K เท่ากัน |
| ปฏิสัมพันธ์ขับผลที่เห็นหรือไม่ | ทำ ablation ที่ทำให้ข้อความที่เพิ่งโพสต์เข้าฟีดช้าลงสำหรับ GA กับ uniform เท่ากัน และเปรียบเทียบ routing gain กับ feed ปกติ คู่กับ group-only กับ context-only refits | ดูว่าผลของ routing ไวต่อความเร็วของ feedback หรือองค์ประกอบใดของ score โดยนับงบเท่าเดิม |
| วันแรกช่วยเพิ่มประโยชน์ของ routing หรือไม่ | Zero-shot และ one-day conditioning ใช้ synthetic ABM-only warm-up ชุดเดียวกัน และวัดวัน 2 เดียวกัน เงื่อนไข one-day ให้ข้อมูลสรุปและตัวอย่างจริงวัน 1 ใน prompt ภายใต้เพดาน token เดียวกัน | เทียบ **routing gain เมื่อมีข้อมูลวัน 1 − routing gain ใน zero-shot** เพื่อแยกจากผลที่ทุก baseline อาจดีขึ้นพร้อมกัน |
| ใช้ LLM แค่ไหนถึงคุ้ม | Sweep สัดส่วน K/N และรายงานทั้ง x-axis จำนวน calls กับต้นทุนจริง ดูช่วงที่ผลตอบแทนส่วนเพิ่มลดลงในชุดพัฒนา | เรียก elbow เมื่อรูปทรงคงที่ข้าม event และ seed พิจารณา Pareto เมื่อ cohort กับ macro ขัดกันที่ต้นทุนใกล้กันอย่างสม่ำเสมอ |

**แยกงบสองก้อน** งบ deploy คือจำนวน K calls ต่อ rollout และเพดาน token ภายใต้ LLM รุ่นเดียวกัน ส่วนงบค้นหานับตั้งแต่ candidate แรกไปจนถึงการประเมินซ้ำเพื่อเลือกผู้ชนะ รวม failed calls ใน ledger ถ้าการใช้ tokens จริงต่างกัน ให้วัดเปรียบเทียบที่ช่วงต้นทุนทับซ้อนก่อนอ้างว่าประหยัดเท่ากัน

**แยกหน่วยสถิติสองระดับ** การวัดคุณภาพ policy ใช้ผลต่างแบบจับคู่ใน event เดียวกันและรายงาน CI ที่ resample เหตุการณ์ทั้งกลุ่ม โดยเก็บโพสต์ข้ามแพลตฟอร์มของเหตุการณ์เดียวกันไว้ด้วยกัน การวัดความเสถียรของ optimizer ใช้หลาย search seeds และ checkpoints ตามงบ กำหนด baseline หลักและ minimum meaningful gain ของสอง co-primary outcomes จาก development ก่อนเปิดผล holdout เมื่อจำนวน event น้อยให้แสดงผลราย event และช่วงความไม่แน่นอนโดยตรง

## ข้อมูลและสิ่งที่ต้องยืนยันก่อนรัน

| แหล่ง | วิธี map และประเด็นที่ต้องตรวจ |
| --- | --- |
| Twitter/X | ใช้ conversation ID เป็น seed key และ referenced tweet ประเภท replied-to เป็น parent จริง เก็บ event time และ author ID ตามสิทธิ์เข้าถึง ประเมิน coverage ของ historical search และ deleted/private posts ก่อนกำหนดหน้าต่างเวลา [Conversation ID](https://docs.x.com/x-api/fundamentals/conversation-id) · [Search docs](https://docs.x.com/x-api/posts/search/introduction) |
| Facebook | เก็บ post, top-level comments และ replies ด้วย adapter ที่แยกชนิด parent ให้ชัด Meta Content Library API มี Facebook comments และใช้ Secure Research Environment ตรวจสิทธิ์ในการได้ actor key, parent ID, nested replies และการนำข้อความไป inference นอกระบบตามเงื่อนไขก่อนเลือกเส้นทางเก็บข้อมูล [Meta Content Library overview](https://developers.facebook.com/documentation/meta-content-library/content-library-api/overview) · [Facebook comments](https://developers.facebook.com/documentation/meta-content-library/content-library-api/guides/fb-comments) |
| Twitter pilot สำหรับ ingest | PHEME เป็นตัวอย่าง trace ภาษาอังกฤษที่มีโครงสร้างบทสนทนาสำหรับทดสอบ schema และตัววัดต้นไม้ ตรวจการเข้าถึง record และ pre-event histories แยกก่อนนำไปกล่าวอ้างว่าใช้กับ held-out cohort evaluation [NLM dataset catalog](https://datasetcatalog.nlm.nih.gov/dataset?q=0002706773) · [PHEME stance paper](https://aclanthology.org/C16-1230/) |

ฟิลด์ขั้นต่ำต่อข้อความคือ source platform, event และ seed ID, message ID, เวลาที่โพสต์, parent ID, stable pseudonymous author key, text และ language flag วัด coverage ของเวลาที่อ่านได้, parent ที่ resolve ได้, ตัวตนที่โยงกับ lookback ได้ และจำนวนเหตุการณ์ที่มีทั้งวัน 1 กับวัน 2 ยืนยันเกณฑ์ด้วย metadata ก่อนล็อกผล ห้ามใช้ผู้ร่วมวงที่เพิ่งปรากฏในวันทดสอบมาสร้าง roster ย้อนหลัง

เริ่มจาก data audit และ replay test บน fixture ที่รู้ผล แล้วรัน ABM-only กับ uniform เพื่อดูความแปรปรวนและต้นทุนจริง จากนั้นกำหนด K, จำนวน events/seeds และ search budget จาก pilot ฝั่ง development ก่อนรัน GA และ baselines ปัจจุบันยังไม่มี trace อังกฤษที่ผ่าน audit หรือผล simulation ในร่างนี้
