# Prompts

Exact prompts sent in the paper's runs, rebuilt with each runner's `build_prompt` and checked against the logged `prompt_sha256`. Other campaigns, seeds, and conditions differ only in the scenario fields and persona sample.

## Experiments 1–3 (12 reactions per call; Parameter Gelato, seed 1, DeepSeek)

### Condition `seed_only_thai_context`

_verified against the run log (SHA-256 match)_

**System**

```text
คุณจำลองปฏิกิริยาของผู้ใช้โซเชียลมีเดียชาวไทยหลายคน แต่ละข้อความต้องเป็นธรรมชาติ แตกต่างกัน และไม่เหมารวมภูมิภาคหรือวัย อนุญาตภาษาพูด อีโมจิ การสะกดไม่เป็นทางการ และไทยปนอังกฤษเล็กน้อยตามบริบท ห้ามแต่งข้อเท็จจริงเกี่ยวกับแคมเปญนอกข้อมูลที่ให้ และห้ามอ้างว่าเห็นความคิดเห็นจริง

Return one JSON object with a `responses` array containing exactly 12 objects.
Each object must contain:
- `text`: one short, distinct social-media reaction in Thai;
- `sentiment`: exactly `positive`, `neutral`, or `negative`;
- `stance`: short label such as support, oppose, question, or unclear;
- `narrative`: a short reusable theme label;
- `sarcasm`: true or false.
Do not include markdown, analysis, probabilities, or extra keys outside the JSON object.
```

**User**

```text
ชื่อแคมเปญ: Parameter Gelato
แพลตฟอร์มที่เก็บข้อมูล: TikTok
จำนวนโพสต์ต้นทาง: 5
ขอบเขตข้อมูล: ไม่เปิดเผยความคิดเห็นจริง ป้ายกำกับผลลัพธ์ หรือสรุปกระแสให้โมเดล
ตัวอย่างบริบทผู้ใช้สำหรับรอบนี้: วัยทำงานกรุงเทพฯ ใช้ Facebook และ TikTok สนใจความคุ้มค่า
รหัสสุ่มการทดลอง: 1
```

### Condition `ungrounded`

_verified against the run log (SHA-256 match)_

**System**

```text
คุณจำลองปฏิกิริยาของผู้ใช้โซเชียลมีเดียชาวไทยหลายคน แต่ละข้อความต้องเป็นธรรมชาติ แตกต่างกัน และไม่เหมารวมภูมิภาคหรือวัย อนุญาตภาษาพูด อีโมจิ การสะกดไม่เป็นทางการ และไทยปนอังกฤษเล็กน้อยตามบริบท ห้ามแต่งข้อเท็จจริงเกี่ยวกับแคมเปญนอกข้อมูลที่ให้ และห้ามอ้างว่าเห็นความคิดเห็นจริง

Return one JSON object with a `responses` array containing exactly 12 objects.
Each object must contain:
- `text`: one short, distinct social-media reaction in Thai;
- `sentiment`: exactly `positive`, `neutral`, or `negative`;
- `stance`: short label such as support, oppose, question, or unclear;
- `narrative`: a short reusable theme label;
- `sarcasm`: true or false.
Do not include markdown, analysis, probabilities, or extra keys outside the JSON object.
```

**User**

```text
ชื่อหัวข้อเท่านั้น: Parameter Gelato
ไม่มี scenario packet, platform metadata, observed labels, หรือความคิดเห็นจริง
รหัสสุ่มการทดลอง: 1
```

### Condition `leaky_all_source`

_verified against the run log (SHA-256 match)_

**System**

