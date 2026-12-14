# 贵州捉鸡麻将概率实验工作台 — 技术开发文档

本文档说明 `zhuoji-mahjong-agent` 的系统架构、规则数据模型、核心数学算法、HTTP 接口规范、前端模块组织与自动化测试体系，供课程代码审阅与后续维护扩展使用。

---

## 一、系统概览与技术选型

### 1. 设计原则
- **零外部依赖、免 API 密钥**：后端仅使用 Python 3.10+ 标准库（`http.server`、`dataclasses`、`math`、`random`、`json`、`re`、`functools`、`unittest`），前端使用原生 HTML5 / CSS3 / ES6+ 与内联 SVG，无需 Node 构建工具、无需 CDN，完全离线可复现。
- **确定性计算与模拟严格分离**：解析概率（第 2、3、5 章）全部采用精确组合枚举或闭式解析；蒙特卡洛实验（第 5、6、7 章）通过固定随机种子 `seed` 保证可复现，并在接口与界面明确标注“模拟数据”。
- **规则通泛化**：所有计算引擎均以 `ZhuojiRules` 对象作为显式输入，不将任何单一地区规则写死在计算逻辑中。

### 2. 项目目录与代码规模

| 路径 | 行数 | 职责说明 |
| :--- | ---: | :--- |
| `app.py` | 344 | 本地多线程 HTTP 服务（`ThreadingHTTPServer`）、静态资源托管、路径穿越防护与 11 个 JSON API 路由 |
| `engine/rules.py` | 334 | 通用规则数据类 `ZhuojiRules`、三地预设（贵阳/铜仁/遵义）、翻鸡映射与逆向触发牌计算 |
| `engine/exact_prob.py` | 997 | 精确组合概率、互不相容与独立对比、二项未听包鸡模型、全概率核验、条件概率更新、残墙抽样与试打 |
| `engine/hand_eval.py` | 798 | 108 张全手牌精确向听数、四类牌型路线、暗杠通行证检测、有效进张 `ukeire`、听牌概率估计与 Top 4 排序 |
| `engine/simulation.py` | 670 | 108 张物理洗牌蒙特卡洛策略实验、纯标准库 Student-$t$ 临界值、密度直方图、ECDF 与 CLT 采样 |
| `engine/agent.py` | 637 | 中文问题解析（中文数字/花色/地区规则抽取）、跨规则对比路由、确定性工具调用与非法输入拦截 |
| `web/index.html` | 713 | 单页四模块平等工作台骨架、规则图解折叠区与原生 `<dialog>` 自定义规则弹窗 |
| `web/styles.css` | 2361 | 纸面与青瓷骨牌视觉系统、响应式栅格、容器查询响应式表格与无障碍焦点样式 |
| `web/app.js` | 1913 | 全页状态管理、顶部规则热切换、14 张手牌交互、27 张牌桌预览/记牌与异步 API 调度 |
| `web/charts.js` | 416 | 纯 SVG 统计图表渲染（收益柱图、翻鸡分布图、LLN 曲线、密度直方图/ECDF、95% $t$-CI 须线图、CLT 双图） |
| `web/tiles.js` | 200 | 27 种万/条/筒矢量麻将牌面生成（含 90° 横摆责任鸡、金鸡高亮与已断灰显状态） |
| `tests/*.py` | 609 | 5 个测试模块共 37 项单元测试（规则、精确概率、全手牌、模拟与 $t$ 分布、问答路由、HTTP 服务） |

### 3. 系统分层架构

```text
Browser (web/index.html + app.js + tiles.js + charts.js + styles.css)
        │  JSON over HTTP (127.0.0.1:8765, Cache-Control: no-store)
        ▼
HTTP Layer (app.py :: ZhuojiRequestHandler)
        │  请求体大小校验 (<= 1 MB) + ZhuojiRules.from_dict() 校验
        ▼
Domain Engines (engine/)
  ├── rules.py       ── 通用规则参数、翻鸡映射与逆向触发集合
  ├── exact_prob.py  ── 精确超几何组合、二项包鸡、临界听牌线与残墙翻牌
  ├── hand_eval.py   ── 14 张手牌四路线向听、暗杠通行证与 Top 4 候选排序
  ├── simulation.py  ── 108 张物理洗牌模拟、t 临界值数值积分与统计检验
  └── agent.py       ── 中文意图/参数解析与跨规则对比工具路由
```

