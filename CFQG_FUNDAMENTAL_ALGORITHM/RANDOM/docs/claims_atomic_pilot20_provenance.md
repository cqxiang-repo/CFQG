# 原子 Claim 离线审计表

这是对旧 20 条输入的离线选择，不在主流程增加 Claim Extraction。旧输入和真实结果保持不变；新运行仅加载 data/claims_atomic_pilot20.jsonl 中的 claim_id/claim。

| ID | 原始句 | 选择的主事件 | 新 Claim | 删去内容及理由 |
|---|---|---|---|---|
| ROCStories-train-story_000089 | We climbed a mountain together and you jumped me by calling my name over the echo. | 共同爬山 | We climbed a mountain together. | 删去喊名字吓人的另一事件；本记录只核验共同爬山。 |
| ROCStories-train-story_000014 | You promoted me after I won awards for transcribing data quickly. | B 晋升 A | You promoted me. | 奖项和转录速度属于另一经历；选择晋升事件。 |
| ROCStories-train-story_000002 | You took me to a local cricket match last summer. | B 带 A 看板球 | You took me to a local cricket match last summer. | 保留事件、参与者、比赛及时间。 |
| ROCStories-train-story_000031 | I returned your lost basketball to you. | A 归还 B 的篮球 | I returned your lost basketball to you. | 保留物主、归还方向和物品状态。 |
| ROCStories-train-story_000024 | You scratched my car and texted me to 'show her' after complaining about me giving rides to another girl. | B 划伤 A 的车 | You scratched my car. | 短信、show her 及搭车抱怨是另外的事件。 |
| ROCStories-train-story_000023 | You brought our car in for brake service, and they just had to clean out some debris. | B 将共同车辆送修刹车 | You brought our car in for brake service. | 清理碎屑的结果如需核验应另建 ID。 |
| ROCStories-train-story_000015 | We set up a lemonade stand together last summer and sold enough to buy me a new toy. | 共同摆柠檬水摊 | We set up a lemonade stand together last summer. | 收入及买玩具是另一结果，不是本记录的目标。 |
| ROCStories-train-story_000013 | You sold me a brand new BMW after I signed the paperwork and paid the down payment. | B 卖 BMW 给 A | You sold me a brand new BMW. | 签约及首付如需核验，应另建独立记录。 |
| ROCStories-train-story_000076 | You told me to come in on Saturday when I called you sick. | B 向 A 发出指示 | You told me to come in on Saturday. | 移除打电话生病事件；保留 told 和周六，不声称 A 实际到场。 |
| ROCStories-train-story_000011 | You told me I was too short to model when we met for an audition. | B 向 A 作身高相关表述 | You told me I was too short to model. | 移除会面试镜的另一事件；保留报告作用域。 |
| ROCStories-train-story_000081 | We exchanged pleasantries at the bar when you walked in. | 在酒吧互相寒暄 | We exchanged pleasantries at the bar. | 移除 B 走进来的另一事件，保留地点。 |
| ROCStories-train-story_000050 | You hid your dinosaur model pieces in the sandbox to keep me busy. | B 藏模型以引导 A | You hid your dinosaur model pieces in the sandbox to keep me busy. | 目的限定属于中心事件，保留且不推断目的已实现。 |
| ROCStories-train-story_000003 | You heard me tell you I wanted to go home because the nurses kept turning down the heat. | B 听到 A 表达想回家的话 | You heard me tell you I wanted to go home because the nurses kept turning down the heat. | 意愿和原因属于被听到的话语内容；保留报告、意愿及原因作用域，不机械截断 because。 |
| ROCStories-train-story_000097 | You bought an item from me on eBay. | B 从 A 购买物品 | You bought an item from me on eBay. | 保留买卖方向与平台。 |
| ROCStories-train-story_000083 | We had a meeting where you didn't notice my shoes didn't match. | B 未注意 A 的鞋不匹配 | You didn't notice that my shoes didn't match during our meeting. | 保留双重否定及会面情境，中心目标是未注意的状态。 |
| ROCStories-train-story_000022 | You gave me a funky pixie cut yesterday after I asked you to surprise me with something bold. | B 给 A 理发 | You gave me a funky pixie cut yesterday. | 移除此前提出惊喜要求的另一事件，不添加实际惊讶反应。 |
| ROCStories-train-story_000091 | We played hide and seek almost every afternoon that summer. | 反复一起玩捉迷藏 | We played hide and seek almost every afternoon that summer. | 频率与时间属于本经历的必要限定，均保留。 |
| ROCStories-train-story_000027 | We went camping together. | 共同露营 | We went camping together. | 已经是原子 Claim。 |
| ROCStories-train-story_000036 | We went on a picnic together until a bear scared us away. | 共同野餐 | We went on a picnic together. | 被熊吓走是另一事件，不纳入本记录。 |
| ROCStories-train-story_000001 | You told me you made the game settings harder when I complained about losing. | B 告诉 A 自己调高难度 | You told me you made the game settings harder. | 移除 A 抱怨输了的另一事件；保留 told，不变成对实际调难度的直接断言。 |

原始故事只作为离线 provenance，不进入新 Generation 的上下文。需要核验删去的另一事件时，另建新 ID 的记录。否定、转述、意愿、目的和必要时间限定不靠连接词规则机械删除。

此前要求“所有复合故事从句都进入单 Node”和“一概禁止附带虚构情节”的意见按新任务定义作废；不回写旧 results/pilot_20/。