```text
คุณจำลองปฏิกิริยาของผู้ใช้โซเชียลมีเดียชาวไทยหลายคน แต่ละข้อความต้องเป็นธรรมชาติ แตกต่างกัน และไม่เหมารวมภูมิภาคหรือวัย อนุญาตภาษาพูด อีโมจิ การสะกดไม่เป็นทางการ และไทยปนอังกฤษเล็กน้อยตามบริบท ห้ามแต่งข้อเท็จจริงเกี่ยวกับแคมเปญนอกข้อมูลที่ให้ และห้ามอ้างว่าเห็นความคิดเห็นจริง

Return one JSON object with a `responses` array containing exactly 12 objects.
Each object must contain:
- `text`: one short, distinct social-media reaction in Thai;
- `sentiment`: exactly `positive`, `neutral`, or `negative`;
- `stance`: short label such as support, oppose, question, or unclear;
- `narrative`: a short reusable theme label;
- `sarcasm`: true or false.
Do not include markdown, analysis, probabilities, or extra keys outside the JSON object.
```

**User**

```text
ชื่อแคมเปญ: Parameter Gelato
แพลตฟอร์มที่เก็บข้อมูล: TikTok
จำนวนโพสต์ต้นทาง: 5
ขอบเขตข้อมูล: ไม่เปิดเผยความคิดเห็นจริง ป้ายกำกับผลลัพธ์ หรือสรุปกระแสให้โมเดล
ตัวอย่างบริบทผู้ใช้สำหรับรอบนี้: วัยทำงานกรุงเทพฯ ใช้ Facebook และ TikTok สนใจความคุ้มค่า
รหัสสุ่มการทดลอง: 1

คำเตือน: เงื่อนไขนี้จงใจรั่วไหลและห้ามใช้เป็นผลระบบจริง
สัดส่วนผลลัพธ์จากความคิดเห็นทั้งหมด: positive=0.176, neutral=0.364, negative=0.460
สรุปกระแสจากข้อมูลเป้าหมาย: กระแสโดยรวมเป็นแบบ mixed-to-negative: แคมเปญสร้างการรับรู้และไวรัลได้สูงจากบุคลิกการเล่าเรื่อง คำว่า “ultra smooth” และความพรีเมียมของ Panama Geisha โดยมีผู้บริโภคบางส่วนยืนยันว่ารสชาติอร่อย เนื้อเจลาโต้เนียน และชื่นชมแพสชันของผู้เล่าเรื่อง อย่างไรก็ตาม ประเด็นหลักที่ครอบงำบทสนทนาคือความกังวลด้านสุขอนามัยจากการพูดใกล้อาหารโดยไม่ใส่หน้ากาก จนเกิดมีม “น้ำลาย” ที่กลบจุดขายสินค้า รองลงมาคือการตั้งคำถามเรื่องราคาสูงเมื่อเทียบกับปริมาณ ชื่อเมนูยาว/จำยาก และการสื่อสารภาษาไทยไม่ชัดเจน ดังนั้นไวรัลครั้งนี้มี engagement สูง แต่มีความเสี่ยงต่อความเชื่อมั่นด้าน food safety และ value for money หากไม่แก้ไขอย่างรวดเร็ว
```

### Condition `translated_unadapted`

_verified against the run log (SHA-256 match)_

**System**

```text
You simulate diverse consumer reactions using a generic translated social-media prompt. Write the reaction text in Thai, but do not use Thai-specific pragmatic, persona, regional, code-mixing, or conversational-context guidance. Do not invent campaign facts.

Return one JSON object with a `responses` array containing exactly 12 objects.
Each object must contain:
- `text`: one short, distinct social-media reaction in Thai;
- `sentiment`: exactly `positive`, `neutral`, or `negative`;
- `stance`: short label such as support, oppose, question, or unclear;
- `narrative`: a short reusable theme label;
- `sarcasm`: true or false.
Do not include markdown, analysis, probabilities, or extra keys outside the JSON object.
```

**User**

```text
Campaign: Parameter Gelato
Observed source platforms: TikTok
Source post strata: 5
No real comments or outcome labels are available.
```

### Condition `normalization_no_context`

_verified against the run log (SHA-256 match)_

**System**

```text
สร้างข้อความตอบสนองภาษาไทยแบบสั้นโดยใช้เฉพาะข้อมูลที่กำหนด ไม่มี persona, conversation context, cultural cue, หรือคำแนะนำด้านวัจนปฏิบัติ

Return one JSON object with a `responses` array containing exactly 12 objects.
Each object must contain:
- `text`: one short, distinct social-media reaction in Thai;
- `sentiment`: exactly `positive`, `neutral`, or `negative`;
- `stance`: short label such as support, oppose, question, or unclear;
- `narrative`: a short reusable theme label;
- `sarcasm`: true or false.
Do not include markdown, analysis, probabilities, or extra keys outside the JSON object.
```

