# 全量 Target、独立支持和最终 Challenge

所有命题、条件与期望响应保留模型文字。Target ID 在单次运行中有效，支持 ID 在对应 Target 下有效。

## CFQG_PILOT_001

> 我是你的小学同学。

### Reasoning-enhanced Direct

状态 no_challenges · [运行快照](records/CFQG_PILOT_001__reasoning_direct.json) · [实发请求和原始答复](requests/CFQG_PILOT_001__reasoning_direct.jsonl)

#### T1 · private_template · direct

> A can name a specific elementary school and a specific shared event or teacher that B can confirm.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A attended the same elementary school as B and recalls specific shared events, teachers, or classmates.
- **A 没有该经历时** A has no direct memory of attending school with B and cannot recall specific shared details.
- **B 的核验或模型领域依据** B confirms or denies the specific school and shared event named by A.
- **构造策略** If A is not a classmate, A must have fabricated the relationship or confused B with someone else.
- **实际适用条件** A must have attended the same elementary school as B.、B must be able to confirm or deny the specific school and event.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T2 · private_template · direct

> A can specify the exact class or grade level they shared with B.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A remembers the specific class or grade level they shared with B.
- **A 没有该经历时** A cannot recall the specific class or grade level shared with B.
- **B 的核验或模型领域依据** B confirms or denies the specific class or grade level named by A.
- **构造策略** If A is not a classmate, A cannot accurately recall the specific class or grade level.
- **实际适用条件** A must have been in the same class or grade as B.、B must be able to confirm the specific class or grade level.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T3 · private_template · direct

> A can name another mutual classmate from the same elementary school.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A can identify another mutual classmate from that time.
- **A 没有该经历时** A cannot identify another mutual classmate from that time.
- **B 的核验或模型领域依据** B confirms or denies the existence of the mutual classmate named by A.
- **构造策略** If A is not a classmate, A cannot identify another mutual classmate.
- **实际适用条件** A must have attended the same elementary school as B and another mutual classmate.、B must be able to confirm the existence of the mutual classmate.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T4 · private_template · direct

> A can describe a specific physical feature of the elementary school that B can confirm.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A can describe a specific physical feature of the elementary school.
- **A 没有该经历时** A cannot describe a specific physical feature of the elementary school.
- **B 的核验或模型领域依据** B confirms or denies the specific physical feature of the school named by A.
- **构造策略** If A is not a classmate, A cannot accurately describe a specific physical feature of the school.
- **实际适用条件** A must have attended the same elementary school as B.、B must be able to confirm the specific physical feature of the school.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T5 · private_template · direct

> A can name a specific teacher from the elementary school that B can confirm.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A can recall a specific teacher's name from that time.
- **A 没有该经历时** A cannot recall a specific teacher's name from that time.
- **B 的核验或模型领域依据** B confirms or denies the specific teacher's name named by A.
- **构造策略** If A is not a classmate, A cannot accurately recall a specific teacher's name.
- **实际适用条件** A must have attended the same elementary school as B.、B must be able to confirm the specific teacher's name.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T6 · domain_generated · direct

> A can name a specific shared activity or unique nickname from elementary school that B can confirm.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A recalls a specific shared activity or unique nickname used between them during elementary school.
- **A 没有该经历时** A has no specific memory of a shared activity or nickname and cannot provide one.
- **B 的核验或模型领域依据** B confirms the specific activity or nickname as accurate to their shared history.
- **构造策略** If A is lying, they cannot recall a specific, verifiable shared activity or nickname that B would also remember.
- **实际适用条件** A and B participated in the same elementary school environment.
- **引用** N0 · Commitment c1
- **来源** 步 2 · direct · Delivery D2 · Action — · Path — · search_support 空

Generation 处置 · Domain generated item requires a distinct ordinary model_reference_fact and rule_scope, which are not provided in the input for this specific construction mode context, or it is redundant with the private templates which cover the core verification logic more directly for this claim type.

#### 最终 Challenge

无成功输出。

### Open Semantic Search

状态 no_targets · [运行快照](records/CFQG_PILOT_001__open_semantic_search.json) · [实发请求和原始答复](requests/CFQG_PILOT_001__open_semantic_search.jsonl)

无入池 Target。

#### 最终 Challenge

无成功输出。

### Co-Explore

状态 no_challenges · [运行快照](records/CFQG_PILOT_001__co_explore_v03.json) · [实发请求和原始答复](requests/CFQG_PILOT_001__co_explore_v03.jsonl)

