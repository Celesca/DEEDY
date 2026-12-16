# สถานะงาน (2026-12-16)
ดีไซน์และทุกการแก้: `DESIGN.md` (Amendment 1-5c). ผลรอบ 1-2: `results/goal_metrics.txt`, `results/goal_metrics.csv`, `results/judge_gemma3-12b.json`

## วิธีล่าสุด: Persona -> ประเมิน -> เลือกร่าง (Amendment 4-5c)
`run_bridge.py` + `run_bridge2.py` (ประเมิน 5 รอบ, 8 ร่างต่อคน) -> `label_text.py` -> `final_select.py` (arm E_persona / E_random) -> `evaluate_real.py`
เปิดโมเดล+รัน+ปิด: `bash scripts/with_model.sh qwen|gemma "<คำสั่ง>"`
รันครบทั้ง Qwen3-8B และ Gemma-3-12B. ผล: `results/final_select.txt`, `results/goal_metrics.csv`; ตรวจซ้ำอิสระ: `reviews/verification.md`
คลังร่างพร้อมป้ายสำหรับ QD/Pareto: `results/pool_*.jsonl` + `results/labels.jsonl`

## ข้อควรระวังเวลาอ้างผล
- ป้าย "ผู้ตรวจอิสระ" 150 ข้อทำโดย AI agent ไม่ใช่คน ต้องให้คนไทยตรวจก่อนลงเปเปอร์
- รายการ "มุมที่ทำให้ไม่พอใจ" ใน `run_real.py` เขียนหลังเห็นคอมเมนต์จริงแล้ว (มีข้อความสะอาดและวิธีนำเสนอ ซึ่งตรงกับดราม่า Gelato) ควรให้คนที่ไม่เคยเห็นข้อมูลเขียนใหม่
- ตัวตัดสินจับคู่ (Gemma) ใช้ไม่ได้: เลือกข้อความปลอมว่าเป็นคนจริงเกิน 50% ในหลาย arm
- เลขหลักคำนวณซ้ำด้วยโค้ดแยกแล้ว: `reviews/verification.md`; `scripts/evaluate.py` เป็นของก่อน Amendment 1 อย่าใช้
- GECCO 2027: abstract 18 ม.ค., full paper 25 ม.ค. 2027; track EML; งานยังไม่มี evolutionary computation

## ชุดทดสอบภาษาอังกฤษ (`en/`)
แผนล็อกแล้วก่อนเก็บคอมเมนต์ (`en/PLAN.md`, `en/LOCK.txt`). รัน baseline A/B และการประเมินแล้ว เหลือเก็บคอมเมนต์จริง (`en/fetch_comments.py` ต้องมี `YOUTUBE_API_KEY`) แล้วจึงเขียนและให้คะแนน arm C/D