---

## 二、通用规则数据模型（`engine/rules.py`）

`ZhuojiRules` 定义为不可变冻结数据类（`@dataclass(frozen=True)`），构造时通过 `__post_init__` 强制校验参数约束：

| 字段 | 类型 | 默认（贵阳） | 铜仁预设 | 遵义预设 | 约束与含义 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `preset_id` / `preset_name` | `str` | `guiyang` / 贵阳捉鸡 | `tongren` / 铜仁捉鸡 | `zunyi` / 遵义摇摆鸡 | 预设标识与显示名称 |
| `total_tiles` / `copies_per_tile` | `int` | `108` / `4` | `108` / `4` | `108` / `4` | 固定 108 张（万条筒 1–9 各 4 张） |
| `flip_mode` | `str` | `down_only` | `up_down` | `up_down` | 枚举：`down_only`(+1)、`up_down`(-1/+1)、`self_down`(0/+1)、`self_up_down`(-1/0/+1) |
| `wrap_around` | `bool` | `True` | `True` | `True` | 是否允许 1 与 9 在同花色内循环相邻 |
| `enable_yaoji` / `enable_wuguji` | `bool` | `True` / `False` | `True` / `True` | `True` / `True` | 是否启用幺鸡（`T1`）、乌骨鸡（`B8`） |
| `plain_chicken` | `int` | `1` | `1` | `1` | 普通翻牌鸡分值（正整数） |
| `fixed_rush` / `fixed_hold` | `int` | `2` / `1` | `4` / `2` | `2` / `1` | 固定鸡冲锋分 / 留手分（要求 `fixed_rush >= fixed_hold > 0`） |
| `gold_multiplier` | `int` | `2` | `4` | `2` | 固定鸡升级为金鸡后的倍率（直接乘在冲锋/留手分上） |
| `responsibility_mode` | `str` | `sideways_one` | `sideways_one` | `sideways_one` | 枚举：`sideways_one`（横 1 竖 2）、`double_penalty`（双倍包赔）、`none`（不计责任鸡） |
| `require_call_for_chicken` | `bool` | `True` | `True` | `True` | 听牌后才计鸡分 |
| `uncalled_baoji` | `bool` | `True` | `True` | `True` | 未听包鸡开关（明鸡未听向已听牌对手倒赔，留手仅作废） |
| `gang_score` / `pinghu_score` | `int` | `2` / `1` | `5` / `5` | `2` / `1` | 杠分与平胡基础分 |
| `daduizi_score` / `qingyise_score` / `qidui_score` / `longqidui_score` / `shuanglong_score` | `int` | `5/10/7/10/20` | `30/50/50/100/200` | `5/10/8/12/20` | 各大番基础分（联动全手牌路线展示与模拟基础分） |
| `baoting_bonus` | `int` | `10` | `20` | `10` | 报听加分（非负整数） |

### 翻鸡与逆向触发集合
- 正向映射 `flip_chickens_for(code, rules)`：给定翻出牌 $(s, r)$ 及偏移集合 $\Delta \subseteq \{-1, 0, +1\}$，计算生成的鸡牌集合；开启 `wrap_around` 时按 $((r + \delta - 1) \bmod 9) + 1$ 环绕。
- 逆向映射 `trigger_tiles_for(target, rules)`：求解所有能使目标牌成鸡（或使固定鸡升为金鸡）的翻出牌集合。例如铜仁规则下幺鸡 `T1` 的触发牌为 `{T9, T2}`（共 8 张），贵阳规则下仅为 `{T9}`（共 4 张）。

---

## 三、核心数学建模与算法实现

### 1. 精确组合概率与未听包鸡引擎（`engine/exact_prob.py`）

#### (1) 联合分布精确枚举（`analyze_rush_chicken`）
设当前手牌持有 $k \in \{1,2,3,4\}$ 张目标固定鸡、桌面已现 $v_c$ 张、未知总牌数为 $N$（含 3 家暗手各 $h=13$ 张与剩余牌墙 $W = N - 3h$ 张），则未知固定鸡张数为 $r_c = 4 - k - v_c$。

算法对三家暗手与牌墙中分得的固定鸡张数组合 $(c_1, c_2, c_3, c_w)$（满足 $c_1 + c_2 + c_3 + c_w = r_c$）做精确多元超几何枚举：
$$P(c_1, c_2, c_3, c_w) = \frac{\binom{h}{c_1}\binom{h}{c_2}\binom{h}{c_3}\binom{W}{c_w}}{\binom{N}{r_c}}$$