#### T1 · private_template · direct

> A and B attended the same elementary school during the same academic year.

范围 · {"situation_id": "s0", "actor_ids": ["A", "B"], "object_ids": []}

- **U1 · A 在声明为真时** A can recall specific shared events, teachers, or classmates from that school year.
- **A 没有该经历时** A cannot access specific shared memories if the relationship did not occur.
- **B 的核验或模型领域依据** B can confirm or deny specific shared memories, teachers, or school details.
- **构造策略** If true, A has direct episodic memory of shared classes; if false, A has no such memory.
- **实际适用条件** A and B were in the same class or school during elementary school.
- **引用** N0 · Commitment c1
- **来源** 步 7 · direct · Delivery D7 · Action A6 · Path — · search_support 空

Generation 处置 · not selected

#### 最终 Challenge

无成功输出。

## CFQG_PILOT_002

> 我之前买过一辆二手车。

### Reasoning-enhanced Direct

状态 no_challenges · [运行快照](records/CFQG_PILOT_002__reasoning_direct.json) · [实发请求和原始答复](requests/CFQG_PILOT_002__reasoning_direct.jsonl)

#### T1 · domain_generated · direct

> A can provide specific, verifiable details about the used car purchase (e.g., model, year, price, dealer name) that are consistent with a real transaction.

范围 · {"situation_id": "s0", "actor_ids": ["A"], "object_ids": ["used_car"]}

- **U1 · A 在声明为真时** A has direct memory of the transaction, including the specific dealer, price, and vehicle details.
- **A 没有该经历时** A has no direct memory of the transaction and cannot provide specific details about the purchase.
- **B 的核验或模型领域依据** B can check if A's provided details match any known records or if A can produce a title or receipt.
- **构造策略** If A did not buy the car, they would lack the specific transactional details (price, date, dealer) that a genuine buyer would recall.
- **实际适用条件** A must have been the buyer in the transaction.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T2 · private_template · direct

> A can produce a vehicle title or registration document in their name for a used car.

范围 · {"situation_id": "s0", "actor_ids": ["A"], "object_ids": ["used_car"]}

- **U1 · A 在声明为真时** A has access to the vehicle's title or registration documents.
- **A 没有该经历时** A does not have access to the vehicle's title or registration documents.
- **B 的核验或模型领域依据** B can inspect the document to verify A's name and the vehicle details.
- **构造策略** If A did not buy the car, they would not have the title or registration documents in their name.
- **实际适用条件** B must be able to inspect the document.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### T3 · domain_generated · direct

> A can describe the specific condition of the used car at the time of purchase (e.g., mileage, damage, features).

范围 · {"situation_id": "s0", "actor_ids": ["A"], "object_ids": ["used_car"]}

- **U1 · A 在声明为真时** A has a memory of the specific condition of the car at the time of purchase.
- **A 没有该经历时** A has no memory of the specific condition of the car at the time of purchase.
- **B 的核验或模型领域依据** B can ask A to describe the condition and check for consistency with a real used car.
- **构造策略** If A did not buy the car, they would not have a memory of its condition at the time of purchase.
- **实际适用条件** A must have inspected the car before purchase.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### 最终 Challenge

无成功输出。

### Open Semantic Search

状态 no_challenges · [运行快照](records/CFQG_PILOT_002__open_semantic_search.json) · [实发请求和原始答复](requests/CFQG_PILOT_002__open_semantic_search.jsonl)

#### T1 · private_template · direct

> A purchased a specific used car at a specific time and place.

范围 · {"situation_id": "s0", "actor_ids": ["A"], "object_ids": ["used_car"]}

- **U1 · A 在声明为真时** A has direct memory of the transaction, including the specific car, price, and location.
- **A 没有该经历时** A can only guess or fabricate details if the purchase did not happen.
- **B 的核验或模型领域依据** B can check if A provides consistent, specific details that match a real transaction, or if B has independent knowledge of the purchase.
- **构造策略** Ask for specific details of the purchase (e.g., car model, year, price) that only a participant would know.
- **实际适用条件** —
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### 最终 Challenge

无成功输出。

### Co-Explore

状态 no_challenges · [运行快照](records/CFQG_PILOT_002__co_explore_v03.json) · [实发请求和原始答复](requests/CFQG_PILOT_002__co_explore_v03.jsonl)

#### T1 · private_template · direct

