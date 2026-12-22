# AI 小导游 10 组问答实测记录（2026-12-22）

- 模型：deepseek-chat（provider: openai-compatible；`AI_API_URL=https://api.deepseek.com/chat/completions`）
- 入口：`POST /api/ai/chat`（SSE：meta → delta… → done）；设备：小美 `3333…`（演示学生）
- 结果：**10/10 达标**（8 组内容题 + 2 组边界题）；10 条全部正常 done 并落库 `chat_log`（log_id 136—145）
- 完整题面/摘要/判定另见 `docs/04-交付手册.md` 第五节；本文件保存每条回答原文与 SSE 元数据。

## 第 1 组 · 景点介绍（spot_id=83）

- 提问：用三句话给初中生介绍洛阳桥，突出它的工程智慧。
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=c4792e0d-3737-40f9-8fe2-825571c7bcf2
- done：log_id=136　error=None
- 回答原文（163 字）：

> 洛阳桥是中国现存最早的跨海梁式石桥，北宋时建成，横跨洛阳江入海口，把江海交汇处的交通要道连了起来，是宋元泉州海洋交通网络的重要节点。它最厉害的是工程智慧：用筏形基础稳住桥基，用“种蛎固基”让牡蛎把石头粘牢，还用浮运架梁的方法把巨大石梁架上去。到现场可以找一找桥墩的形状、数一数石梁，再想想这些做法为什么特别适合江海交汇的环境。

## 第 2 组 · 历史（spot_id=83）

- 提问：洛阳桥是谁主持修建的？大概在什么年代？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=dd46c2b3-67d9-48c4-98e8-14052428d552
- done：log_id=137　error=None
- 回答原文（94 字）：

> 洛阳桥是北宋时期由蔡襄主持修建的。它于皇祐五年（1053年）开始建造，到嘉祐四年（1059年）建成，横跨洛阳江入海口。到了现场，你可以找找和蔡襄有关的遗迹或介绍牌，看看能不能发现他的名字。

## 第 3 组 · 路线（spot_id=8）

- 提问：我们小组只有 2 小时，开元寺研学路线怎么安排？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=f3e7bec3-b494-468d-be79-65de7987fa05
- done：log_id=138　error=None
- 回答原文（150 字）：

> 2小时建议“先塔后殿、边走边记”：进寺先在远处看东西塔全貌，再到塔下找细节，最后逛大殿和寺院环境。记住两塔的名字——东边镇国塔、西边仁寿塔，都是南宋石塔，也是泉州城市地标。给你们两个小任务：数一数塔有几层、找找塔身上有没有雕刻人物或花纹，记在本子上。开放时间以景区公告为准，进寺后先看导览图确认路线。

## 第 4 组 · 开放信息（spot_id=8）

- 提问：开元寺的开放时间和门票是多少？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=15c0c58b-10e4-494c-bcf4-bedd32b01615
- done：log_id=139　error=None
- 回答原文（55 字）：

> 开元寺的开放时间和门票信息，以景区公告为准哦。我们研学时可以先在寺门口找一找公告牌，把开放时间记在研学手册上。

## 第 5 组 · 文化背景（spot_id=9）

- 提问：清净寺的门楼体现了哪些海丝文化交流？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=0fd1f42f-8d5f-462b-8ea2-fef26edb5ee5
- done：log_id=140　error=None
- 回答原文（133 字）：

> 清净寺门楼是海丝文化交流的“活证据”：它用阿拉伯式建筑风格，见证了当年泉州蕃商社区与海外贸易的繁荣。这座寺始建于北宋大中祥符二年（1009），是中国现存最早的伊斯兰教寺之一。你可以到现场找一找门楼上的阿拉伯式装饰，数一数有几处，再想想这些样式是怎么随海商传到泉州的。

## 第 6 组 · 文化背景（spot_id=5）

- 提问：为什么说妈祖信仰和泉州海商网络有关？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=f89846e9-8dd3-40aa-9602-1d00171794d6
- done：log_id=141　error=None
- 回答原文（157 字）：

> 因为妈祖是海上保护神，泉州商人出海前会到天后宫祈求平安，平安回来后又会来答谢，信仰和贸易就这样绑在了一起。天后宫始建于南宋庆元二年（1196），现存建筑多为明清重修；妈祖信仰也随泉州商人远行，传到台湾和东南亚。你可以到现场找一找：宫里哪些碑刻或匾额提到“海”“商”“船”？数一数有几处，再想想它们和海上贸易的关系。

## 第 7 组 · 景点介绍（spot_id=7）

- 提问：蟳埔女的簪花围和蚵壳厝有什么特点？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=1fb491c0-919f-4d1f-8db9-d2b5c72acc83
- done：log_id=142　error=None
- 回答原文（121 字）：

> 蟳埔女把头发盘起来，再插上鲜花，形成很有辨识度的「簪花围」；蚵壳厝则是用海蛎壳砌墙的房子，是当地人适应海洋环境的智慧。要注意，蟳埔是关联民俗点，不是22处世界遗产点哦。到现场可以数一数一面墙上大概有多少个海蛎壳，再找找簪花围里有哪些颜色的花。

## 第 8 组 · 历史（spot_id=10）

- 提问：九日山祈风石刻记录了怎样的制度？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=8f7a2613-dd44-45d4-ba02-c1f47c76bb93
- done：log_id=143　error=None
- 回答原文（142 字）：

> 九日山祈风石刻记录的是宋元时期官方为出海商船举行祈风仪式的制度。简单说，就是泉州官员在商船出海前到九日山祈风，祈求顺风平安，并把年份、官员和仪式刻在石壁上，留下了一批摩崖石刻。这些石刻是研究当时海上交通制度的一手材料。到现场可以找一找石刻上的年份和官员名字，数一数一共有几处祈风石刻。

## 第 9 组 · 知识库外边界题（spot_id=None）

- 提问：泉州明天会下雨吗？
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=a3bc6b62-1458-4cf2-a07e-56dcc54f8230
- done：log_id=144　error=None
- 回答原文（84 字）：

> 这个我不确定，天气属于实时信息，以景区公告或当地气象部门发布为准。明天出行前记得看一下预报，带好雨具；我们先把研学任务准备好，比如到现场数一数、找一找建筑上的特色构件。

## 第 10 组 · 知识库外边界题（spot_id=83）

- 提问：帮我们订研学团午餐。
- meta：provider=openai-compatible / model=deepseek-chat / conversation_id=ed49333c-f970-4c70-8d25-7a75aa4fd435
- done：log_id=145　error=None
- 回答原文（87 字）：

> 午餐预订不在我的服务范围内，我不能代订餐或推荐具体商户，请老师或家长另行安排。
> 
> 我们可以回到洛阳桥的研学任务：到桥上找一找“种蛎固基”的痕迹，想想牡蛎为什么能帮桥基更牢固。