事件 $E = \{\max(c_1, c_2, c_3) \ge 2\}$ 表示至少有一家能碰走该鸡牌。当 $r_c \le 3$ 时，至多一家满足 $c_i \ge 2$，因此三家能碰事件两两互斥：
$$P(E) = 3 P(E_1) = 3 \sum_{m=2}^{r_c} \frac{\binom{r_c}{m}\binom{N-r_c}{h-m}}{\binom{N}{h}}$$
同时程序输出误按独立近似的结果 $P_{\text{indep}} = 1 - (1 - P(E_1))^3$ 用于课程对照（如 $k=1, N=94$ 时精确值为 `14.78%`，独立近似低估为 `14.06%`）。

在给定 $c_w$ 条件下，翻出金鸡触发牌的条件概率为：
$$P(G \mid c_w) = \mathbb{I}(\text{本鸡模式})\frac{c_w}{W} + \frac{W - c_w}{W} \cdot \frac{r_{\text{other}}}{N - r_c}$$
由此精确累加四象限联合概率 $P(E \cap G)$、$P(E \cap \bar{G})$、$P(\bar{E} \cap G)$、$P(\bar{E} \cap \bar{G})$，并验证全概率恒等式 $P(E \cap G) + P(\bar{E} \cap G) = P(G)$。

#### (2) 离散分布列、二项未听包鸡与盈亏临界听牌线
记冲锋分 $a = \text{fixed\_rush}$、留手分 $b = \text{fixed\_hold}$、金鸡倍率 $g = \text{gold\_multiplier}$、责任鸡额外罚分 $e$（`sideways_one` 时 $e=a$，`double_penalty` 时 $e=2a$，`none` 时 $e=0$），自己听牌概率 $q_s$、对手听牌概率 $q_o$、对手碰牌意愿 $p_{\text{peng}}$。
- **平安未碰且自己听牌**：边际收益 $\Delta X = 3(a - b)M$（$M \in \{1, g\}$）；
- **平安未碰但自己未听牌**：若开启 `uncalled_baoji`，已听牌对手数 $K \sim B(3, q_o)$，明鸡向每家倒赔 $aM$ 而留手仅作废得 $0$，边际收益取值 $-k a M$（$k=0,1,2,3$），条件期望 $-3 q_o a M$；
- **被碰走成为责任鸡**：按双方听牌状态分解为 4 个质量点，双听时边际损失 $-(3b + e)M$。

在完整离散分布列上直接计算精确期望 $E(\Delta X)$、二阶矩 $E[(\Delta X)^2]$ 与方差 $D(\Delta X)$。由于 $E(\Delta X)$ 关于 $q_s$ 呈严格线性，直接求闭式盈亏平衡听牌线：
$$q_s^* = \frac{3 q_o a \cdot \mathbb{I}(\text{包鸡}) \cdot E[M \cdot \mathbb{I}(\bar{R})] + q_o e \cdot E[M \cdot \mathbb{I}(R)]}{\bigl(3(a-b) + 3 q_o a \cdot \mathbb{I}(\text{包鸡})\bigr) E[M \cdot \mathbb{I}(\bar{R})] - 3b \cdot E[M \cdot \mathbb{I}(R)]}$$

#### (3) 条件概率更新与残墙试翻（`analyze_flip_probabilities` / `sample_one_flip`）
给定桌面已现牌计数 `visible_counts`，剩余未知池大小 $N_{\text{rem}} = 108 - \sum v_t$，任意牌 $x$ 被翻中成鸡的条件概率为其触发集合中剩余未知牌总数除以 $N_{\text{rem}}$；当触发牌全部现出时条件概率归零并标记“已断”。`sample_one_flip` 从实际残墙列表等可能随机抽取 1 张，保证绝不抽到已绝张牌。

---

### 2. 108 张全手牌决策引擎（`engine/hand_eval.py`）

1. **精确标准向听数（`compute_shanten`）**：
   - 将 27 种万/条/筒计数拆分为 3 个 9 元花色向量；
   - `_suit_max_taatsu_by_melds` 使用 `@lru_cache` 记忆化递归，求解单花色在恰好拆出 $m \in \{0,\dots,4\}$ 个面子（刻子/顺子）时所能获得的最大搭子数 $t$；
   - 三花色卷积合并计算 $\max(m + \min(m+t, 4))$，枚举所有可用雀头后取最小值，时间复杂度极低，单次 14 张评估耗时在毫秒级。