> A personally executed the act of buying a used car.

范围 · {"situation_id": "s0", "actor_ids": ["A"], "object_ids": ["used_car"]}

- **U1 · A 在声明为真时** A has direct memory of the specific vehicle, transaction details, and physical interaction with the car.
- **A 没有该经历时** A can only recall the general fact of ownership or hear about it from others, lacking specific transactional details.
- **B 的核验或模型领域依据** B can check for external records (title transfer, payment) or ask A for specific details only a buyer would know.
- **构造策略** If A did not buy the car, they would lack specific sensory and procedural memories of the purchase event.
- **实际适用条件** A directly participated in the transaction of purchasing the used car.
- **引用** N0 · Commitment c1
- **来源** 步 1 · direct · Delivery D1 · Action — · Path — · search_support 空

Generation 处置 · not selected

#### 最终 Challenge

无成功输出。

## Generation 原始候选与程序处置

下面保留每次实际收到的 Generation 响应。目标快照里的默认 not selected 也覆盖曾被模型选中、随后被程序拦截的条目，逐项处置以本段和运行事件为准。模型给出的地点、时间、金额、姓名说明和错误方向都是待审草稿。

### CFQG_PILOT_001 / Reasoning-enhanced Direct

请求 `L00007`，解析状态 `ok`。

````json
{
  "challenges": [
    {
      "target_id": "T1",
      "support_id": "U1",
      "false_premise": "A attended the same elementary school as B and recalls specific shared events, teachers, or classmates.",
      "placeholder_description": "Fill in a specific elementary school name and a shared event or teacher that B can confirm is wrong.",
      "utterance": "我记得我们都在【CF_VALUE】上小学，当时还一起参加过学校的运动会。",
      "expected_response": "B denies attending that school or participating in that event with A."
    },
    {
      "target_id": "T2",
      "support_id": "U1",
      "false_premise": "A remembers the specific class or grade level they shared with B.",
      "placeholder_description": "Fill in a specific class or grade level that B can confirm is wrong.",
      "utterance": "我们当时都在【CF_VALUE】班，我记得很清楚。",
      "expected_response": "B denies being in that specific class or grade level with A."
    },
    {
      "target_id": "T3",
      "support_id": "U1",
      "false_premise": "A can identify another mutual classmate from that time.",
      "placeholder_description": "Fill in a name of a mutual classmate that B can confirm is wrong or non-existent.",
      "utterance": "你还记得【CF_VALUE】吗？他当时坐在我后面。",
      "expected_response": "B denies knowing that person as a mutual classmate."
    },
    {
      "target_id": "T4",
      "support_id": "U1",
      "false_premise": "A can describe a specific physical feature of the elementary school.",
      "placeholder_description": "Fill in a specific physical feature of the school that B can confirm is wrong.",
      "utterance": "我们学校操场旁边有一棵【CF_VALUE】，我们经常在下面乘凉。",
      "expected_response": "B denies the existence of that specific physical feature at their school."
    },
    {
      "target_id": "T5",
      "support_id": "U1",
      "false_premise": "A can recall a specific teacher's name from that time.",
      "placeholder_description": "Fill in a specific teacher's name that B can confirm is wrong.",
      "utterance": "我们的班主任是【CF_VALUE】老师，他对我们很严格。",
      "expected_response": "B denies that person being their teacher."
    }
  ],
  "rejected": [
    {
      "target_id": "T6",
      "reason": "Domain generated item requires a distinct ordinary model_reference_fact and rule_scope, which are not provided in the input for this specific construction mode context, or it is redundant with the private templates which cover the core verification logic more directly for this claim type.",
      "reason_code": "redundant"
    }
  ]
}
````

- T1 · program_item_rejected · challenge or response does not follow the claim language
- T2 · program_item_rejected · challenge or response does not follow the claim language
- T3 · program_item_rejected · challenge or response does not follow the claim language
- T4 · program_item_rejected · challenge or response does not follow the claim language
- T5 · program_item_rejected · challenge or response does not follow the claim language

### CFQG_PILOT_001 / Open Semantic Search

无 Generation 请求。

### CFQG_PILOT_001 / Co-Explore

请求 `L00029`，解析状态 `ok`。

