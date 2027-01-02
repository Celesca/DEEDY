# DEEDY Part 2 — Architecture and evaluation notes

25 ธันวาคม 2026 · เอกสารทำงานประกอบร่าง GECCO 2027

## ข้อเสนอและความเหมาะสมกับ GECCO

**คำถามหลัก** เมื่อใช้งบ LLM เท่ากัน กฎที่เรียนรู้ว่าจะเรียก LLM ให้ agent กลุ่มไหนและเมื่อไหร่ ช่วยให้พฤติกรรมรายกลุ่มและรูปแบบปฏิสัมพันธ์บน timeline ใกล้ร่องรอยจริงในวันทดสอบหรือไม่ ใช้คอมเมนต์และ reply ภาษาอังกฤษจาก Twitter/X และ Facebook แยกรายงานตามแพลตฟอร์ม

สาม contribution ใน Introduction

1. **Evolutionary routing ภายใต้งบเท่ากัน** ค้นกฎว่า agent กลุ่มไหนและจังหวะไหนควรเรียก LLM เทียบกับ uniform, fixed cohort และ entropy ที่จำนวน calls เท่ากัน จากนั้นเทียบ GA กับ random และ coordinate search เพื่อวัดคุณค่าของวิธีค้นหาโดยตรง
2. **ทดสอบวันใหม่ของเหตุการณ์ที่กันไว้** วัดทั้งพฤติกรรมของกลุ่มย่อยและรูปแบบ reply ในวัน 2 ด้วย router ที่ freeze แล้ว เทียบ zero-shot กับ one-day conditioning เพื่อดูว่าตัวอย่างจริงจากวัน 1 เปลี่ยนส่วนต่างระหว่าง router กับ baseline หรือไม่ ถ้าคะแนนทั้งคู่ดีขึ้นเท่ากัน ประโยชน์จากการจัดสรร calls ยังเท่าเดิม
3. **วัดผลตอบแทนเมื่อเพิ่ม calls** ใช้ ABM ที่ K=0 เป็นจุดอ้างอิง แล้ว sweep K/N และต้นทุนจริงบน development ใช้ข้อสรุปเรื่อง elbow เมื่อเห็นซ้ำข้ามเหตุการณ์และ seed และวิเคราะห์ Pareto เมื่อเกิด trade-off ระหว่างความแม่นสองระดับอย่างต่อเนื่อง