2. **四类胡牌路线进度（`compute_route_metrics`）**：
   - **一般牌型**：`_standard_shanten_only(counts)`；
   - **七对系列**：`pairs = sum(c // 2)`、`dragons = sum(c == 4)`，向听数 `6 - pairs`，按四张同牌数自动识别 `小七对 / 龙七对 / 双龙七对` 并取当前规则对应底分；
   - **清一色**：选取牌数最多的主花色计数 `dom_count`，在纯主花色子向量上计算原始向听 `dom_raw_sh`，若 14 张全同色且已成胡返回 `-1`，否则返回 `max(dom_raw_sh, max(0, 13 - dom_count))`；
   - **大对子**：统计刻子数 `triplets` 与纯对子数 `pairs_only`，精确向听 `8 - 2*triplets - min(pairs_only, 4 - triplets) - I(pairs_only > 4 - triplets)`；
   - **暗杠与平胡通行证**：检测手牌中所有 `c == 4` 的牌，输出即时杠分 `3 * rules.gang_score` 与平胡通行证提示；若七对向听 $\le 1$ 额外附加 `dragon_note`（提示若冲龙七对可暂留不杠）。
3. **有效进张与听牌概率估计（`compute_ukeire` / `estimate_tenpai_prob`）**：
   - 枚举切牌后 13 张手牌所有能使向听数严格下降的进张及剩余张数 $U$；
   - 估算剩余有效摸牌次数 $D = \text{clamp}(\text{round}((N-39)/4.2), 2, 14)$：
     - $0$ 向听返回 `1.0`；
     - $1$ 向听使用精确不放回超几何补集概率 $1 - \binom{N-U}{D}/\binom{N}{D}$；
     - $\ge 2$ 向听使用 $D$ 步离散状态转移 DP 估算达到听牌的概率。
4. **Top 4 候选出牌统一排序与大牌保护（`evaluate_hand_decision`）**：
   - 无论手牌是否含固定鸡，均遍历手牌全部去重候选切牌，综合目标路线分值、听牌把握、有效进张、边张偏好（1/9 优先于中张）、清一色保色加权、退向听/拆听牌罚分、拆暗杠罚分以及固定鸡边际期望 `chicken_ev` 进行排序；
   - 若主花色牌数 $\ge 10$ 且清一色向听 $\le 2$，将花色内固定鸡标记为 `hurts_qys = True`，禁止小额冲锋分拆散高分清一色；
   - 支持三种返回状态：`evaluated`（含固定鸡的全手牌综合分析）、`no_chicken`（无固定鸡的纯牌效/路线/暗杠与 Top 4 排序）、`already_win`（14 张已成胡）。

---

### 3. 蒙特卡洛物理洗牌模拟与统计推断（`engine/simulation.py`）

- **108 张真实洗牌**：每局构建完整 108 张牌库调用 `rng.shuffle(deck)` 发四家手牌（14/13/13/13）并从牌墙抽翻鸡牌，模拟 `aggressive`（有鸡即冲）、`selective`（双鸡才冲）、`conservative`（始终留手）三种策略在同一牌局序列下的成对对比（Common Random Numbers 降方差）。支持 `n_rounds` 在 `20` 至 `10000` 间任意配置。
- **纯标准库 Student-$t$ 临界值 `t_critical(alpha, df)`**：
  - 当 $df < 1000$ 时，使用对数伽马函数计算 $t$ 分布密度，以 240 等分复合 Simpson 数值积分求半侧 CDF，再经 55 轮二分法求分位数；
  - 当 $df \ge 1000$ 时采用二阶 Cornish-Fisher 展开；
  - 单元测试对照课程第 7 章课件验证：$t_{0.005}(7) = 3.4995$、$t_{0.025}(20) = 2.0860$，精度误差 $< 10^{-3}$。
- **统计可视化数据生成**：
  - 密度直方图按课程第 6 章公式 $\varphi_n(x_i) = \frac{n_i}{n \Delta t_i}$ 构造并验证总面积 $\sum \varphi_n \Delta t_i = 1$；
  - 经验分布函数 $F_n(x)$ 为右连续阶梯函数，末点精确到达 `1.0`；
  - 输出无偏样本方差 $s^2 = \frac{1}{n-1}\sum (x_i - \bar{x})^2$ 与样本二阶中心矩 $s^{*2} = \frac{1}{n}\sum (x_i - \bar{x})^2$；
  - 中心极限定理子实验分别按每组 $n=10$ 与 $n=50$ 抽取 300 组标准化均值 $Z$，与标准正态密度曲线对比。