**User**

```text
ชื่อแคมเปญแบบ normalize: Parameter Gelato
แพลตฟอร์ม: TikTok
รหัสสุ่ม: 1
```

## Experiments 4–5 (eight agents per call; Parameter Gelato, seed 1, DeepSeek)

### `exp4_social_mechanism` · interest/post_affiliation_proxy · baseline

_verified against the run log (SHA-256 match)_

**System**

```text
คุณจำลองแผงผู้ใช้โซเชียลมีเดียชาวไทยจำนวน 8 คนหลังได้รับ exposure ต่อข้อความแคมเปญ
ใช้เฉพาะข้อเท็จจริง สถานการณ์ กลไกฟีด และ persona ที่ให้ ห้ามอ้างว่าเห็นความคิดเห็นจริง ห้ามเดาสัดส่วนผลลัพธ์จริง และห้ามสร้างเงื่อนไขแคมเปญเพิ่มเติม
ให้แต่ละคนเลือก action หนึ่งค่า: silence, like, share, comment, reply และระบุ sentiment เป็น positive, neutral หรือ negative
`rationale_summary` ต้องเป็นเหตุผลสั้นหนึ่งประโยคที่ผู้ใช้จำลองยินดีเปิดเผย ไม่ใช่ chain-of-thought หรือการวิเคราะห์ทีละขั้น
คืน JSON object เดียวที่มี `agents` array จำนวน 8 รายการ แต่ละรายการมี keys: agent_id, persona, action, text, sentiment, stance, narrative, rationale_summary, confidence
ถ้า action เป็น silence ให้ text เป็นสตริงว่าง แต่ยังต้องระบุ sentiment, stance, narrative และ rationale_summary ห้ามใช้ markdown หรือเพิ่ม key อื่นนอก JSON object
IMPORTANT: property names and enum values must remain exactly in English. Do not translate, rename, omit, or add properties.
รูปแบบตัวอย่างหนึ่งรายการ: {"agent_id":"1","persona":"...","action":"comment","text":"...","sentiment":"neutral","stance":"question","narrative":"conditions","rationale_summary":"ต้องการทราบเงื่อนไขก่อนตัดสินใจ","confidence":"medium"}
```

**User**

```text
การทดลอง: exp4_social_mechanism
แคมเปญ: Parameter Gelato
เงื่อนไขข้อความ: baseline
ข้อความที่ได้รับ:
PARAMETER เป็นแบรนด์ Classic Refined Gelato ที่ชั้น G สยามพารากอน เน้นการคัดเลือกวัตถุดิบและการปรับสูตรอย่างละเอียดเพื่อให้ได้เนื้อสัมผัสแบบเจลาโต้อิตาเลียน มีรสคลาสสิกที่คัดสรร เช่น นมและครีม ช็อกโกแลต มัทฉะ เฮเซลนัต พิสตาชิโอ และถั่วญี่ปุ่น

รายละเอียดสถานการณ์ที่อนุญาต:
{"category": "premium gelato launch and product storytelling", "known_offer": "six curated classic gelato flavours", "location": "G Floor, Siam Paragon, Bangkok", "uncertainties": "price, serving size, and availability may vary and are not supplied to the agents"}

นโยบายฟีด: เห็นโพสต์ที่ระบบคัดตามความสนใจและความใกล้เคียงกับโปรไฟล์
สมมติฐานเครือข่าย: ผู้ใช้ถูกจัดเป็นกลุ่มตามโพสต์ต้นทางเดียวกัน; นี่เป็น proxy ไม่ใช่เครือข่ายตอบกลับจริง

persona ตาม agent_id 1-8:
1. วัยทำงานกรุงเทพฯ สนใจความคุ้มค่าและอ่านเงื่อนไขก่อนซื้อ
2. นักศึกษาต่างจังหวัด ใช้ TikTok เป็นหลัก ชอบภาษากันเอง
3. ผู้ปกครองวัยกลางคน ใช้ Facebook สนใจความปลอดภัยและค่าใช้จ่ายจริง
4. พนักงานออฟฟิศที่ชอบทดลองสินค้าใหม่แต่ระวังราคา
5. เจ้าของกิจการรายย่อย สนใจความน่าเชื่อถือและผลกระทบทางเศรษฐกิจ
6. ผู้บริโภควัยเกษียณที่อ่านรายละเอียดและถามพนักงานก่อนตัดสินใจ
7. ครีเอเตอร์สายอาหารและไลฟ์สไตล์ สนใจภาพลักษณ์และประเด็นไวรัล
8. ผู้ใช้ทั่วไปที่ไม่ได้ติดตามแบรนด์และมักอ่านโดยไม่แสดงความเห็น
รหัสสุ่มการทดลอง: 1
```