| เกณฑ์ | การประเมินร่าง |
| --- | --- |
| Track | **Complex Systems (CS) เหมาะที่สุด** เมื่อผลหลักแสดงว่าการวิวัฒน์กฎตัดสินใจระดับ agent เปลี่ยนรูปแบบที่เกิดจากปฏิสัมพันธ์ทั้งระบบอย่างไร EML เป็นทางเลือกเมื่อโฟกัสไปที่วิธีเรียนรู้ router มากกว่า dynamics ของ timeline [CS scope](https://gecco-2027.sigevo.org/Track?itemId=51) · [EML scope](https://gecco-2027.sigevo.org/Track?itemId=53) |
| Novelty | จุดใหม่ที่ทดสอบคือเลือกใช้ LLM เป็นรายจังหวะใน **closed-loop rollout** และ optimize จาก trajectory ที่ action ก่อนหน้ามีผลต่อสิ่งที่คนถัดไปเห็น HiSim มี fixed-tier hybrid และ TriSim มี learned budget allocation สำหรับ user–item ranking อยู่แล้ว งานนี้ต้องชี้ให้เห็นว่าความต่างเรื่องวงจรป้อนกลับส่งผลต่อการวัดจริง [HiSim](https://aclanthology.org/2024.findings-acl.285/) · [TriSim v3](https://arxiv.org/html/2510.16366v3#S3) |
| Evolutionary contribution | หลักฐานที่ต้องมีคือ GA พบ policy ที่ดีขึ้นด้วยจำนวน rollouts เท่ากัน หรือถึงคุณภาพที่กำหนดด้วยการค้นหาน้อยกว่า random และ local search แล้วตรวจแยกว่ากฎที่ค้นได้ยังใช้ได้บน event ใหม่ หาก GA เสมอกับ random search ข้ออ้างคงอยู่ที่ routing policy [GECCO review criteria](https://gecco-2027.sigevo.org/Call-for-Papers) |
| ความพร้อม | Pipeline ผ่านการทดสอบด้วย trace สังเคราะห์และ OpenRouter แล้ว พร้อมใช้ข้อมูลจริงที่ได้รับอนุญาตใน development pilot ส่วน confirmatory study ต้องผ่าน data audit, human coding และการประเมินความแปรปรวนก่อนกำหนดขนาด holdout หน่วยทดสอบคือเหตุการณ์อิสระ |
| รูปแบบส่ง | ใช้ ACM SigConf 2 คอลัมน์ กระดาษ US Letter แบบ anonymous และ review สำหรับ Full Paper จำกัดเนื้อหา 8 หน้าไม่นับ references และ abstract 200 คำ ส่วน poster-only จำกัด 4 หน้ารวม references กำหนดส่ง abstract ของ full paper 18 ม.ค. 2027 และ full paper หรือ poster 25 ม.ค. 2027 ตามวันที่ประกาศ [Submission instructions](https://gecco-2027.sigevo.org/Paper%2BSubmission%2BInstructions) · [Important dates](https://gecco-2027.sigevo.org/Important-Dates) |
| การส่งจริง | ใช้ร่างนี้เป็นเอกสารทำงาน ผู้เขียนต้องตรวจแหล่งอ้างอิง วิเคราะห์ผล และรับผิดชอบข้อความสุดท้าย เปิดเผย AI ที่ใช้ทำโค้ดหรือทดลองใน Methods และ AI ที่ช่วยเขียนใน Acknowledgments ผู้จัดระบุข้อจำกัดเรื่อง wholesale AI-generated text เตรียม executable code กับคำสั่ง reproduce ตามช่องทางของผู้จัด [Guidance for Authors](https://gecco-2027.sigevo.org/Conference%2BIntegrity%2Band%2BReproducibility:%2BGuidance%2Bfor%2BAuthors) |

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

### วิธีค้นหาที่โค้ดใช้

| วิธี | การทำงาน |
| --- | --- |
| **Steady-state real-valued GA** | เก็บสี่ genome ที่ fitness ต่ำสุด เลือก parent สองตัวด้วย tournament ขนาดสาม แยกสัดส่วนการผสมรายพารามิเตอร์ แล้วเติม Gaussian noise (SD 0.5) ให้พารามิเตอร์หนึ่งตัวแน่นอน และให้ตัวอื่นแต่ละตัวด้วยความน่าจะเป็น 0.15 |
| **Random search** | สุ่ม genome ใหม่แบบ uniform ในขอบเขตเดียวกันหลังสี่จุดเริ่มต้น |
| **Coordinate local search** | เปลี่ยนทีละพารามิเตอร์จาก incumbent ลองทิศบวกและลบ เก็บผลที่ fitness ดีขึ้น เริ่ม step ที่ 1 แล้วลดครึ่งเมื่อวนครบพารามิเตอร์ด้วย step ต่ำสุด 0.125 |

Genome มีสิบค่าในช่วง −2 ถึง 2 ได้แก่ cohort offsets สามค่า context weights สามค่า cohort-specific entropy weights สามค่า และ threshold หนึ่งค่า ค่า pacing คงที่ที่ 2 ทุกวิธีลดค่าเฉลี่ยของ cohort loss และ system loss จาก rollout เต็ม ใช้สี่ genome เริ่มต้นและ rollout seeds ร่วมกันต่อ search seed ส่วน uniform, fixed cohort และ entropy เป็นกฎจัดสรรสายเรียก LLM ที่ใช้เปรียบเทียบกับ policy ที่ค้นได้ [โค้ด genome และ router](../backend/policies.py) · [โค้ด optimizer](../backend/search.py)

## งานก่อนหน้าวัดอะไร

| งาน | วิธีวัด | สิ่งที่นำมาใช้ |
| --- | --- | --- |
| Stonedahl, Anderson & Rand ที่ GECCO Companion 2011 | ใช้ห้า loss สำหรับ calibrate ABM การอ่านข่าวออนไลน์ แล้ววัดทั้ง train และ test การเลือก fitness ส่งผลต่อค่าพารามิเตอร์ที่พบและคุณภาพตาม metric อื่น | เปรียบเทียบ GA ใน objective เดียวกันและทดสอบต่อบนเหตุการณ์ใหม่ พร้อมรายงานแต่ละ metric จริง [Paper](https://doi.org/10.1145/2001858.2001988) |
| Charlton et al. บน Twitter | Calibrate ด้วย simulated moments ของปริมาณโพสต์รายบุคคล ความผันผวนรายวัน และ sentiment รวมของชุมชน | ใช้หลายพฤติกรรมที่วัดจาก trace และตรวจ count ควบคู่กับ distribution [Paper](https://doi.org/10.1098/rsos.160162) |
| OASIS บน X | วัด scale, depth และ max breadth ของการแพร่ข้อมูลตามเวลา แล้วเทียบเส้นกับข้อมูลจริงด้วย normalized RMSE | วัด topology และเวลาแยกกันตามสิ่งที่เก็บได้จริง งานเราใช้ reply subtrees และ reply timing [OASIS §3.2–3.3](https://arxiv.org/html/2411.11581#S3.SS2) |
| HiSim | ระดับ micro ใช้ผล alignment ของ stance, content และ action เช่น F1 และ MAE ระดับ macro วัด attitude bias, diversity error, DTW และ Pearson correlation ของ time series | วัด micro กับ macro แยกกันและคง event clock เดียวกัน สำหรับวัน T+1 การเลื่อน peak ไปหลายชั่วโมงเป็น error ที่ควรวัดตรง ๆ [HiSim §4.2 และ §5](https://arxiv.org/html/2402.16333#S5) |
| Robles et al. | เปรียบเทียบ metaheuristics หลายตัวสำหรับ calibrate แบบจำลอง word-of-mouth หลาย problem instances จากเป้าประวัติศาสตร์ | ให้ทุก optimizer ค้นใน genome space และโจทย์ calibration เดียวกัน แยกผลบน development ออกจาก generalization [Paper](https://doi.org/10.18564/jasss.4606) |
| Hansen et al. / COCO | วัด anytime performance ด้วยคุณภาพตาม budget และจำนวน objective evaluations เพื่อถึง target | ใช้ best-so-far ต่อจำนวน evaluations กับ actual inference spend และให้ target เป็นค่าที่กำหนดจาก pilot ล่วงหน้า [IEEE TEVC](https://doi.org/10.1109/TEVC.2022.3210897) |

### ตัวอย่างจาก GECCO 2026

ทั้งสี่เรื่องอยู่ในรายชื่อ accepted full papers และข้อสรุปด้านวิธีทดลองด้านล่างมาจากต้นฉบับที่ผู้เขียนเผยแพร่ [Accepted papers](https://gecco-2026.sigevo.org/Accepted%2BPapers)

| งาน | หลักฐานในงาน | สิ่งที่จะใช้กับ DEEDY |
| --- | --- | --- |
| **Chaturvedi et al. · Complex Systems** | วิวัฒน์ recurrent controller ของ forager ด้วย CMA-ES จากนั้นปิดการรับรู้ agent อื่นภายใต้เงื่อนไขเริ่มต้นเดียวกัน และวัด mean nearest-neighbor distance ตามเวลา งานยังทดลองตรึง internal state ในการทดลองย่อย | รัน GA router และ uniform ที่ freeze แล้วใน feed ปกติและ feed delay เท่ากัน วัดความต่างของ routing gain และนับโอกาสเห็น reply target เพื่ออธิบายผลของการเปลี่ยน visibility ภายใน simulator [Paper §3–4](https://arxiv.org/html/2510.18886v2#S3) · [Proceedings](https://doi.org/10.1145/3795095.3805114) |
| **Ye et al., Block-Bench · Benchmarking** | วัด best-so-far และจำนวน function evaluations บนโจทย์ที่ควบคุมโครงสร้างได้ อันดับวิธีค้นหาเปลี่ยนเมื่อเปลี่ยน interaction ระหว่างบล็อก | ทำ fixture เพิ่มที่รู้ล่วงหน้าว่าการเรียก LLM ตรง cohort หรือเวลาใดมีผลกับ thread แล้วตรวจ fitness และ routing ที่เกิดจริง รายงานผลราย event และ spread ข้าม search seeds เมื่อรันข้อมูลจริง [Paper §4.1](https://arxiv.org/html/2604.06973v1#S4.SS1) · [Proceedings](https://doi.org/10.1145/3795095.3805071) |
| **Bouzidi et al., SONATA · Evolutionary Machine Learning** | เทียบกับ NSGA-II พื้นฐานโดยใช้วิธีตั้งประชากร การประเมิน fitness การเก็บ elite และงบค้นหาเดียวกัน พร้อมรายงานผลแยกตาม search space | คง genome space และงบประเมินเดียวกันสำหรับ GA, random และ coordinate search รวมค่า reevaluation ของ checkpoint หากต้องการอ้างว่าการผสม parent ให้ประโยชน์ ให้เปรียบเทียบกับ GA แบบ mutation-only ที่คง population และงบเท่ากัน [Preprint §VI](https://arxiv.org/html/2402.13204v1#S6) · [Proceedings](https://doi.org/10.1145/3795095.3805189) |
| **Da Ros et al. · Benchmarking and Reproducibility** | ใช้ checklist ตรวจว่ารายงานวิธีทดลอง ผล และ artifact ของงาน GECCO ชัดพอให้ทำซ้ำหรือไม่ รวมถึงทดลองรัน artifact ที่เข้าถึงได้ | เตรียม config, seeds, model/provider, ledger และคำสั่งตรวจผลจาก trace ที่บันทึกไว้ ให้ replay ตัวอย่างได้โดยไม่ใช้ API key พร้อมระบุชุดข้อมูลและสิทธิ์ที่ต้องใช้สำหรับทำซ้ำผลหลัก [Paper §5.4](https://arxiv.org/html/2602.07059v1#S5.SS4) · [Proceedings](https://doi.org/10.1145/3795095.3805069) |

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

## สถานะการทดลองและหลักฐานที่ยังขาด

**ทดสอบแล้ว** ผ่าน unit tests ทั้งเจ็ดและ replay 254 rollouts บน fixture X และ Facebook แบบ offline ส่วน live smoke test ใช้ X สังเคราะห์ มี calibration, selection และ holdout อย่างละหนึ่งเหตุการณ์ Replay ครบ 67 rollouts ใช้ OpenRouter 62 calls ตามแผนโดยไม่มี fallback และมีค่าใช้จ่ายรายงานรวม 0.0101196 USD โมเดลตอบ reply 61 ครั้งและ comment หนึ่งครั้ง มี 12 calls ที่เข้าเงื่อนไข forced by the remaining quota การเทียบ optimizer ในรอบนี้มีห้า evaluations ต่อวิธี ซึ่งสี่ evaluations แรกมาจาก initialization เดียวกัน และมี search seed เดียว ตัวเลขชุดนี้ตรวจการทำงานของ pipeline เท่านั้น [คำสั่งรันและ replay](README.md)

1. **Development pilot บนข้อมูลจริง** ใช้ trace ที่ได้รับอนุญาต ตรวจเวลาสองวัน parent edges, pseudonymous actor keys, pre-event lookback และสิทธิ์ส่งข้อความให้ inference endpoint คำสั่ง audit รายงานจำนวน observed replies, subtree roots และผู้เขียนต่อ cohort พร้อมเหตุผลที่ไม่ผ่านขั้นต่ำตามที่ผู้วิจัยกำหนด ใช้เกณฑ์เดียวกันใน pilot และ study และบันทึกเหตุการณ์ที่ตัดออก [ตัวตรวจข้อมูล](../backend/diagnostics.py)
2. **ตรวจตัววัดก่อน search เต็มรูปแบบ** ให้ผู้ประเมินสองคนอ่านข้อความกับ immediate parent แบบ blind เก็บ provenance แยก แล้วใช้ coding audit วัด agreement และความคลาดเคลื่อนของ lexical classifier แยก observed, ABM และ LLM รวมทั้งแพลตฟอร์มและ cohort ที่มีตัวอย่างพอ หาก classifier มีความคลาดเคลื่อนต่างกันมาก ให้ปรับวิธี coding บน development ก่อน freeze [โค้ด scoring และ human audit](../backend/metrics.py)
3. **วัดความยากของการค้นหา** รัน ABM และ uniform เพื่อดูต้นทุน แล้วใช้ pilot ประเมิน genome เดิมซ้ำหลาย rollout seeds รายงาน spread ภายใน seed เดียวและระหว่าง seed ดูสัดส่วน forced calls และจำนวน genome ต่างกันที่เลือก slot ชุดเดียวกันใน panel เดียว ก่อนล็อก K/N และจำนวน evaluations ระดับ budget ที่ต่างกันอาจสร้างโจทย์ค้นหาคนละแบบ [คำสั่ง pilot](README.md#prepare-an-empirical-study)
4. **ล็อก holdout และเกณฑ์ตีความ** เลือกจำนวน independent events จากความแปรปรวนราย event ใน pilot และกำหนด minimum meaningful gain ของทั้งสอง endpoint ล่วงหน้า ใช้หลาย rollout seeds ต่อ event และหลาย search seeds ต่อ optimizer รายงานว่า GA ถึง target ด้วย evaluations หรือต้นทุนเท่าไร และวัดคุณภาพของ policy ที่ freeze แล้วบนเหตุการณ์ใหม่ ต่อให้ routing ดีขึ้น ข้ออ้างว่า GA เพิ่มคุณค่าต้องมีหลักฐานแยกเมื่อเทียบกับ search controls
5. **เตรียมผลหลักสำหรับ Complex Systems** แสดงผล cohort และ macro คู่กัน รวม count errors และผลราย platform เพิ่มรูปที่วัดผลต่างของ routing gain ระหว่าง normal กับ delayed feed พร้อมสรุป slots ที่มี reply target, การกระจาย calls และ forced calls ส่วน conditioning และ budget sweep เป็นผลรอง ค่าเหล่านี้ตอบว่าการจัดสรร inference เปลี่ยน dynamics ใน simulator อย่างไร