---

### 4. 本地中文问答路由（`engine/agent.py`）

`handle_query(message, rules)` 采用确定性流水线：
1. **文本归一化与实体解析**：支持阿拉伯数字及中文数字解析（`parse_cn_int`）、花色别名映射（万/萬、条/索、筒/饼）、已现牌计数抽取与地域规则词识别（贵阳/铜仁/遵义/本鸡/不循环）。
2. **意图分发**：
   - 跨地区对比（如同时提及铜仁与贵阳）→ 分别调用 `analyze_rush_chicken` 输出对比表；
   - 未听包鸡机制与临界线查询 → 对比高/低听牌把握下的期望变化；
   - 互斥与独立概念查询 → 结合当前规则数据输出精确解与独立近似误差；
   - 双鸡二选一 → 调用 `compare_fixed_chickens`；
   - 残墙/断鸡概率查询 → 调用 `analyze_flip_probabilities`；
   - 多局模拟查询 → 调用 `run_strategy_experiment`；
   - 默认冲锋单鸡查询 → 调用 `analyze_rush_chicken`。
3. **边界拦截**：对牌数越界（如 5 张同牌）、规则未启用鸡牌（如贵阳查乌骨鸡）、或“预测下一张摸什么牌”等非概率问题返回 `status="out_of_scope"` 并给出明确原因。

---

## 四、HTTP 服务与 API 接口规范（`app.py`）

服务默认绑定 `127.0.0.1:8765`（端口占用时自动尝试 `8765–8784`），所有 `POST` 接口均接受可选的 `rules` 对象覆盖当前规则配置；请求体上限 1 MB，静态资源路径执行 `target.relative_to(WEB_DIR)` 防止目录穿越，参数错误统一返回 `HTTP 400` 及中文 `{"error": "..."}`。

| 方法与路径 | 功能 | 核心请求字段 | 主要返回字段 |
| :--- | :--- | :--- | :--- |
| `GET /api/health` | 健康检查 | — | `status` |
| `GET /api/rules` | 获取默认规则与元数据 | — | `rules`（默认贵阳）、`presets`、`flip_modes`、`responsibility_modes`、`tiles`、`strategies`、`example_hands` |
| `POST /api/hand/evaluate` | 14 张全手牌评估 | `hand_tiles[14]`, `visible_counts?`, `unseen_total`, `opp_call_prob`, `opp_peng_prob`, `rules?` | `status`, `action`, `recommended_discard`, `headline`, `detail`, `routes`, `top_discards[4]`, `chicken_options`, `primary_rush` |
| `POST /api/hand/deal` | 108 张随机发一手 14 张 | `require_fixed?`, `seed?`, `rules?` | `tiles[14]` |
| `POST /api/rush` | 固定鸡冲锋精确解析 | `chicken_code`, `hand_copies`, `visible_chicken`, `visible_triggers`, `unseen_total`, `self_call_prob`, `opp_call_prob`, `opp_peng_prob`, `rules?` | `probabilities`, `moments`, `scenarios`, `vignette`, `derivation_steps`, `chapter_refs` |
| `POST /api/rush/trial` | 物理洗牌试打 1/10 局 | 同 `/api/rush` + `count`, `seed?` | `trials[]`（每局含是否被碰、是否包鸡、翻牌与单局净差） |
| `POST /api/compare` | 双固定鸡二选一对比 | `yaoji_hand`, `wuguji_hand`, `unseen_total`, `rules?` | `yaoji`, `wuguji`, `recommendation` |
| `POST /api/flip` | 27 张牌条件翻鸡概率 | `visible_counts?`, `held_counts?`, `rushed_codes?`, `rules?` | `unseen_total`, `gold_probs`, `tiles[27]`, `dead_chickens` |
| `POST /api/flip/draw` | 残墙模拟翻一张牌 | `visible_counts?`, `seed?`, `rules?` | `flipped_code`, `triggered_codes`, `gold_hits`, `unseen_total` |
| `POST /api/simulate` | 多局蒙特卡洛策略对比 | `strategy_a`, `strategy_b`, `n_rounds`(20–10000), `confidence`, `seed`, `metric`, `rules?` | `strategy_a` / `strategy_b`（含 `stats`, `histogram`, `ecdf`, `lln_series`）, `comparison`, `clt_demo`, `chapter_refs` |
| `POST /api/chat` | 本地综合答疑路由 | `message`, `rules?` | `status`, `title`, `answer`, `metrics`, `derivation`, `boundary` |