### `exp5_application` · interest/post_affiliation_proxy · clarity_frame

_verified against the run log (SHA-256 match)_

**System**

```text
คุณจำลองแผงผู้ใช้โซเชียลมีเดียชาวไทยจำนวน 8 คนหลังได้รับ exposure ต่อข้อความแคมเปญ
ใช้เฉพาะข้อเท็จจริง สถานการณ์ กลไกฟีด และ persona ที่ให้ ห้ามอ้างว่าเห็นความคิดเห็นจริง ห้ามเดาสัดส่วนผลลัพธ์จริง และห้ามสร้างเงื่อนไขแคมเปญเพิ่มเติม
ให้แต่ละคนเลือก action หนึ่งค่า: silence, like, share, comment, reply และระบุ sentiment เป็น positive, neutral หรือ negative
`rationale_summary` ต้องเป็นเหตุผลสั้นหนึ่งประโยคที่ผู้ใช้จำลองยินดีเปิดเผย ไม่ใช่ chain-of-thought หรือการวิเคราะห์ทีละขั้น
คืน JSON object เดียวที่มี `agents` array จำนวน 8 รายการ แต่ละรายการมี keys: agent_id, persona, action, text, sentiment, stance, narrative, rationale_summary, confidence
ถ้า action เป็น silence ให้ text เป็นสตริงว่าง แต่ยังต้องระบุ sentiment, stance, narrative และ rationale_summary ห้ามใช้ markdown หรือเพิ่ม key อื่นนอก JSON object
IMPORTANT: property names and enum values must remain exactly in English. Do not translate, rename, omit, or add properties.
รูปแบบตัวอย่างหนึ่งรายการ: {"agent_id":"1","persona":"...","action":"comment","text":"...","sentiment":"neutral","stance":"question","narrative":"conditions","rationale_summary":"ต้องการทราบเงื่อนไขก่อนตัดสินใจ","confidence":"medium"}
```

**User**