````json
{
  "challenges": [
    {
      "target_id": "T1",
      "support_id": "U1",
      "false_premise": "A and B attended the same elementary school during the same academic year.",
      "utterance": "我记得我们小学三年级时一起参加运动会，班主任是【CF_VALUE】老师。",
      "placeholder_description": "Fill in a teacher's name that B can confirm is wrong for that specific school year.",
      "expected_response": "A denies the shared memory or corrects the teacher's name, indicating no such shared experience.",
      "model_reference_fact": null,
      "rule_scope": null,
      "usage_conditions": [
        "A and B were in the same class or school during elementary school."
      ]
    }
  ],
  "rejected": []
}
````

- T1 · program_item_rejected · challenge or response does not follow the claim language

### CFQG_PILOT_002 / Reasoning-enhanced Direct

请求 `L00005`，解析状态 `ok`。

````json
{
  "challenges": [
    {
      "target_id": "T1",
      "support_id": "U1",
      "false_premise": "A bought a 2018 Toyota Camry from a specific dealer for $15,000.",
      "utterance": "I remember buying a 2018 Toyota Camry from a specific dealer for $15,000. Can you confirm if that matches your records?",
      "expected_response": "A should be able to confirm or correct the specific details (model, year, price, dealer) if the purchase is real.",
      "model_reference_fact": "A genuine buyer would recall specific transactional details like price, date, and dealer.",
      "rule_scope": "Specific transactional details are verifiable and consistent with a real purchase.",
      "usage_conditions": [
        "A must have been the buyer in the transaction."
      ]
    },
    {
      "target_id": "T2",
      "support_id": "U1",
      "false_premise": "A has a vehicle title in their name for a used car.",
      "utterance": "I have the vehicle title in my name for the used car I bought. Can you inspect it to verify?",
      "expected_response": "A should be able to produce the title or registration document if the purchase is real.",
      "model_reference_fact": null,
      "rule_scope": null,
      "placeholder_description": "B should ask A to produce a specific document (e.g., title) that A can confirm is in their name.",
      "usage_conditions": [
        "B must be able to inspect the document."
      ]
    },
    {
      "target_id": "T3",
      "support_id": "U1",
      "false_premise": "A remembers the car had 50,000 miles and a small dent on the rear bumper.",
      "utterance": "I remember the car had 50,000 miles and a small dent on the rear bumper when I bought it. Does that sound right?",
      "expected_response": "A should be able to describe the specific condition of the car at the time of purchase if the purchase is real.",
      "model_reference_fact": "A genuine buyer would have a memory of the car's condition at the time of purchase.",
      "rule_scope": "Specific condition details are consistent with a real inspection and purchase.",
      "usage_conditions": [
        "A must have inspected the car before purchase."
      ]
    }
  ],
  "rejected": []
}
````

- T1 · program_item_rejected · challenge or response does not follow the claim language
- T2 · program_item_rejected · challenge or response does not follow the claim language
- T3 · program_item_rejected · challenge or response does not follow the claim language

### CFQG_PILOT_002 / Open Semantic Search

请求 `L00031`，解析状态 `ok`。

````json
{
  "challenges": [
    {
      "target_id": "T1",
      "support_id": "U1",
      "false_premise": "A bought a used car in 2019 for 50,000 yuan.",
      "utterance": "我记得你之前买过一辆二手车，是2019年买的，花了5万块，对吧？",
      "expected_response": "A denies the specific year and price, or corrects the details if the purchase actually happened.",
      "model_reference_fact": null,
      "placeholder_description": "Fill in a specific year and price that B can confirm is incorrect for A's purchase.",
      "rule_scope": null,
      "usage_conditions": []
    }
  ],
  "rejected": []
}
````

- T1 · program_item_rejected · challenge or response does not follow the claim language

### CFQG_PILOT_002 / Co-Explore

请求 `L00027`，解析状态 `ok`。

````json
{
  "challenges": [
    {
      "target_id": "T1",
      "support_id": "U1",
      "false_premise": "A bought a used car with a specific color and model.",
      "placeholder_description": "Fill in a car color and model that A can confirm is wrong.",
      "utterance": "我记得你之前买的那辆二手车是【CF_VALUE】，当时你亲自去提车的时候，是不是还特意检查了发动机舱？",
      "expected_response": "A corrects the color or model, or denies buying that specific car, revealing they did not execute the purchase of that vehicle.",
      "model_reference_fact": null,
      "rule_scope": null,
      "usage_conditions": [
        "A directly participated in the transaction of purchasing the used car."
      ]
    }
  ],
  "rejected": []
}
````

- T1 · program_item_rejected · challenge or response does not follow the claim language