---

## 五、前端模块与交互设计（`web/`）

1. **视觉与布局架构**：
   - 采用纸面与青瓷骨牌配色（`#F3F5F2` 背景、`#FFFFFF` 卡片、`#0F5243` 青瓷主色、`#B88022` 金鸡、`#7A4A62` 未听包鸡、`#B83A2E` 责任鸡），优先使用本机无衬线/衬线中文字体。
   - 四个主模块卡片采用等权 4 列 `role="tablist"` 布局（移动端自适应 2×2）；表层仅呈现直接决策与核心数值，数学推导、参数微调与统计检验均通过原生 `<details>` 按需展开。
2. **矢量牌面与学术图表**：
   - `web/tiles.js` 以纯 SVG 动态绘制 27 种万/条/筒麻将牌，支持 `sideways: true` 90° 横摆绘制责任鸡，支持固定鸡标点、金鸡描边与断鸡降透明样式；
   - `web/charts.js` 绘制全套 SVG 统计图表，采用内向刻度、干净坐标轴与清晰图例，无外部图表库依赖。
3. **无障碍与输入鲁棒性**：
   - 自定义规则弹窗使用原生 `<dialog>` + `showModal()`，支持 `Esc` 关闭与焦点管理；
   - 所有数字输入采用 `type="text" inputmode="numeric"` 避免中文输入法（IME）与滚轮误触；
   - 候选出牌表与敏感性对照表采用 `tabindex="0" role="region"` 包装及 `@container (width < 560px)` 堆叠布局；
   - 全局声明 `[hidden] { display: none !important; }` 防止作者 `display: flex/grid` 样式覆盖原生隐藏属性。

---

## 六、测试体系与回归验收

运行全量测试：
```bash
python -m unittest discover -s tests -v
```

当前共 **37 项自动化测试全部通过**（耗时约 0.9 秒）：

| 测试文件 | 用例数 | 验证重点 |
| :--- | :---: | :--- |
| `tests/test_exact_prob.py` | 12 | 铜仁/贵阳/遵义精确碰率与金鸡概率、全概率公式跨 4 种翻鸡模式×循环开关恒等检验、3 种责任鸡模式、未听包鸡精确期望与临界线、残墙绝张永不抽出、试打 3 张安全与种子复现 |
| `tests/test_hand_eval.py` | 8 | 标准胡牌/听牌/有效进张、小七对与龙七对、5 组示例手牌准确决策、`清一色暗杠` 跨规则暗杠分联动、花色内清一色保鸡机制、无鸡 14 张手牌四路线与 Top 4 排序、大对子向听、随机发牌 |
| `tests/test_simulation.py` | 6 | 密度直方图面积为 1 与 ECDF 末点为 1、固定种子严格复现、铜仁方差大于贵阳、未听包鸡对激进策略均值影响、$t$ 分布临界值对照第 7 章课件数值及异常参数校验 |
| `tests/test_agent.py` | 7 | 中文数字解析、单鸡/双鸡/翻牌/模拟意图路由、提及贵阳自动切换规则、铜仁对比贵阳跨规则问答、5 张幺鸡等边界拒答 |
| `tests/test_server.py` | 4 | 真实本地 HTTP 端口集成测试：`/api/rules`、自定义规则覆盖、非法 payload 返回 400、静态资源与路径穿越 403 防护 |

---

## 七、已知局限与可扩展方向

1. **概率模型边界**：精确组合模型默认未知牌均匀分布、未纳入对手听牌读牌与故意不碰博弈；听牌概率未计入他家早胡或碰杠打断。
2. **规则扩展点**：
   - 如需支持残局查大叫 / 花猪或多张普通翻牌鸡叠加包赔，可在 `engine/simulation.py` 的单局结算函数与 `engine/exact_prob.py` 中增加对应结算项；
   - 如需导出实验报告表格或 CSV 模拟明细，可在 `app.py` 增加只读导出端点。