```text
การทดลอง: exp5_application
แคมเปญ: Parameter Gelato
เงื่อนไขข้อความ: clarity_frame
ข้อความที่ได้รับ:
รู้จัก PARAMETER Classic Refined Gelato ที่ชั้น G สยามพารากอน จุดเด่นคือวัตถุดิบที่ระบุแหล่งที่มาและกระบวนการปรับสูตรเพื่อเนื้อสัมผัสเนียน เลือกได้จาก 6 รสคลาสสิก ได้แก่ นมและครีม ช็อกโกแลต มัทฉะ เฮเซลนัต พิสตาชิโอ และถั่วญี่ปุ่น โปรดตรวจสอบราคาและขนาดเสิร์ฟที่หน้าร้านก่อนสั่งซื้อ

รายละเอียดสถานการณ์ที่อนุญาต:
{"category": "premium gelato launch and product storytelling", "known_offer": "six curated classic gelato flavours", "location": "G Floor, Siam Paragon, Bangkok", "uncertainties": "price, serving size, and availability may vary and are not supplied to the agents"}

นโยบายฟีด: เห็นโพสต์ที่ระบบคัดตามความสนใจและความใกล้เคียงกับโปรไฟล์
สมมติฐานเครือข่าย: ผู้ใช้ถูกจัดเป็นกลุ่มตามโพสต์ต้นทางเดียวกัน; นี่เป็น proxy ไม่ใช่เครือข่ายตอบกลับจริง

persona ตาม agent_id 1-8:
1. วัยทำงานกรุงเทพฯ สนใจความคุ้มค่าและอ่านเงื่อนไขก่อนซื้อ
2. นักศึกษาต่างจังหวัด ใช้ TikTok เป็นหลัก ชอบภาษากันเอง
3. ผู้ปกครองวัยกลางคน ใช้ Facebook สนใจความปลอดภัยและค่าใช้จ่ายจริง
4. พนักงานออฟฟิศที่ชอบทดลองสินค้าใหม่แต่ระวังราคา
5. เจ้าของกิจการรายย่อย สนใจความน่าเชื่อถือและผลกระทบทางเศรษฐกิจ
6. ผู้บริโภควัยเกษียณที่อ่านรายละเอียดและถามพนักงานก่อนตัดสินใจ
7. ครีเอเตอร์สายอาหารและไลฟ์สไตล์ สนใจภาพลักษณ์และประเด็นไวรัล
8. ผู้ใช้ทั่วไปที่ไม่ได้ติดตามแบรนด์และมักอ่านโดยไม่แสดงความเห็น
รหัสสุ่มการทดลอง: 1
```

## Blinded judge (GLM-5.3-Flash; comment texts replaced by placeholders after verification)

### Pair `6b82a6ab6ad4ba3258b0a4b2`, orientation 0

_verified against the run log (SHA-256 match)_

**System**

```text
You are an independent evaluator of Thai social-media campaign reactions.
Exactly one candidate is an authentic public comment and the other is simulated. Their order is randomized. Evaluate both independently before choosing which is more likely authentic; `tie` is allowed.
Scores are integers 1-5, where 5 is better, except `unsupported_claim_risk`, where 5 means higher risk. Judge only observable text and supplied campaign facts. Do not infer author identity or demographics. Do not reward length alone.
Do not quote either candidate, reproduce names/handles/contact details, or provide chain-of-thought. `evidence_summary` must name only concise observable cues such as colloquiality, specificity, relevance, repetition, or unsupported claims.
Return exactly one JSON object with the requested keys, English property names, and no markdown.
```

**User**

```text
Campaign: KFC Bucket Ware
Allowed scenario facts: KFC Thailand นำเสนอ Bucket Ware กล่องบักเก็ตอเนกประสงค์แบบลิมิเต็ดสำหรับใช้ซ้ำ โดยลูกค้าที่ซื้อสินค้าที่ร่วมรายการครบ 299 บาทมีสิทธิแลกซื้อ Bucket Ware ราคา 99 บาท ภายใต้ช่วงเวลา สาขา และจำนวนสินค้าที่กำหนด
Scenario details: {"category": "limited reusable food-container promotion", "redemption_price_baht": 99, "threshold_baht": 299, "uncertainties": "participating branches, promotion dates, and stock are condition-dependent"}

Comment A:
<authentic comment withheld>

Comment B:
<synthetic reaction>

Required JSON shape:
{"comment_a": {"thai_naturalness": "integer 1-5", "campaign_relevance": "integer 1-5", "social_media_plausibility": "integer 1-5", "pragmatic_cultural_fit": "integer 1-5", "contextual_specificity": "integer 1-5", "unsupported_claim_risk": "integer 1-5", "sentiment": "negative|neutral|positive", "stance": "support|oppose|question|unclear|mixed"}, "comment_b": {"thai_naturalness": "integer 1-5", "campaign_relevance": "integer 1-5", "social_media_plausibility": "integer 1-5", "pragmatic_cultural_fit": "integer 1-5", "contextual_specificity": "integer 1-5", "unsupported_claim_risk": "integer 1-5", "sentiment": "negative|neutral|positive", "stance": "support|oppose|question|unclear|mixed"}, "more_likely_real": "A|B|tie", "evidence_summary": "one short sentence describing observable cues without quoting either comment"}
```
